//! `interpret` 命令：配置解析、请求构造、curl 传输与响应提取。
//!
//! 安全约定：
//! * API Key 绝不写入日志或错误信息；必须显示时用 [`redact_key`] 脱敏。
//! * 请求体只经 stdin 交给 curl，不拼 shell 字符串。
//! * `--print-request` 不发起网络请求，Authorization 头只显示脱敏值。

use std::collections::HashMap;
use std::fmt;
use std::io::{BufRead, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use crate::error::Error;
use crate::extras;
use crate::json::{self, Json};
use crate::reading::{values_text, ReadItem, Reading};
use crate::render::clip;

/// 项目 ADR 0007 的输出契约，逐字使用，不得改写。
pub const SYSTEM_PROMPT: &str = "你是严谨的《周易》文本研读助手。不得声称能够预测未来，不把卦辞当作事实预言。严格区分经文原文、传统注疏和现代诠释。围绕用户的问题，依次写：一、主读文本的层次；二、关键意象与动爻位置；三、回到所问之事的几种可能理解；四、可在现实中验证或复盘的行动。避免绝对吉凶断语。医疗、法律、投资等重大问题必须建议咨询专业人士。以简体中文回答，控制在900字内。";

pub const DEFAULT_OPENAI_ENDPOINT: &str = "https://api.openai.com/v1";
pub const DEFAULT_DEEPSEEK_ENDPOINT: &str = "https://api.deepseek.com/v1";

pub const ENV_API_KEY: &str = "BUGUA_API_KEY";
pub const ENV_MODEL: &str = "BUGUA_MODEL";
pub const ENV_ENDPOINT: &str = "BUGUA_ENDPOINT";
pub const ENV_PROVIDER: &str = "BUGUA_PROVIDER";

const MISSING_MODEL: &str =
    "缺少模型名。请用 --model、环境变量 BUGUA_MODEL，或配置文件中的 model 提供（无内置默认）。";
const MISSING_KEY: &str = "缺少 API Key。请用 --key-stdin 从 stdin 读取、设置环境变量 BUGUA_API_KEY，或在配置文件中提供 api_key（不推荐把密钥写进命令行）。";

#[derive(Debug, Clone, Default)]
pub struct ConfigInputs {
    pub provider: Option<String>,
    pub endpoint: Option<String>,
    pub model: Option<String>,
    pub api_key: Option<String>,
    pub key_stdin: bool,
    pub config_path: Option<PathBuf>,
}

/// 解析完成的配置。`api_key` 可能为 None（仅 `--print-request` 允许）。
pub struct ResolvedConfig {
    pub provider: String,
    pub endpoint: String,
    pub model: String,
    pub api_key: Option<String>,
    /// 实际读取到的配置文件；用于权限风险提示。
    pub config_path: Option<PathBuf>,
}

impl fmt::Debug for ResolvedConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ResolvedConfig")
            .field("provider", &self.provider)
            .field("endpoint", &self.endpoint)
            .field("model", &self.model)
            .field(
                "api_key",
                &self
                    .api_key
                    .as_deref()
                    .map(redact_key)
                    .unwrap_or_else(|| "<未配置>".to_string()),
            )
            .field("config_path", &self.config_path)
            .finish()
    }
}

impl ResolvedConfig {
    /// `POST {endpoint}/chat/completions`；若用户已给出完整路径则不重复追加。
    pub fn chat_url(&self) -> String {
        let base = self.endpoint.trim_end_matches('/');
        if base.ends_with("/chat/completions") {
            base.to_string()
        } else {
            format!("{base}/chat/completions")
        }
    }

    pub fn redacted_key(&self) -> String {
        self.api_key
            .as_deref()
            .map(redact_key)
            .unwrap_or_else(|| "<redacted>".to_string())
    }

    /// 若使用了磁盘上的配置文件，提示权限风险（不回显任何配置值）。
    pub fn warnings(&self) -> Vec<String> {
        match &self.config_path {
            Some(path) => vec![format!(
                "警告：已读取配置文件 {}；该文件可能含 API Key，请确认权限仅限当前用户（Unix: chmod 600；Windows: icacls）。更安全的做法是用 BUGUA_API_KEY 或 --key-stdin。",
                path.display()
            )],
            None => Vec::new(),
        }
    }
}

