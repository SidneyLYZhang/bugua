//! 命令分发与 JSON 输出。

use std::io::IsTerminal;
use std::path::PathBuf;

use crate::args::{self, Command, Options, ParseOutcome};
use crate::cast::{self, CastMethod, CastResult};
use crate::data::{self, CoreData, Hexagram, Yao};
use crate::error::Error;
use crate::extras;
use crate::interpret;
use crate::json::Json;
use crate::reading::{self, values_text, ReadItem, Reading};
use crate::render::{self, Style};
use crate::rng::Random;

/// 运行环境。把终端能力与真实进程解耦，便于测试。
#[derive(Debug, Clone, Copy)]
pub struct Env {
    /// `NO_COLOR` 环境变量存在（不论取值）。
    pub no_color: bool,
    /// `TERM=dumb`。
    pub term_dumb: bool,
    /// stdout 是否连接到终端；重定向到文件/管道时关闭颜色。
    pub stdout_tty: bool,
}

impl Env {
    pub fn from_process() -> Self {
        Env {
            no_color: std::env::var_os("NO_COLOR").is_some(),
            term_dumb: std::env::var("TERM")
                .map(|term| term == "dumb")
                .unwrap_or(false),
            stdout_tty: std::io::stdout().is_terminal(),
        }
    }

    /// 测试与重定向输出用：完全禁用颜色。
    pub fn plain() -> Self {
        Env {
            no_color: true,
            term_dumb: false,
            stdout_tty: false,
        }
    }

    fn color_enabled(self, options: &Options) -> bool {
        !(options.no_color || self.no_color || self.term_dumb) && self.stdout_tty
    }
}

/// 命令结果：stdout 文本 + 需要写到 stderr 的警告。
#[derive(Debug, Clone)]
pub struct Output {
    pub text: String,
    pub warnings: Vec<String>,
}

impl Output {
    fn text(text: String) -> Self {
        Output {
            text,
            warnings: Vec::new(),
        }
    }
}

/// 执行一次 CLI 调用，返回应写到 stdout 的文本。
pub fn execute(argv: &[String], env: &Env) -> Result<Output, Error> {
    match args::parse(argv).map_err(Error::usage)? {
        ParseOutcome::Help => Ok(Output::text(args::help_text())),
        ParseOutcome::Version => Ok(Output::text(format!(
            "bugua {}\n",
            env!("CARGO_PKG_VERSION")
        ))),
        ParseOutcome::Run(options) => run(*options, *env),
    }
}

fn run(options: Options, env: Env) -> Result<Output, Error> {
    let style = Style::new(env.color_enabled(&options));
    let data = data::core();
    match options.command {
        Command::List => cmd_list(data, &options, style),
        Command::Gua => cmd_gua(data, &options, style),
        Command::Read => cmd_read(data, &options, style),
        Command::Cast => cmd_cast(data, &options, style),
        Command::Interpret => cmd_interpret(data, &options, style),
    }
}

fn json_text(value: &Json) -> String {
    format!("{}\n", value.pretty())
}

fn cmd_list(data: &CoreData, options: &Options, style: Style) -> Result<Output, Error> {
    if options.json {
        let hexagrams = data
            .hexagrams
            .iter()
            .map(hex_brief_json)
            .collect::<Vec<_>>();
        let value = Json::object(vec![
            ("command", Json::str("list")),
            ("ok", Json::Bool(true)),
            ("question", Json::opt_str(options.question.as_deref())),
            ("count", Json::num(hexagrams.len())),
            ("hexagrams", Json::Array(hexagrams)),
        ]);
        return Ok(Output::text(json_text(&value)));
    }
    Ok(Output::text(render::render_list(data, style)))
}

