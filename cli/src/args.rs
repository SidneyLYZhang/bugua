//! 手工参数解析（不依赖 clap）。

use crate::cast::CastMethod;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Command {
    List,
    Gua,
    Read,
    Cast,
    Interpret,
}

impl Command {
    pub fn name(self) -> &'static str {
        match self {
            Command::List => "list",
            Command::Gua => "gua",
            Command::Read => "read",
            Command::Cast => "cast",
            Command::Interpret => "interpret",
        }
    }

    pub fn parse(value: &str) -> Option<Self> {
        match value {
            "list" => Some(Command::List),
            "gua" => Some(Command::Gua),
            "read" => Some(Command::Read),
            "cast" => Some(Command::Cast),
            "interpret" => Some(Command::Interpret),
            _ => None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Options {
    pub command: Command,
    /// `gua` 的卦名/序号/卦符。
    pub target: Option<String>,
    /// `read` / `interpret` 的六位爻值。
    pub input: Option<String>,

    pub json: bool,
    pub no_color: bool,
    pub ascii: bool,
    pub from_top: bool,
    pub all_sections: bool,
    pub question: Option<String>,

    pub seed: Option<u64>,
    pub method: CastMethod,
    pub method_set: bool,

    pub provider: Option<String>,
    pub endpoint: Option<String>,
    pub model: Option<String>,
    pub api_key: Option<String>,
    pub key_stdin: bool,
    pub print_request: bool,
    pub config_path: Option<String>,
}

#[derive(Debug, Clone)]
pub enum ParseOutcome {
    Help,
    Version,
    Run(Box<Options>),
}

fn take_value(args: &[String], index: &mut usize, flag: &str) -> Result<String, String> {
    *index += 1;
    args.get(*index)
        .cloned()
        .ok_or_else(|| format!("选项 {flag} 需要一个值。"))
}

fn reject_inline(inline: Option<&str>, flag: &str) -> Result<(), String> {
    if inline.is_some() {
        Err(format!("选项 {flag} 不接受值。"))
    } else {
        Ok(())
    }
}

/// 解析命令行参数（不含 argv[0]）。
pub fn parse(args: &[String]) -> Result<ParseOutcome, String> {
    if args.is_empty() {
        return Ok(ParseOutcome::Help);
    }

    let mut command: Option<Command> = None;
    let mut positionals: Vec<String> = Vec::new();
    let mut options = Options {
        command: Command::List,
        target: None,
        input: None,
        json: false,
        no_color: false,
        ascii: false,
        from_top: false,
        all_sections: false,
        question: None,
        seed: None,
        method: CastMethod::Coin,
        method_set: false,
        provider: None,
        endpoint: None,
        model: None,
        api_key: None,
        key_stdin: false,
        print_request: false,
        config_path: None,
    };

    let mut index = 0usize;
    while index < args.len() {
        let arg = &args[index];
        if arg == "-h" || arg == "--help" {
            return Ok(ParseOutcome::Help);
        }
        if arg == "-V" || arg == "--version" {
            return Ok(ParseOutcome::Version);
        }

        if let Some(rest) = arg.strip_prefix("--") {
            let (name, inline) = match rest.split_once('=') {
                Some((name, value)) => (name, Some(value)),
                None => (rest, None),
            };
            let flag = format!("--{name}");
            match flag.as_str() {
                "--json" => {
                    reject_inline(inline, &flag)?;
                    options.json = true;
                }
                "--no-color" => {
                    reject_inline(inline, &flag)?;
                    options.no_color = true;
                }
                "--ascii" => {
                    reject_inline(inline, &flag)?;
                    options.ascii = true;
                }
                "--from-top" => {
                    reject_inline(inline, &flag)?;
                    options.from_top = true;
                }
                "--all-sections" => {
                    reject_inline(inline, &flag)?;
                    options.all_sections = true;
                }
                "--coin" => {
                    reject_inline(inline, &flag)?;
                    if options.method_set && options.method != CastMethod::Coin {
                        return Err("不能同时指定 --coin 与 --yarrow。".to_string());
                    }
                    options.method = CastMethod::Coin;
                    options.method_set = true;
                }
                "--yarrow" => {
                    reject_inline(inline, &flag)?;
                    if options.method_set && options.method != CastMethod::Yarrow {
                        return Err("不能同时指定 --coin 与 --yarrow。".to_string());
                    }
                    options.method = CastMethod::Yarrow;
                    options.method_set = true;
                }
                "--key-stdin" => {
                    reject_inline(inline, &flag)?;
                    options.key_stdin = true;
                }
                "--print-request" => {
                    reject_inline(inline, &flag)?;
                    options.print_request = true;
                }
                "--question" => {
                    options.question = Some(match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    });
                }
                "--seed" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    options.seed = Some(value.parse::<u64>().map_err(|_| {
                        format!(
                            "--seed 需要一个 0..=18446744073709551615 的整数，实际「{value}」。"
                        )
                    })?);
                }
                "--provider" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    if value.trim().is_empty() {
                        return Err("--provider 不能为空。".to_string());
                    }
                    options.provider = Some(value);
                }
                "--endpoint" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    if value.trim().is_empty() {
                        return Err("--endpoint 不能为空。".to_string());
                    }
                    options.endpoint = Some(value);
                }
                "--model" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    if value.trim().is_empty() {
                        return Err("--model 不能为空。".to_string());
                    }
                    options.model = Some(value);
                }
                "--api-key" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    if value.trim().is_empty() {
                        return Err("--api-key 不能为空；建议改用 --key-stdin。".to_string());
                    }
                    options.api_key = Some(value);
                }
                "--config" => {
                    let value = match inline {
                        Some(value) => value.to_string(),
                        None => take_value(args, &mut index, &flag)?,
                    };
                    if value.trim().is_empty() {
                        return Err("--config 不能为空。".to_string());
                    }
                    options.config_path = Some(value);
                }
                _ => return Err(format!("未知选项：{arg}")),
            }
        } else if arg.starts_with('-') && arg != "-" {
            return Err(format!("未知选项：{arg}"));
        } else if command.is_none() {
            command =
                Some(Command::parse(arg).ok_or_else(|| {
                    format!("未知命令：{arg}（可用 list/gua/read/cast/interpret）")
                })?);
        } else {
            positionals.push(arg.clone());
        }
        index += 1;
    }

    let command = command.ok_or_else(|| "缺少命令。".to_string())?;
    options.command = command;

    // 命令专属位置参数校验。
    match command {
        Command::List | Command::Cast => {
            if !positionals.is_empty() {
                return Err(format!(
                    "{} 命令不接受位置参数，多余：{}",
                    command.name(),
                    positionals.join(" ")
                ));
            }
        }
        Command::Gua => {
            if positionals.is_empty() {
                return Err("用法：bugua gua <卦名|序号|卦符>".to_string());
            }
            if positionals.len() > 1 {
                return Err(format!(
                    "gua 只接受一个卦名/序号/卦符，多余：{}",
                    positionals[1..].join(" ")
                ));
            }
            options.target = Some(positionals.remove(0));
        }
        Command::Read | Command::Interpret => {
            if positionals.is_empty() {
                return Err(format!(
                    "用法：bugua {} <6位爻值>（例如 798789）",
                    command.name()
                ));
            }
            if positionals.len() > 1 {
                return Err(format!(
                    "{} 只接受一个六位爻值，多余：{}",
                    command.name(),
                    positionals[1..].join(" ")
                ));
            }
            options.input = Some(positionals.remove(0));
        }
    }

    // 选项与命令的匹配校验。
    if options.from_top && command != Command::Read {
        return Err("仅 read 支持 --from-top。".to_string());
    }
    if options.seed.is_some() && command != Command::Cast {
        return Err("仅 cast 支持 --seed。".to_string());
    }
    if options.method_set && command != Command::Cast {
        return Err("仅 cast 支持 --coin/--yarrow。".to_string());
    }
    if options.all_sections && command != Command::Gua {
        return Err("仅 gua 支持 --all-sections。".to_string());
    }
    let interpret_only = options.provider.is_some()
        || options.endpoint.is_some()
        || options.model.is_some()
        || options.api_key.is_some()
        || options.key_stdin
        || options.print_request
        || options.config_path.is_some();
    if interpret_only && command != Command::Interpret {
        return Err(
            "仅 interpret 支持 --provider/--endpoint/--model/--api-key/--key-stdin/--print-request/--config。"
                .to_string(),
        );
    }
    if options.api_key.is_some() && options.key_stdin {
        return Err("--api-key 与 --key-stdin 不能同时使用。".to_string());
    }

    Ok(ParseOutcome::Run(Box::new(options)))
}