fn non_empty(value: String) -> Option<String> {
    let trimmed = value.trim();
    if trimmed.is_empty() {
        None
    } else {
        Some(trimmed.to_string())
    }
}

fn env_value(env: &dyn Fn(&str) -> Option<String>, name: &str) -> Option<String> {
    env(name).and_then(non_empty)
}

/// 默认配置文件路径：`$XDG_CONFIG_HOME/bugua/config.toml` 或
/// `~/.config/bugua/config.toml`。
pub fn default_config_path(env: &dyn Fn(&str) -> Option<String>) -> Option<PathBuf> {
    if let Some(xdg) = env("XDG_CONFIG_HOME").and_then(non_empty) {
        return Some(Path::new(&xdg).join("bugua").join("config.toml"));
    }
    let home = env("HOME")
        .and_then(non_empty)
        .or_else(|| env("USERPROFILE").and_then(non_empty))?;
    Some(
        Path::new(&home)
            .join(".config")
            .join("bugua")
            .join("config.toml"),
    )
}

fn default_endpoint(provider: &str) -> Option<&'static str> {
    match provider {
        "openai" => Some(DEFAULT_OPENAI_ENDPOINT),
        "deepseek" => Some(DEFAULT_DEEPSEEK_ENDPOINT),
        _ => None,
    }
}

/// 解析配置，优先级：命令行参数 > 环境变量 > 配置文件 > 内置默认。
///
/// `stdin_key` 是调用方在 `--key-stdin` 时从 stdin 读到的密钥；
/// 它视为命令行来源。若不需要密钥（`--print-request`），解析仍会成功，
/// 只是 `api_key` 为 None。
pub fn resolve_config(
    inputs: &ConfigInputs,
    env: &dyn Fn(&str) -> Option<String>,
    stdin_key: Option<String>,
) -> Result<ResolvedConfig, Error> {
    let explicit_path = inputs.config_path.clone();
    let path = match explicit_path.clone() {
        Some(path) => Some(path),
        None => default_config_path(env),
    };

    let mut file_values: HashMap<String, String> = HashMap::new();
    let mut loaded_path = None;
    if let Some(path) = path {
        match std::fs::read_to_string(&path) {
            Ok(text) => {
                file_values = parse_config(&text).map_err(|err| {
                    Error::usage(format!("配置文件 {} 解析失败：{err}", path.display()))
                })?;
                loaded_path = Some(path);
            }
            Err(err) if err.kind() == std::io::ErrorKind::NotFound => {
                if explicit_path.is_some() {
                    return Err(Error::usage(format!("配置文件不存在：{}", path.display())));
                }
            }
            Err(err) => {
                if explicit_path.is_some() {
                    return Err(Error::usage(format!(
                        "无法读取配置文件 {}：{err}",
                        path.display()
                    )));
                }
                // 默认路径不可读时不阻断：命令行/环境变量仍可完成配置。
            }
        }
    }

    let provider = inputs
        .provider
        .clone()
        .and_then(non_empty)
        .or_else(|| env_value(env, ENV_PROVIDER))
        .or_else(|| file_values.get("provider").cloned().and_then(non_empty))
        .unwrap_or_else(|| "openai".to_string());
    let provider_lower = provider.to_ascii_lowercase();

    let endpoint = inputs
        .endpoint
        .clone()
        .and_then(non_empty)
        .or_else(|| env_value(env, ENV_ENDPOINT))
        .or_else(|| file_values.get("endpoint").cloned().and_then(non_empty))
        .or_else(|| default_endpoint(&provider_lower).map(|url| url.to_string()))
        .ok_or_else(|| {
            Error::usage(format!(
                "provider「{provider}」没有内置接口地址，请用 --endpoint、环境变量 BUGUA_ENDPOINT 或配置文件 endpoint 指定。"
            ))
        })?;
    let endpoint = endpoint.trim_end_matches('/').to_string();
    let endpoint_lower = endpoint.to_ascii_lowercase();
    if !(endpoint_lower.starts_with("http://") || endpoint_lower.starts_with("https://")) {
        return Err(Error::usage(
            "endpoint 必须以 http:// 或 https:// 开头（例如 https://api.openai.com/v1）。",
        ));
    }

    let model = inputs
        .model
        .clone()
        .and_then(non_empty)
        .or_else(|| env_value(env, ENV_MODEL))
        .or_else(|| file_values.get("model").cloned().and_then(non_empty))
        .ok_or_else(|| Error::usage(MISSING_MODEL))?;

    let mut api_key = inputs.api_key.clone().and_then(non_empty);
    if inputs.key_stdin || stdin_key.is_some() {
        let stdin_key = stdin_key
            .and_then(non_empty)
            .ok_or_else(|| Error::usage("已指定 --key-stdin，但没有从 stdin 读到非空密钥。"))?;
        if api_key.is_some() {
            return Err(Error::usage(
                "--api-key 与 --key-stdin 不能同时使用。".to_string(),
            ));
        }
        api_key = Some(stdin_key);
    }
    let api_key = api_key
        .or_else(|| env_value(env, ENV_API_KEY))
        .or_else(|| file_values.get("api_key").cloned().and_then(non_empty));
    if let Some(key) = &api_key {
        // 防止密钥中的换行/控制字符造成 curl 头注入；错误信息不回显密钥。
        if key.chars().any(char::is_control) {
            return Err(Error::usage(
                "API Key 含非法控制字符（换行、制表等），已拒绝使用。",
            ));
        }
    }

    Ok(ResolvedConfig {
        provider,
        endpoint,
        model,
        api_key,
        config_path: loaded_path,
    })
}