fn cmd_gua(data: &CoreData, options: &Options, style: Style) -> Result<Output, Error> {
    let target = options.target.as_deref().unwrap_or_default();
    let hex = data.find(target).ok_or_else(|| {
        let mut message = format!(
            "找不到卦「{}」。可用卦名（如 乾）、序号（1-64）或卦符（如 ䷀）。",
            target
        );
        if target.chars().count() == 6
            && target.chars().all(|ch| matches!(ch, '6' | '7' | '8' | '9'))
        {
            message.push_str(" 这看起来是六位爻值，请改用 bugua read。");
        }
        Error::usage(message)
    })?;

    if options.json {
        let value = Json::object(vec![
            ("command", Json::str("gua")),
            ("ok", Json::Bool(true)),
            ("question", Json::opt_str(options.question.as_deref())),
            ("all_sections", Json::Bool(options.all_sections)),
            ("hexagram", gua_json(data, hex, options.all_sections)),
            ("notes", notes_json(&[hex.index])),
            ("words", words_json(data, &[hex.index])),
            ("extras_available", Json::Bool(true)),
        ]);
        return Ok(Output::text(json_text(&value)));
    }
    Ok(Output::text(render::render_gua(
        data,
        hex,
        options.all_sections,
        options.ascii,
        style,
    )))
}

fn cmd_read(data: &CoreData, options: &Options, style: Style) -> Result<Output, Error> {
    let input = options.input.as_deref().unwrap_or_default();
    let values = reading::parse_values(input, options.from_top).map_err(Error::usage)?;
    let reading = Reading::build(data, &values).map_err(Error::internal)?;

    if options.json {
        let value = reading_json(
            data,
            &reading,
            "read",
            options.question.as_deref(),
            vec![
                ("from_top", Json::Bool(options.from_top)),
                ("input", Json::str(input)),
            ],
        );
        return Ok(Output::text(json_text(&value)));
    }

    let mut text = String::new();
    text.push_str(&format!(
        "爻值：{}（自初爻至上爻）\n",
        values_text(&reading.values)
    ));
    if let Some(question) = options.question.as_deref() {
        if !question.trim().is_empty() {
            text.push_str(&format!("所问：{}\n", question.trim()));
        }
    }
    text.push('\n');
    text.push_str(&render::render_reading_body(
        data,
        &reading,
        options.ascii,
        style,
    ));
    Ok(Output::text(text))
}

fn cmd_cast(data: &CoreData, options: &Options, style: Style) -> Result<Output, Error> {
    let mut rng = match options.seed {
        Some(seed) => Random::seeded(seed),
        None => Random::system().map_err(Error::internal)?,
    };
    let result = cast::cast(options.method, &mut rng).map_err(Error::internal)?;
    let reading = Reading::build(data, &result.values).map_err(Error::internal)?;

    if options.json {
        let value = reading_json(
            data,
            &reading,
            "cast",
            options.question.as_deref(),
            cast_extra_json(&result, options.seed),
        );
        return Ok(Output::text(json_text(&value)));
    }

    let mut text = String::new();
    text.push_str(&format!(
        "【起卦】{}（{}）\n",
        result.method.name(),
        match result.method {
            CastMethod::Coin => "三枚铜钱，掷 6 次，第 1 次为初爻",
            CastMethod::Yarrow => "49 策，每爻三变，共 18 变，第 1 爻为初爻",
        }
    ));
    text.push_str(&format!(
        "爻值：{}（自初爻至上爻）\n",
        values_text(&reading.values)
    ));
    match options.seed {
        Some(seed) => {
            text.push_str(&format!(
                "【可复现模式】使用 --seed {seed} 的确定性随机序列（splitmix64），仅供测试与教学复现。\n"
            ));
        }
        None => {
            text.push_str("随机源：操作系统密码学随机源，已混入起卦时刻。\n");
        }
    }
    if let Some(question) = options.question.as_deref() {
        if !question.trim().is_empty() {
            text.push_str(&format!("所问：{}\n", question.trim()));
        }
    }
    text.push('\n');
    text.push_str(&render::render_reading_body(
        data,
        &reading,
        options.ascii,
        style,
    ));
    Ok(Output::text(text))
}

