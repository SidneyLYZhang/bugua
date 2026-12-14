//! 端到端测试：经 `execute` 走完整参数解析、数据匹配与输出。
//!
//! 不包含任何真实网络请求；`interpret` 只测 `--print-request`。

use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

use bugua::json::{self, Json};
use bugua::{execute, Env, ErrorKind};

static TEMP_SEQ: AtomicU64 = AtomicU64::new(0);

fn run(args: &[&str]) -> Result<bugua::Output, bugua::Error> {
    let argv: Vec<String> = args.iter().map(|arg| arg.to_string()).collect();
    execute(&argv, &Env::plain())
}

fn run_json(args: &[&str]) -> Json {
    let output = run(args).unwrap_or_else(|err| panic!("命令失败：{}", err.message));
    json::parse(output.text.trim()).expect("输出应是合法 JSON")
}

fn temp_config(text: &str) -> PathBuf {
    let seq = TEMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let path = std::env::temp_dir().join(format!("bugua-e2e-{}-{}.toml", std::process::id(), seq));
    std::fs::write(&path, text).unwrap();
    path
}

#[test]
fn list_json_has_exactly_64_consecutive_hexagrams() {
    let value = run_json(&["list", "--json"]);
    assert_eq!(value.get("count"), Some(&Json::Number("64".to_string())));
    let hexagrams = value.get("hexagrams").and_then(Json::as_array).unwrap();
    assert_eq!(hexagrams.len(), 64);
    for (offset, hex) in hexagrams.iter().enumerate() {
        assert_eq!(
            hex.get("index"),
            Some(&Json::Number((offset + 1).to_string())),
            "卦序必须连续"
        );
        assert!(
            hex.get("name").and_then(Json::as_str).is_some(),
            "第 {} 条缺少 name",
            offset + 1
        );
    }
    let text = run(&["list", "--json"]).unwrap().text;
    for offset in 0..64 {
        assert!(text.contains(&format!("\"index\": {}", offset + 1)));
    }
}

#[test]
fn every_hexagram_round_trips_through_read_json() {
    let core = bugua::data::core();
    for hex in &core.hexagrams {
        let static_values: String = hex
            .lines
            .iter()
            .map(|&line| if line == 1 { '7' } else { '8' })
            .collect();
        let value = run_json(&["read", &static_values, "--json"]);
        assert_eq!(
            value.get("ben").and_then(|ben| ben.get("index")),
            Some(&Json::Number(hex.index.to_string())),
            "第 {} 卦静爻序列 {}",
            hex.index,
            static_values
        );
        assert!(value.get("bian").unwrap().is_null());
        assert_eq!(
            value.get("moving_count"),
            Some(&Json::Number("0".to_string()))
        );

        let moving_values: String = hex
            .lines
            .iter()
            .map(|&line| if line == 1 { '9' } else { '6' })
            .collect();
        let value = run_json(&["read", &moving_values, "--json"]);
        assert_eq!(
            value.get("ben").and_then(|ben| ben.get("index")),
            Some(&Json::Number(hex.index.to_string()))
        );
        assert_eq!(value.get("rule"), Some(&Json::Number("6".to_string())));
        let bian_lines = value
            .get("bian")
            .and_then(|bian| bian.get("lines"))
            .and_then(Json::as_str)
            .expect("全动时应有变卦");
        let expected: String = hex
            .lines
            .iter()
            .map(|&line| if line == 1 { '0' } else { '1' })
            .collect();
        assert_eq!(
            bian_lines, expected,
            "第 {} 卦变卦应为阴阳互补卦",
            hex.index
        );
    }
}

#[test]
fn input_validation_returns_exit_code_2() {
    for bad in [
        "12345",
        "1234567",
        "000000",
        "77777a",
        "123456",
        "７７７７７７",
    ] {
        let err = run(&["read", bad]).expect_err("非法爻值应失败");
        assert_eq!(err.kind, ErrorKind::Usage, "输入 {bad}");
        assert_eq!(err.exit_code(), 2, "输入 {bad}");
        assert!(!err.message.is_empty());
    }
}