/// 从 stdin 读取 API Key（去掉首尾空白；不回显）。
pub fn read_key_from_stdin() -> Result<String, Error> {
    let mut buffer = String::new();
    // 只读一行：既支持 `echo "$KEY" | bugua ...`，也支持交互输入后回车。
    std::io::stdin()
        .lock()
        .read_line(&mut buffer)
        .map_err(|err| Error::usage(format!("从 stdin 读取 API Key 失败：{err}")))?;
    non_empty(buffer).ok_or_else(|| Error::usage("从 stdin 读取的 API Key 为空。"))
}

/// 极简 `key = "value"` 配置解析。
///
/// 支持：`#` 整行注释、空行、`[section]`（忽略）、双引号/单引号字符串、
/// 双引号内的 `\" \\ \n \t \r` 转义、未加引号的值（到行尾）。
/// 不支持数组、嵌套表、多行字符串。错误信息只报行号，不回显值。
pub fn parse_config(text: &str) -> Result<HashMap<String, String>, String> {
    let mut values = HashMap::new();
    for (offset, raw) in text.lines().enumerate() {
        let line_no = offset + 1;
        let line = raw.trim();
        if line.is_empty() || line.starts_with('#') || line.starts_with('[') {
            continue;
        }
        let (key, value) = line
            .split_once('=')
            .ok_or_else(|| format!("第 {line_no} 行缺少「=」（内容未回显）"))?;
        let key = key.trim();
        if key.is_empty() {
            return Err(format!("第 {line_no} 行键名为空"));
        }
        if key.contains(char::is_whitespace) {
            return Err(format!("第 {line_no} 行键名含空白"));
        }
        let key = key.to_ascii_lowercase();
        if values.contains_key(&key) {
            return Err(format!("第 {line_no} 行键「{key}」重复"));
        }
        let value = parse_config_value(value.trim())
            .map_err(|err| format!("第 {line_no} 行：{err}（内容未回显）"))?;
        values.insert(key, value);
    }
    Ok(values)
}