fn cmd_interpret(data: &CoreData, options: &Options, style: Style) -> Result<Output, Error> {
    let input = options.input.as_deref().unwrap_or_default();
    let values = reading::parse_values(input, false).map_err(Error::usage)?;
    let reading = Reading::build(data, &values).map_err(Error::internal)?;

    let stdin_key = if options.key_stdin {
        Some(interpret::read_key_from_stdin()?)
    } else {
        None
    };
    let inputs = interpret::ConfigInputs {
        provider: options.provider.clone(),
        endpoint: options.endpoint.clone(),
        model: options.model.clone(),
        api_key: options.api_key.clone(),
        key_stdin: options.key_stdin,
        config_path: options.config_path.as_ref().map(PathBuf::from),
    };
    let env_lookup = |name: &str| std::env::var(name).ok();
    let config = interpret::resolve_config(&inputs, &env_lookup, stdin_key)?;
    let body = interpret::build_request_body(&config.model, &reading, options.question.as_deref());
    let warnings = config.warnings();

    if options.print_request {
        return Ok(Output {
            text: interpret::format_request_preview(&config, &body),
            warnings,
        });
    }

    let response_body = interpret::send_with_curl(&config, &body)?;
    let content = interpret::extract_content(&response_body)?;

    if options.json {
        let value = Json::object(vec![
            ("command", Json::str("interpret")),
            ("ok", Json::Bool(true)),
            ("provider", Json::str(&config.provider)),
            ("model", Json::str(&config.model)),
            ("endpoint", Json::str(config.chat_url())),
            ("question", Json::opt_str(options.question.as_deref())),
            (
                "read",
                reading_json(
                    data,
                    &reading,
                    "read",
                    options.question.as_deref(),
                    Vec::new(),
                ),
            ),
            ("content", Json::str(&content)),
        ]);
        return Ok(Output {
            text: json_text(&value),
            warnings,
        });
    }

    let mut text = String::new();
    text.push_str(&format!("模型：{}\n", config.model));
    text.push_str(&format!("接口：{}\n", config.chat_url()));
    if let Some(question) = options.question.as_deref() {
        if !question.trim().is_empty() {
            text.push_str(&format!("所问：{}\n", question.trim()));
        }
    }
    text.push('\n');
    text.push_str(&render::render_reading_body(
        data,
        &reading,
        options.ascii,
        style,
    ));
    text.push_str(&format!("\n{}\n", style.bold("【AI 解读】")));
    text.push_str(&content);
    if !content.ends_with('\n') {
        text.push('\n');
    }
    text.push_str(&format!(
        "{}\n",
        style.dim("（以上解读由 AI 生成，非预言；请以经文与注疏原文为准。）")
    ));
    Ok(Output { text, warnings })
}

fn hex_brief_json(hex: &Hexagram) -> Json {
    let (upper, lower) = data::upper_lower(hex);
    Json::object(vec![
        ("index", Json::num(hex.index)),
        ("symbol", Json::str(&hex.symbol)),
        ("name", Json::str(&hex.name)),
        ("full_name", Json::str(&hex.full_name)),
        ("lines", Json::str(data::lines_text(&hex.lines))),
        ("upper", Json::str(upper)),
        ("lower", Json::str(lower)),
        ("trigrams", Json::str(data::trigram_text(hex))),
    ])
}

fn hex_json(hex: &Hexagram) -> Json {
    let (upper, lower) = data::upper_lower(hex);
    Json::object(vec![
        ("index", Json::num(hex.index)),
        ("symbol", Json::str(&hex.symbol)),
        ("name", Json::str(&hex.name)),
        ("full_name", Json::str(&hex.full_name)),
        ("lines", Json::str(data::lines_text(&hex.lines))),
        ("upper", Json::str(upper)),
        ("lower", Json::str(lower)),
        ("judgment", Json::str(&hex.judgment)),
    ])
}