/// `--help` 文本。
pub fn help_text() -> String {
    format!(
        r#"bugua {version} —— 零第三方依赖的《周易》六十四卦命令行工具

用法：
  bugua list [--json]
  bugua gua <卦名|序号|卦符> [--all-sections] [--json]
  bugua read <6位爻值> [--from-top] [--question <文本>] [--json]
  bugua cast [--coin|--yarrow] [--seed <u64>] [--question <文本>] [--json]
  bugua interpret <6位爻值> [--question <文本>] [--provider <名称>] [--model <名称>]
                 [--endpoint <URL>] [--api-key <密钥>|--key-stdin] [--print-request] [--json]

公共选项：
  --json            输出机器可读 JSON（字段名英文小写下划线）
  --no-color        禁用 ANSI 颜色（也会识别 NO_COLOR 与 TERM=dumb）
  --ascii           用 ASCII 字符绘制卦象（======= / === ===）
  --question <文本> 记录所问之事，随结果一起显示
  -h, --help        显示本帮助
  -V, --version     显示版本

cast 选项：
  --coin            铜钱法（默认）：三枚铜钱，字 2、背 3，共掷 6 次
  --yarrow          揲蓍法：49 策，每爻三变，共 18 变
  --seed <u64>      确定性 splitmix64（可复现模式，仅供测试与教学）

gua 选项：
  --all-sections    额外显示彖传、大象传、文言

read 选项：
  --from-top        输入按自上而下排列，程序内部先反转

interpret 选项：
  --provider <名称> openai | deepseek | 自定义（默认 openai）
  --endpoint <URL>  覆盖接口基址（默认按 provider 选择）
  --model <名称>     模型名（必填，无内置默认）
  --api-key <密钥>   直接传密钥（会进入 shell 历史与进程列表，不推荐）
  --key-stdin        从 stdin 读取密钥（推荐）
  --config <路径>    覆盖默认配置文件 ~/.config/bugua/config.toml
  --print-request    只打印请求（Authorization 已脱敏）并以 0 退出，不发送
  配置优先级：命令行参数 > 环境变量 > 配置文件 > 内置默认。
  环境变量：BUGUA_API_KEY、BUGUA_MODEL、BUGUA_ENDPOINT、BUGUA_PROVIDER。

爻值与规则：
  6 老阴（动）  7 少阳（静）  8 少阴（静）  9 老阳（动）
  输入顺序默认自初爻至上爻（自下而上），共 6 个字符。
  主读文本依朱熹《易学启蒙》七条确定，程序不自行改选。

退出码：
  0 成功；1 内部错误；2 参数错误；3 未找到 curl；4 网络或 HTTP 错误；5 响应解析失败。

安全：
  API Key 绝不写入日志或错误信息；必须显示时脱敏为 sk-****xy 形式。
  配置文件位于磁盘时请确认权限（Unix: chmod 600；Windows: icacls）。
"#,
        version = env!("CARGO_PKG_VERSION")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(text: &str) -> Vec<String> {
        text.split_whitespace().map(|s| s.to_string()).collect()
    }

    fn run(text: &str) -> Options {
        match parse(&args(text)).unwrap() {
            ParseOutcome::Run(options) => *options,
            other => panic!("期望 Run，实际 {other:?}"),
        }
    }

    #[test]
    fn parses_read_with_options_in_any_order() {
        let options = run("--json read 798789 --from-top --question 事业");
        assert_eq!(options.command, Command::Read);
        assert_eq!(options.input.as_deref(), Some("798789"));
        assert!(options.json);
        assert!(options.from_top);
        assert_eq!(options.question.as_deref(), Some("事业"));

        let options = run("read --from-top 798789");
        assert!(options.from_top);
        assert_eq!(options.input.as_deref(), Some("798789"));
    }

    #[test]
    fn parses_gua_and_list() {
        let options = run("gua 乾 --all-sections");
        assert_eq!(options.command, Command::Gua);
        assert_eq!(options.target.as_deref(), Some("乾"));
        assert!(options.all_sections);
        let options = run("list");
        assert_eq!(options.command, Command::List);
        assert!(run("--json list").json);
    }

    #[test]
    fn parses_cast_seed_and_method() {
        let options = run("cast --seed 42 --yarrow --question 求职");
        assert_eq!(options.command, Command::Cast);
        assert_eq!(options.seed, Some(42));
        assert_eq!(options.method, CastMethod::Yarrow);
        assert_eq!(options.question.as_deref(), Some("求职"));
        let options = run("cast --seed=0");
        assert_eq!(options.seed, Some(0));
        assert_eq!(options.method, CastMethod::Coin);
    }

    #[test]
    fn parses_interpret_options() {
        let options = run(
            "interpret 798789 --provider deepseek --model deepseek-chat --api-key sk-test --print-request",
        );
        assert_eq!(options.command, Command::Interpret);
        assert_eq!(options.provider.as_deref(), Some("deepseek"));
        assert_eq!(options.model.as_deref(), Some("deepseek-chat"));
        assert_eq!(options.api_key.as_deref(), Some("sk-test"));
        assert!(options.print_request);
    }

    #[test]
    fn rejects_bad_usage() {
        for text in [
            "read",
            "gua",
            "gua 乾 坤",
            "list extra",
            "foo",
            "read 798789 --seed 1",
            "list --from-top",
            "cast --coin --yarrow",
            "read 798789 --model x",
            "interpret 798789 --api-key x --key-stdin",
            "read 798789 --unknown",
            "cast --seed abc",
        ] {
            assert!(parse(&args(text)).is_err(), "「{text}」应被拒绝");
        }
    }

    #[test]
    fn help_and_version() {
        assert!(matches!(
            parse(&args("--help")).unwrap(),
            ParseOutcome::Help
        ));
        assert!(matches!(parse(&[]).unwrap(), ParseOutcome::Help));
        assert!(matches!(parse(&args("-V")).unwrap(), ParseOutcome::Version));
        assert!(matches!(
            parse(&args("read --help")).unwrap(),
            ParseOutcome::Help
        ));
    }
}