fn parse_config_value(value: &str) -> Result<String, String> {
    let chars: Vec<char> = value.chars().collect();
    if chars.is_empty() {
        return Ok(String::new());
    }
    let quote = chars[0];
    if quote == '"' || quote == '\'' {
        let mut out = String::new();
        let mut index = 1usize;
        while index < chars.len() {
            let ch = chars[index];
            if ch == quote {
                let rest: String = chars[index + 1..].iter().collect();
                let rest = rest.trim();
                if !rest.is_empty() && !rest.starts_with('#') {
                    return Err("引号后有多余内容".to_string());
                }
                return Ok(out);
            }
            if ch == '\\' && quote == '"' {
                index += 1;
                match chars.get(index) {
                    Some('n') => out.push('\n'),
                    Some('t') => out.push('\t'),
                    Some('r') => out.push('\r'),
                    Some('\\') => out.push('\\'),
                    Some('"') => out.push('"'),
                    Some(other) => {
                        out.push('\\');
                        out.push(*other);
                    }
                    None => return Err("转义序列未完成".to_string()),
                }
            } else {
                out.push(ch);
            }
            index += 1;
        }
        return Err("引号未闭合".to_string());
    }

    // 未加引号：遇到行内注释（空白 + #）即截断。
    let mut end = chars.len();
    for i in 0..chars.len() {
        if chars[i] == '#' && i > 0 && (chars[i - 1] == ' ' || chars[i - 1] == '\t') {
            end = i;
            break;
        }
    }
    Ok(chars[..end].iter().collect::<String>().trim().to_string())
}

/// API Key 脱敏：保留前 3 位与后 2 位，形如 `sk-****yz`。
pub fn redact_key(key: &str) -> String {
    let chars: Vec<char> = key.chars().collect();
    if chars.len() < 6 {
        return "****".to_string();
    }
    let head: String = chars[..3].iter().collect();
    let tail: String = chars[chars.len() - 2..].iter().collect();
    format!("{head}****{tail}")
}

/// 把错误信息中可能出现的完整密钥替换为脱敏形式。
fn sanitize(message: &str, key: Option<&str>) -> String {
    match key {
        Some(key) if !key.is_empty() => message.replace(key, &redact_key(key)),
        _ => message.to_string(),
    }
}