fn yao_json(yao: &Yao, position: Option<usize>) -> Json {
    let kind = if yao.name == "用九" {
        "use_nine"
    } else if yao.name == "用六" {
        "use_six"
    } else {
        "line"
    };
    Json::object(vec![
        (
            "position",
            match position {
                Some(position) => Json::num(position + 1),
                None => Json::Null,
            },
        ),
        ("kind", Json::str(kind)),
        ("name", Json::str(&yao.name)),
        ("text", Json::str(&yao.text)),
        ("xiao_xiang", Json::str(&yao.xiao_xiang)),
    ])
}

fn gua_json(data: &CoreData, hex: &Hexagram, all_sections: bool) -> Json {
    let mut yaos: Vec<Json> = (0..6)
        .filter_map(|position| {
            data.yao(hex.index, position)
                .map(|yao| yao_json(yao, Some(position)))
        })
        .collect();
    for special in ["用九", "用六"] {
        if let Some(yao) = data.special_yao(hex.index, special) {
            yaos.push(yao_json(yao, None));
        }
    }
    let entries = vec![
        ("index", Json::num(hex.index)),
        ("symbol", Json::str(&hex.symbol)),
        ("name", Json::str(&hex.name)),
        ("full_name", Json::str(&hex.full_name)),
        ("lines", Json::str(data::lines_text(&hex.lines))),
        ("upper", Json::str(data::upper_lower(hex).0)),
        ("lower", Json::str(data::upper_lower(hex).1)),
        ("judgment", Json::str(&hex.judgment)),
        ("tuan", Json::str(&hex.tuan)),
        ("xiang", Json::str(&hex.xiang)),
        ("wenyan", Json::str(&hex.wenyan)),
        ("all_sections", Json::Bool(all_sections)),
        ("yaos", Json::Array(yaos)),
    ];
    Json::object(entries)
}

fn item_json(item: &ReadItem<'_>) -> Json {
    Json::object(vec![
        ("kind", Json::str(item.kind.id())),
        ("rank", Json::str(item.rank.id())),
        ("rank_label", Json::str(item.rank.label())),
        (
            "source",
            Json::str(if item.from_changed { "bian" } else { "ben" }),
        ),
        ("hex", Json::str(item.hex_name)),
        ("hex_index", Json::num(item.hex_index)),
        (
            "position",
            match item.position {
                Some(position) => Json::num(position + 1),
                None => Json::Null,
            },
        ),
        ("title", Json::str(&item.title)),
        ("text", Json::str(item.text)),
        (
            "xiao_xiang",
            match item.xiao_xiang {
                Some(xiao) => Json::str(xiao),
                None => Json::Null,
            },
        ),
    ])
}

fn reading_json(
    data: &CoreData,
    reading: &Reading<'_>,
    command: &str,
    question: Option<&str>,
    extra: Vec<(&str, Json)>,
) -> Json {
    let moving_titles: Vec<Json> = reading
        .moving
        .iter()
        .map(|&position| Json::str(data.yao_title(reading.ben.index, position)))
        .collect();
    let moving_positions: Vec<Json> = reading
        .moving
        .iter()
        .map(|&position| Json::num(position + 1))
        .collect();
    let readings: Vec<Json> = reading.items.iter().map(item_json).collect();

    let mut used: Vec<u8> = Vec::new();
    for item in &reading.items {
        if !used.contains(&item.hex_index) {
            used.push(item.hex_index);
        }
    }

    let mut entries = vec![
        ("command", Json::str(command)),
        ("ok", Json::Bool(true)),
        ("question", Json::opt_str(question)),
        ("values", Json::str(values_text(&reading.values))),
        ("moving_count", Json::num(reading.moving.len())),
        ("moving_positions", Json::Array(moving_positions)),
        ("moving_titles", Json::Array(moving_titles)),
        ("ben", hex_json(reading.ben)),
        (
            "bian",
            match reading.bian {
                Some(bian) => hex_json(bian),
                None => Json::Null,
            },
        ),
        ("rule", Json::num(reading.rule.number())),
        ("rule_ordinal", Json::num(reading.rule.ordinal())),
        ("rule_text", Json::str(reading.rule.explanation())),
        ("readings", Json::Array(readings)),
        ("notes", notes_json(&used)),
        ("words", words_json(data, &used)),
        ("extras_available", Json::Bool(true)),
    ];
    entries.extend(extra);
    Json::object(entries)
}