#[test]
fn n2_output_marks_higher_line_primary() {
    // 乾九二、九四动：以位置较高的九四为主。
    let output = run(&["read", "797977"]).unwrap();
    assert!(output.text.contains("二爻动"));
    assert!(output.text.contains("▍主读｜本卦·乾·九四"));
    assert!(output.text.contains("或跃在渊，无咎。"));
    assert!(output.text.contains("▍参读｜本卦·乾·九二"));
    assert!(output.text.contains("见龙在田，利见大人。"));
}

#[test]
fn n4_output_reads_changed_hexagram_static_lines() {
    // 大壮下四爻动，变卦坤；读坤六五、上六，以六五为主。
    let output = run(&["read", "999988"]).unwrap();
    assert!(output.text.contains("四爻动"));
    assert!(output.text.contains("本卦："));
    assert!(output.text.contains("变卦："));
    assert!(output.text.contains("▍主读｜变卦·坤·六五"));
    assert!(output.text.contains("黄裳，元吉。"));
    assert!(output.text.contains("▍参读｜变卦·坤·上六"));
    assert!(output.text.contains("龙战于野，其血玄黄。"));
}

#[test]
fn cast_seed_is_reproducible_and_labelled() {
    let first = run(&["cast", "--seed", "42", "--coin"]).unwrap();
    let second = run(&["cast", "--seed", "42", "--coin"]).unwrap();
    assert_eq!(first.text, second.text);
    assert!(first.text.contains("可复现模式"));
    assert!(first.text.contains("爻值："));
    let other = run(&["cast", "--seed", "43", "--coin"]).unwrap();
    assert_ne!(first.text, other.text);
}

#[test]
fn print_request_contains_reading_text_and_no_key() {
    let path = temp_config("# 测试用空配置\n");
    let path_text = path.to_str().unwrap();
    let output = run(&[
        "interpret",
        "777777",
        "--model",
        "test-model",
        "--api-key",
        "sk-abc123xyz",
        "--endpoint",
        "https://example.com/v1",
        "--question",
        "我该如何复盘这件事？",
        "--config",
        path_text,
        "--print-request",
    ])
    .unwrap();
    // 显式 --config 指向磁盘文件时会给出权限风险提示，但提示中不得含密钥。
    assert_eq!(output.warnings.len(), 1);
    assert!(!output.warnings[0].contains("sk-abc123xyz"));
    assert!(output
        .text
        .contains("POST https://example.com/v1/chat/completions"));
    assert!(output.text.contains("Bearer sk-****yz"));
    assert!(!output.text.contains("sk-abc123xyz"));
    assert!(output.text.contains("\"model\":\"test-model\""));
    assert!(output.text.contains(bugua::interpret::SYSTEM_PROMPT));
    assert!(output.text.contains("乾"));
    assert!(output.text.contains("卦辞"));
    assert!(output.text.contains("我该如何复盘这件事？"));
    let _ = std::fs::remove_file(path);
}

#[test]
fn config_file_key_is_used_but_redacted_and_warned() {
    let path =
        temp_config("endpoint = \"https://example.com/v1\"\napi_key = \"sk-config-secret\"\n");
    let path_text = path.to_str().unwrap();
    let output = run(&[
        "interpret",
        "777777",
        "--model",
        "test-model",
        "--config",
        path_text,
        "--print-request",
    ])
    .unwrap();
    assert_eq!(output.warnings.len(), 1);
    assert!(output.warnings[0].contains("配置文件"));
    assert!(!output.warnings[0].contains("sk-config-secret"));
    assert!(output.text.contains("Bearer sk-****et"));
    assert!(!output.text.contains("sk-config-secret"));
    let _ = std::fs::remove_file(path);
}

#[test]
fn missing_model_is_usage_error_without_network() {
    let path = temp_config("# 空配置\n");
    let path_text = path.to_str().unwrap();
    let err = run(&[
        "interpret",
        "777777",
        "--config",
        path_text,
        "--print-request",
    ])
    .expect_err("缺少 model 应失败");
    assert_eq!(err.kind, ErrorKind::Usage);
    assert_eq!(err.exit_code(), 2);
    assert!(err.message.contains("--model"));
    let _ = std::fs::remove_file(path);
}