fn source_label(reading: &Reading<'_>, hex_index: u8) -> &'static str {
    let ben = reading.ben.index == hex_index;
    let bian = reading.bian.map(|h| h.index) == Some(hex_index);
    match (ben, bian) {
        (true, true) => "本卦/变卦",
        (true, false) => "本卦",
        (false, true) => "变卦",
        (false, false) => "卦",
    }
}

fn question_text(question: Option<&str>) -> &str {
    question
        .map(str::trim)
        .filter(|text| !text.is_empty())
        .unwrap_or("（未提供具体问题；请依经文作处境阐释，不作预测。）")
}

/// 构造发给模型的 user 消息，必须包含程序算出的主读文本原文。
pub fn build_user_message(reading: &Reading<'_>, question: Option<&str>) -> String {
    let mut out = String::new();
    out.push_str(&format!("【所问】{}\n", question_text(question)));
    out.push_str(&format!(
        "【爻值】{}（自初爻至上爻）\n",
        values_text(&reading.values)
    ));
    out.push_str(&format!(
        "【本卦】{}（{}，{}）\n",
        reading.ben.name, reading.ben.full_name, reading.ben.symbol
    ));
    if let Some(bian) = reading.bian {
        out.push_str(&format!(
            "【变卦】{}（{}，{}）\n",
            bian.name, bian.full_name, bian.symbol
        ));
    } else {
        out.push_str("【变卦】无（六爻皆静）\n");
    }
    if reading.moving.is_empty() {
        out.push_str("【动爻】无\n");
    } else {
        let names: Vec<String> = reading
            .moving
            .iter()
            .map(|&position| crate::data::yao_title(position, reading.ben.lines[position] == 1))
            .collect();
        out.push_str(&format!(
            "【动爻】{}（共 {} 爻）\n",
            names.join("、"),
            names.len()
        ));
    }
    out.push_str(&format!(
        "【主读规则】第 {} 条：{}\n",
        reading.rule.ordinal(),
        reading.rule.explanation()
    ));
    out.push_str("【主读文本】\n");
    for item in &reading.items {
        render_item_for_prompt(&mut out, reading, item);
    }

    // 附上主读涉及卦的少量注疏，供模型区分经文、注疏与现代诠释。
    let mut used: Vec<u8> = Vec::new();
    for item in &reading.items {
        if !used.contains(&item.hex_index) {
            used.push(item.hex_index);
        }
    }
    let mut note_lines = String::new();
    for hex_index in used {
        let Some(hex) = crate::data::core().hexagram(hex_index) else {
            continue;
        };
        for note in extras::extras().notes_for(hex_index).take(2) {
            note_lines.push_str(&format!(
                "- 〔{}·{}〕{}：{}\n",
                hex.name,
                note.section,
                note.source,
                clip(&note.note.replace('\n', " "), 280)
            ));
        }
    }
    if !note_lines.is_empty() {
        out.push_str("【参考注疏（节引）】\n");
        out.push_str(&note_lines);
    }

    out.push_str(
        "【要求】严格依据以上经文与注疏作答；不得声称能预测未来；若问题涉及医疗、法律、投资、隐私或生死，请建议咨询专业人士。\n",
    );
    out
}

fn render_item_for_prompt(out: &mut String, reading: &Reading<'_>, item: &ReadItem<'_>) {
    out.push_str(&format!(
        "- {}·{}·{}：{}\n",
        source_label(reading, item.hex_index),
        item.hex_name,
        item.title,
        item.text
    ));
    if let Some(xiao) = item.xiao_xiang {
        if !xiao.is_empty() {
            out.push_str(&format!("  象曰：{xiao}\n"));
        }
    }
}

/// OpenAI 兼容请求体。
pub fn build_request_body(model: &str, reading: &Reading<'_>, question: Option<&str>) -> String {
    let user = build_user_message(reading, question);
    Json::object(vec![
        ("model", Json::str(model)),
        (
            "messages",
            Json::Array(vec![
                Json::object(vec![
                    ("role", Json::str("system")),
                    ("content", Json::str(SYSTEM_PROMPT)),
                ]),
                Json::object(vec![
                    ("role", Json::str("user")),
                    ("content", Json::str(user)),
                ]),
            ]),
        ),
        ("stream", Json::Bool(false)),
    ])
    .compact()
}

/// `--print-request` 的审计视图：不发送，Authorization 只显示脱敏值。
pub fn format_request_preview(config: &ResolvedConfig, body: &str) -> String {
    // 即使用户把密钥误写进问题，也不让它在审计视图里完整出现。
    let body = sanitize(body, config.api_key.as_deref());
    format!(
        "POST {}\nAuthorization: Bearer {}\nContent-Type: application/json\n\n{}\n",
        config.chat_url(),
        config.redacted_key(),
        body
    )
}

/// 经系统 curl 发送请求。请求体从 stdin 喂入，参数以数组传递，不经过 shell。
pub fn send_with_curl(config: &ResolvedConfig, body: &str) -> Result<String, Error> {
    send_with_program("curl", config, body)
}

/// 实际传输实现。把可执行文件名参数化，便于在不发网络请求的前提下
/// 测试「找不到 curl」的退出码。
fn send_with_program(program: &str, config: &ResolvedConfig, body: &str) -> Result<String, Error> {
    let key = config
        .api_key
        .as_deref()
        .ok_or_else(|| Error::usage(MISSING_KEY))?;
    let url = config.chat_url();

    let mut command = Command::new(program);
    command
        .arg("--silent")
        .arg("--show-error")
        .arg("--location")
        .arg("--max-time")
        .arg("120")
        .arg("--request")
        .arg("POST")
        .arg("--header")
        .arg("Content-Type: application/json")
        .arg("--header")
        .arg(format!("Authorization: Bearer {key}"))
        .arg("--data-binary")
        .arg("@-")
        .arg("--write-out")
        .arg("%{http_code}")
        .arg(&url)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    let mut child = command.spawn().map_err(|err| {
        if err.kind() == std::io::ErrorKind::NotFound {
            Error::missing_curl()
        } else {
            Error::network(format!("无法启动 curl：{err}"))
        }
    })?;

    {
        let mut stdin = child
            .stdin
            .take()
            .ok_or_else(|| Error::network("无法连接 curl 的 stdin。".to_string()))?;
        stdin
            .write_all(body.as_bytes())
            .map_err(|err| Error::network(format!("向 curl 写入请求体失败：{err}")))?;
        // stdin 在此 drop，curl 才会结束读取。
    }

    let output = child
        .wait_with_output()
        .map_err(|err| Error::network(format!("等待 curl 结束失败：{err}")))?;
    let stderr = sanitize(&String::from_utf8_lossy(&output.stderr), Some(key));
    let stdout = String::from_utf8_lossy(&output.stdout).to_string();

    if !output.status.success() {
        let code = output
            .status
            .code()
            .map(|code| code.to_string())
            .unwrap_or_else(|| "未知".to_string());
        return Err(Error::network(format!(
            "curl 请求失败（退出码 {code}）：{}",
            clip(stderr.trim(), 500)
        )));
    }

    let (response_body, status) = split_http_status(&stdout);
    if status == 0 {
        return Err(Error::network(
            "curl 未返回 HTTP 状态码，无法确认接口响应。".to_string(),
        ));
    }
    if !(200..300).contains(&status) {
        let detail = json::extract_api_error(response_body)
            .unwrap_or_else(|| clip(response_body.trim(), 500));
        return Err(Error::network(format!(
            "接口返回 HTTP {status}：{}",
            sanitize(&detail, Some(key))
        )));
    }
    Ok(response_body.to_string())
}

fn split_http_status(stdout: &str) -> (&str, u16) {
    let bytes = stdout.as_bytes();
    if bytes.len() >= 3 {
        let tail = &bytes[bytes.len() - 3..];
        if tail.iter().all(u8::is_ascii_digit) {
            if let Ok(status) = stdout[stdout.len() - 3..].parse::<u16>() {
                return (&stdout[..stdout.len() - 3], status);
            }
        }
    }
    (stdout, 0)
}

/// 从响应文本提取 `choices[0].message.content`。
pub fn extract_content(response_body: &str) -> Result<String, Error> {
    let value = json::parse(response_body)
        .map_err(|err| Error::response_parse(format!("响应不是合法 JSON：{err}")))?;
    json::extract_content(&value)
        .map(|content| content.to_string())
        .map_err(Error::response_parse)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::data::core;
    use crate::reading::Reading;
    use std::sync::atomic::{AtomicU64, Ordering};

    static TEMP_SEQ: AtomicU64 = AtomicU64::new(0);

    fn temp_config(text: &str) -> PathBuf {
        let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "bugua-config-test-{}-{}.toml",
            std::process::id(),
            seq
        ));
        std::fs::write(&path, text).unwrap();
        path
    }

    fn no_env(_name: &str) -> Option<String> {
        None
    }

    fn reading(values: [u8; 6]) -> Reading<'static> {
        Reading::build(core(), &values).unwrap()
    }

    #[test]
    fn redacts_api_keys() {
        assert_eq!(redact_key("sk-abc123xyz"), "sk-****yz");
        assert_eq!(redact_key("abcde"), "****");
        assert!(!redact_key("sk-very-secret-value").contains("very-secret"));
    }

    #[test]
    fn config_parser_handles_quotes_comments_and_urls() {
        let config = parse_config(
            r#"
# 注释
endpoint = "https://api.deepseek.com/v1"
model = 'deepseek-chat'
provider = deepseek
api_key = "sk-a\"b\\c" # 行内注释
unknown_key = value
[section]
"#,
        )
        .unwrap();
        assert_eq!(
            config.get("endpoint").unwrap(),
            "https://api.deepseek.com/v1"
        );
        assert_eq!(config.get("model").unwrap(), "deepseek-chat");
        assert_eq!(config.get("provider").unwrap(), "deepseek");
        assert_eq!(config.get("api_key").unwrap(), "sk-a\"b\\c");
        assert_eq!(config.get("unknown_key").unwrap(), "value");
    }

    #[test]
    fn config_parser_errors_do_not_echo_values() {
        let err = parse_config("api_key = \"sk-super-secret").unwrap_err();
        assert!(
            !err.contains("sk-super-secret"),
            "错误信息泄露了密钥：{err}"
        );
        let err = parse_config("api_key = \"sk-secret\" trailing").unwrap_err();
        assert!(!err.contains("sk-secret"));
    }

    #[test]
    fn config_priority_is_cli_then_env_then_file() {
        let path = temp_config(
            r#"
provider = "custom"
endpoint = "https://file.example/v1"
model = "file-model"
api_key = "file-key"
"#,
        );
        let env = |name: &str| match name {
            ENV_MODEL => Some("env-model".to_string()),
            ENV_API_KEY => Some("env-key".to_string()),
            _ => None,
        };
        let inputs = ConfigInputs {
            model: Some("cli-model".to_string()),
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let config = resolve_config(&inputs, &env, None).unwrap();
        assert_eq!(config.model, "cli-model"); // 命令行最高
        assert_eq!(config.api_key.as_deref(), Some("env-key")); // 其次环境变量
        assert_eq!(config.endpoint, "https://file.example/v1"); // 最后配置文件
        assert_eq!(config.provider, "custom");
        let warnings = config.warnings();
        assert_eq!(warnings.len(), 1);
        assert!(warnings[0].contains("配置文件"));
        assert!(!warnings[0].contains("file-key"));
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn config_file_values_are_used_when_nothing_else_provided() {
        let path = temp_config(
            "endpoint = \"https://file.example/v1\"\nmodel = \"file-model\"\napi_key = \"file-key\"\n",
        );
        let inputs = ConfigInputs {
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let config = resolve_config(&inputs, &no_env, None).unwrap();
        assert_eq!(config.provider, "openai");
        assert_eq!(config.endpoint, "https://file.example/v1");
        assert_eq!(config.model, "file-model");
        assert_eq!(config.api_key.as_deref(), Some("file-key"));
        assert_eq!(
            config.chat_url(),
            "https://file.example/v1/chat/completions"
        );
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn missing_model_is_a_clear_parameter_error() {
        let path = temp_config("# 空配置\n");
        let inputs = ConfigInputs {
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let err = resolve_config(&inputs, &no_env, None).unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::Usage);
        assert!(err.message.contains("--model"));
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn stdin_key_is_used_and_conflicts_with_api_key() {
        let path = temp_config("model = \"m\"\nendpoint = \"https://example.com/v1\"\n");
        let inputs = ConfigInputs {
            key_stdin: true,
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let config = resolve_config(&inputs, &no_env, Some("sk-stdin-1234\n".to_string())).unwrap();
        assert_eq!(config.api_key.as_deref(), Some("sk-stdin-1234"));

        let conflict = ConfigInputs {
            api_key: Some("sk-cli-1234".to_string()),
            key_stdin: true,
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let err =
            resolve_config(&conflict, &no_env, Some("sk-stdin-1234".to_string())).unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::Usage);
        assert!(err.message.contains("不能同时"));
        assert!(!err.message.contains("sk-stdin-1234"));
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn custom_provider_requires_endpoint() {
        let path = temp_config("# 空配置\n");
        let inputs = ConfigInputs {
            provider: Some("custom".to_string()),
            model: Some("m".to_string()),
            api_key: Some("sk-test".to_string()),
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let err = resolve_config(&inputs, &no_env, None).unwrap_err();
        assert!(err.message.contains("--endpoint"));
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn rejects_control_characters_in_key_without_echoing_it() {
        let path = temp_config("model = \"m\"\nendpoint = \"https://example.com/v1\"\n");
        let inputs = ConfigInputs {
            api_key: Some("sk-secret\nInjected: yes".to_string()),
            config_path: Some(path.clone()),
            ..Default::default()
        };
        let err = resolve_config(&inputs, &no_env, None).unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::Usage);
        assert!(!err.message.contains("sk-secret"));
        std::fs::remove_file(path).ok();
    }

    #[test]
    fn missing_key_does_not_spawn_curl() {
        let config = ResolvedConfig {
            provider: "openai".to_string(),
            endpoint: DEFAULT_OPENAI_ENDPOINT.to_string(),
            model: "test".to_string(),
            api_key: None,
            config_path: None,
        };
        let err = send_with_curl(&config, "{}").unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::Usage);
        assert_eq!(err.exit_code(), 2);
        assert!(err.message.contains("BUGUA_API_KEY"));
    }

    #[test]
    fn missing_curl_maps_to_exit_code_3() {
        let config = ResolvedConfig {
            provider: "openai".to_string(),
            endpoint: DEFAULT_OPENAI_ENDPOINT.to_string(),
            model: "test".to_string(),
            api_key: Some("sk-test-1234".to_string()),
            config_path: None,
        };
        let err = send_with_program("bugua-no-such-curl-xyz", &config, "{}").unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::MissingCurl);
        assert_eq!(err.exit_code(), 3);
        assert_eq!(
            err.message,
            "未找到 curl。可用 --print-request 打印请求体后自行投递，或安装 curl。"
        );
    }

    #[test]
    fn request_body_contains_main_reading_text_and_system_prompt() {
        // 乾九五动：主读文本必须是「九五」爻辞原文。
        let reading = reading([7, 7, 7, 7, 9, 7]);
        let body = build_request_body("test-model", &reading, Some("我该如何推进项目？"));
        assert!(body.contains("\"model\":\"test-model\""));
        assert!(body.contains("\"messages\""));
        assert!(body.contains("飞龙在天，利见大人。"));
        assert!(body.contains("九五"));
        assert!(body.contains("我该如何推进项目？"));
        assert!(body.contains(SYSTEM_PROMPT), "system prompt 必须逐字使用");
        assert!(!body.contains("api_key"));
        // 请求体本身可被本项目的 JSON 解析器读回。
        let parsed = json::parse(&body).unwrap();
        let messages = parsed.get("messages").and_then(Json::as_array).unwrap();
        assert_eq!(messages.len(), 2);
        assert_eq!(
            messages[0].get("content").and_then(Json::as_str),
            Some(SYSTEM_PROMPT)
        );
    }

    #[test]
    fn request_preview_never_contains_real_key() {
        let config = ResolvedConfig {
            provider: "openai".to_string(),
            endpoint: DEFAULT_OPENAI_ENDPOINT.to_string(),
            model: "test-model".to_string(),
            api_key: Some("sk-abc123xyz".to_string()),
            config_path: None,
        };
        let reading = reading([7, 7, 7, 7, 7, 7]);
        let body = build_request_body("test-model", &reading, None);
        let preview = format_request_preview(&config, &body);
        assert!(preview.contains("POST https://api.openai.com/v1/chat/completions"));
        assert!(preview.contains("Bearer sk-****yz"));
        assert!(!preview.contains("sk-abc123xyz"));
        assert!(preview.contains("\"model\":\"test-model\""));
        assert!(preview.contains("乾"));
        assert!(preview.contains("卦辞"));

        let risky = build_request_body("test-model", &reading, Some("我的密钥是 sk-abc123xyz"));
        let preview = format_request_preview(&config, &risky);
        assert!(!preview.contains("sk-abc123xyz"));
        assert!(preview.contains("sk-****yz"));
    }

    #[test]
    fn extracts_content_or_reports_parse_errors() {
        let good = r#"{"choices":[{"message":{"content":"解读正文"}}]}"#;
        assert_eq!(extract_content(good).unwrap(), "解读正文");
        let err = extract_content("not-json").unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::ResponseParse);
        assert!(err.message.contains("JSON"));
        let err = extract_content(r#"{"choices":[]}"#).unwrap_err();
        assert_eq!(err.kind, crate::error::ErrorKind::ResponseParse);
    }

    #[test]
    fn status_split_works() {
        assert_eq!(
            split_http_status("{\"ok\":true}200"),
            ("{\"ok\":true}", 200)
        );
        assert_eq!(split_http_status("body"), ("body", 0));
        assert_eq!(split_http_status("x500"), ("x", 500));
    }
}