fn note_json(note: &extras::Note) -> Json {
    Json::object(vec![
        ("hex_index", Json::num(note.hex_index)),
        ("id", Json::str(&note.id)),
        ("section", Json::str(&note.section)),
        ("quote", Json::str(&note.quote)),
        ("source", Json::str(&note.source)),
        ("source_ref", Json::str(&note.source_ref)),
        ("source_url", Json::str(&note.source_url)),
        ("note", Json::str(&note.note)),
        ("note_translation", Json::str(&note.note_translation)),
        ("quote_translation", Json::str(&note.quote_translation)),
    ])
}

fn notes_json(hex_indexes: &[u8]) -> Json {
    let data = extras::extras();
    let mut notes: Vec<Json> = Vec::new();
    for &hex_index in hex_indexes {
        for note in data.notes_for(hex_index) {
            notes.push(note_json(note));
        }
    }
    Json::Array(notes)
}

fn word_json(word: &extras::Word) -> Json {
    let readings = word
        .readings
        .iter()
        .map(|reading| {
            Json::object(vec![
                ("pinyin", Json::str(&reading.pinyin)),
                ("gloss", Json::str(&reading.gloss)),
            ])
        })
        .collect();
    Json::object(vec![
        ("char", Json::str(&word.character)),
        ("traditional", Json::str(&word.traditional)),
        ("level", Json::str(&word.level)),
        ("types", Json::str(&word.types)),
        ("readings", Json::Array(readings)),
        ("modern", Json::str(&word.modern)),
        ("shuowen", Json::str(&word.shuowen)),
        ("kangxi", Json::str(&word.kangxi)),
        ("note", Json::str(&word.note)),
        ("source_url", Json::str(&word.source_url)),
    ])
}

fn words_json(data: &CoreData, hex_indexes: &[u8]) -> Json {
    let extras_data = extras::extras();
    let mut seen: Vec<String> = Vec::new();
    let mut words: Vec<Json> = Vec::new();
    for &hex_index in hex_indexes {
        let Some(hex) = data.hexagram(hex_index) else {
            continue;
        };
        for word in extras_data.words_for_name(&hex.name) {
            if seen.iter().any(|character| character == &word.character) {
                continue;
            }
            seen.push(word.character.clone());
            words.push(word_json(word));
        }
    }
    Json::Array(words)
}

fn cast_extra_json(result: &CastResult, seed: Option<u64>) -> Vec<(&str, Json)> {
    let traces = match &result.yarrow {
        Some(lines) => Json::Array(
            lines
                .iter()
                .map(|line| {
                    Json::object(vec![
                        (
                            "changes",
                            Json::Array(line.changes.iter().map(|&c| Json::num(c)).collect()),
                        ),
                        ("balance", Json::num(line.balance)),
                        ("value", Json::num(line.value)),
                    ])
                })
                .collect(),
        ),
        None => Json::Null,
    };
    vec![
        ("method", Json::str(result.method.id())),
        ("method_name", Json::str(result.method.name())),
        (
            "seed",
            match seed {
                Some(seed) => Json::num(seed),
                None => Json::Null,
            },
        ),
        ("reproducible", Json::Bool(seed.is_some())),
        (
            "random_source",
            Json::str(if seed.is_some() {
                "seed"
            } else {
                "system_csprng"
            }),
        ),
        ("yarrow_traces", traces),
    ]
}

/// 供 main 在 `--json` 模式下输出错误对象。
pub fn error_json(message: &str) -> String {
    json_text(&Json::object(vec![
        ("ok", Json::Bool(false)),
        ("error", Json::str(message)),
    ]))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::error::ErrorKind;

    fn run(text: &str) -> Result<Output, Error> {
        let argv: Vec<String> = text.split_whitespace().map(|s| s.to_string()).collect();
        execute(&argv, &Env::plain())
    }

    #[test]
    fn list_json_has_64_consecutive_hexagrams() {
        let output = run("list --json").unwrap();
        assert!(output.warnings.is_empty());
        assert!(output.text.contains("\"count\": 64"));
        for index in 1..=64 {
            assert!(
                output.text.contains(&format!("\"index\": {index}")),
                "缺少第 {index} 卦"
            );
        }
    }

    #[test]
    fn list_text_has_header_and_64_rows() {
        let output = run("list").unwrap();
        assert_eq!(output.text.lines().count(), 65);
        assert!(output.text.contains("序号"));
        assert!(output.text.contains("䷀"));
    }

    #[test]
    fn read_output_contains_pair_and_rule() {
        let output = run("read 797977 --question 项目").unwrap();
        assert!(output.text.contains("本卦："));
        assert!(output.text.contains("变卦："));
        assert!(output.text.contains("二爻动"));
        assert!(output.text.contains("所问：项目"));
        assert!(!output.text.contains("\x1b["));
    }

    #[test]
    fn read_json_has_expected_fields() {
        let output = run("read 777777 --json").unwrap();
        assert!(output.text.contains("\"moving_count\": 0"));
        assert!(output.text.contains("\"bian\": null"));
        assert!(output.text.contains("\"rule\": 0"));
        assert!(output.text.contains("\"kind\": \"judgment\""));
        assert!(output.text.contains("\"notes\""));
    }

    #[test]
    fn read_from_top_reverses_input() {
        // 987876 自上而下输入等价于 678789 自下而上输入。
        let output = run("read 987876 --from-top --json").unwrap();
        let direct = run("read 678789 --json").unwrap();
        assert!(output.text.contains("\"values\": \"678789\""));
        assert!(direct.text.contains("\"values\": \"678789\""));
    }

    #[test]
    fn bad_input_is_usage_error() {
        for text in ["read 12345", "read 000000", "gua 不存在", "list extra"] {
            let err = run(text).unwrap_err();
            assert_eq!(err.kind, ErrorKind::Usage, "「{text}」");
            assert!(!err.message.is_empty());
        }
    }

    #[test]
    fn cast_seed_shows_reproducible_banner() {
        let output = run("cast --seed 42 --coin").unwrap();
        assert!(output.text.contains("可复现模式"));
        assert!(output.text.contains("--seed 42"));
        assert!(output.text.contains("爻值："));
        let json = run("cast --seed 42 --yarrow --json").unwrap();
        assert!(json.text.contains("\"reproducible\": true"));
        assert!(json.text.contains("\"method\": \"yarrow\""));
        assert!(json.text.contains("\"yarrow_traces\""));
    }

    #[test]
    fn gua_all_sections_include_treatises() {
        let output = run("gua 乾 --all-sections").unwrap();
        assert!(output.text.contains("【彖传】"));
        assert!(output.text.contains("【大象传】"));
        assert!(output.text.contains("【文言】"));
        assert!(output.text.contains("用九"));
        let normal = run("gua 乾").unwrap();
        assert!(!normal.text.contains("【彖传】"));
    }

    #[test]
    fn print_request_is_auditable_and_never_leaks_key() {
        let output = run(
            "interpret 777777 --model test-model --api-key sk-abc123xyz --endpoint https://example.com/v1 --question 测试 --print-request",
        )
        .unwrap();
        assert!(output
            .text
            .contains("POST https://example.com/v1/chat/completions"));
        assert!(output.text.contains("Bearer sk-****yz"));
        assert!(!output.text.contains("sk-abc123xyz"));
        assert!(output.text.contains("\"model\":\"test-model\""));
        assert!(output.text.contains(interpret::SYSTEM_PROMPT));
        assert!(output.text.contains("乾"));
        assert!(output.text.contains("卦辞"));
        assert!(output.text.contains("测试"));
    }

    #[test]
    fn interpret_without_model_is_parameter_error() {
        let err = run("interpret 777777 --api-key sk-test --print-request").unwrap_err();
        assert_eq!(err.kind, ErrorKind::Usage);
        assert!(err.message.contains("--model"));
    }
}
