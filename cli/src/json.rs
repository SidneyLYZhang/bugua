//! 零依赖的 JSON 写出与最小解析器。
//!
//! 写出覆盖本工具需要的对象/数组/字符串/整数/布尔/null；
//! 解析只要求对 OpenAI 兼容响应足够健壮：字符串转义（含 `\uXXXX`
//! 与代理对）、嵌套对象/数组、跳过无关字段。不是完整 JSON 规范实现。

use std::fmt::Write as _;

#[derive(Debug, Clone, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    /// 保留原始数字字面量，避免浮点精度问题。
    Number(String),
    String(String),
    Array(Vec<Json>),
    Object(Vec<(String, Json)>),
}

impl Json {
    pub fn str(value: impl Into<String>) -> Self {
        Json::String(value.into())
    }

    pub fn num(value: impl ToString) -> Self {
        Json::Number(value.to_string())
    }

    pub fn object(entries: Vec<(&str, Json)>) -> Self {
        Json::Object(
            entries
                .into_iter()
                .map(|(key, value)| (key.to_string(), value))
                .collect(),
        )
    }

    pub fn opt_str(value: Option<&str>) -> Self {
        match value {
            Some(value) => Json::String(value.to_string()),
            None => Json::Null,
        }
    }

    pub fn as_str(&self) -> Option<&str> {
        match self {
            Json::String(value) => Some(value),
            _ => None,
        }
    }

    pub fn as_array(&self) -> Option<&[Json]> {
        match self {
            Json::Array(items) => Some(items),
            _ => None,
        }
    }

    pub fn as_object(&self) -> Option<&[(String, Json)]> {
        match self {
            Json::Object(entries) => Some(entries),
            _ => None,
        }
    }

    pub fn is_null(&self) -> bool {
        matches!(self, Json::Null)
    }

    /// 取对象字段；重复键取最后一个（与常见 JSON 实现一致）。
    pub fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Object(entries) => entries
                .iter()
                .rev()
                .find(|(name, _)| name == key)
                .map(|(_, value)| value),
            _ => None,
        }
    }

    pub fn pretty(&self) -> String {
        let mut out = String::new();
        self.write_pretty(&mut out, 0);
        out
    }

    pub fn compact(&self) -> String {
        let mut out = String::new();
        self.write_compact(&mut out);
        out
    }

    fn write_pretty(&self, out: &mut String, indent: usize) {
        match self {
            Json::Null => out.push_str("null"),
            Json::Bool(value) => out.push_str(if *value { "true" } else { "false" }),
            Json::Number(raw) => out.push_str(raw),
            Json::String(value) => {
                out.push('"');
                out.push_str(&escape(value));
                out.push('"');
            }
            Json::Array(items) => {
                if items.is_empty() {
                    out.push_str("[]");
                    return;
                }
                out.push_str("[\n");
                for (index, item) in items.iter().enumerate() {
                    out.push_str(&" ".repeat(indent + 2));
                    item.write_pretty(out, indent + 2);
                    if index + 1 < items.len() {
                        out.push(',');
                    }
                    out.push('\n');
                }
                out.push_str(&" ".repeat(indent));
                out.push(']');
            }
            Json::Object(entries) => {
                if entries.is_empty() {
                    out.push_str("{}");
                    return;
                }
                out.push_str("{\n");
                for (index, (key, value)) in entries.iter().enumerate() {
                    out.push_str(&" ".repeat(indent + 2));
                    out.push('"');
                    out.push_str(&escape(key));
                    out.push_str("\": ");
                    value.write_pretty(out, indent + 2);
                    if index + 1 < entries.len() {
                        out.push(',');
                    }
                    out.push('\n');
                }
                out.push_str(&" ".repeat(indent));
                out.push('}');
            }
        }
    }

    fn write_compact(&self, out: &mut String) {
        match self {
            Json::Null => out.push_str("null"),
            Json::Bool(value) => out.push_str(if *value { "true" } else { "false" }),
            Json::Number(raw) => out.push_str(raw),
            Json::String(value) => {
                out.push('"');
                out.push_str(&escape(value));
                out.push('"');
            }
            Json::Array(items) => {
                out.push('[');
                for (index, item) in items.iter().enumerate() {
                    if index > 0 {
                        out.push(',');
                    }
                    item.write_compact(out);
                }
                out.push(']');
            }
            Json::Object(entries) => {
                out.push('{');
                for (index, (key, value)) in entries.iter().enumerate() {
                    if index > 0 {
                        out.push(',');
                    }
                    out.push('"');
                    out.push_str(&escape(key));
                    out.push_str("\":");
                    value.write_compact(out);
                }
                out.push('}');
            }
        }
    }
}

/// 转义 JSON 字符串内容（不含首尾引号）。
pub fn escape(input: &str) -> String {
    let mut out = String::with_capacity(input.len() + 2);
    for ch in input.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out
}

/// 解析一段 JSON 文本。
pub fn parse(text: &str) -> Result<Json, String> {
    let mut parser = Parser {
        chars: text.chars().collect(),
        position: 0,
        depth: 0,
    };
    let value = parser.parse_value()?;
    parser.skip_whitespace();
    if parser.position != parser.chars.len() {
        return Err(parser.error("JSON 末尾还有多余内容"));
    }
    Ok(value)
}

const MAX_DEPTH: usize = 128;

struct Parser {
    chars: Vec<char>,
    position: usize,
    depth: usize,
}

impl Parser {
    fn error(&self, message: impl std::fmt::Display) -> String {
        format!("JSON 第 {} 个字符附近：{}", self.position + 1, message)
    }

    fn peek(&self) -> Option<char> {
        self.chars.get(self.position).copied()
    }

    fn next(&mut self) -> Option<char> {
        let ch = self.peek()?;
        self.position += 1;
        Some(ch)
    }

    fn skip_whitespace(&mut self) {
        while matches!(self.peek(), Some(' ' | '\t' | '\n' | '\r')) {
            self.position += 1;
        }
    }

    fn expect(&mut self, expected: char) -> Result<(), String> {
        self.skip_whitespace();
        match self.next() {
            Some(ch) if ch == expected => Ok(()),
            Some(ch) => Err(self.error(format!("期望「{expected}」，实际「{ch}」"))),
            None => Err(self.error(format!("期望「{expected}」，但输入已结束"))),
        }
    }

    fn parse_value(&mut self) -> Result<Json, String> {
        self.skip_whitespace();
        match self.peek() {
            Some('{') => self.parse_object(),
            Some('[') => self.parse_array(),
            Some('"') => Ok(Json::String(self.parse_string()?)),
            Some('t') => {
                self.expect_literal("true")?;
                Ok(Json::Bool(true))
            }
            Some('f') => {
                self.expect_literal("false")?;
                Ok(Json::Bool(false))
            }
            Some('n') => {
                self.expect_literal("null")?;
                Ok(Json::Null)
            }
            Some(ch) if ch == '-' || ch.is_ascii_digit() => self.parse_number(),
            Some(ch) => Err(self.error(format!("无法识别的字符「{ch}」"))),
            None => Err(self.error("输入意外结束")),
        }
    }

    fn expect_literal(&mut self, literal: &str) -> Result<(), String> {
        for expected in literal.chars() {
            match self.next() {
                Some(ch) if ch == expected => {}
                _ => return Err(self.error(format!("期望字面量「{literal}」"))),
            }
        }
        Ok(())
    }

    fn enter(&mut self) -> Result<(), String> {
        self.depth += 1;
        if self.depth > MAX_DEPTH {
            return Err(self.error(format!("JSON 嵌套超过 {MAX_DEPTH} 层")));
        }
        Ok(())
    }

    fn leave(&mut self) {
        self.depth = self.depth.saturating_sub(1);
    }

    fn parse_object(&mut self) -> Result<Json, String> {
        self.expect('{')?;
        self.enter()?;
        let mut entries = Vec::new();
        self.skip_whitespace();
        if self.peek() == Some('}') {
            self.next();
            self.leave();
            return Ok(Json::Object(entries));
        }
        loop {
            self.skip_whitespace();
            if self.peek() != Some('"') {
                return Err(self.error("对象的键必须是字符串"));
            }
            let key = self.parse_string()?;
            self.expect(':')?;
            let value = self.parse_value()?;
            entries.push((key, value));
            self.skip_whitespace();
            match self.next() {
                Some(',') => continue,
                Some('}') => break,
                Some(ch) => {
                    return Err(self.error(format!("对象成员之间应为「,」或「}}」，实际「{ch}」")))
                }
                None => return Err(self.error("对象未闭合")),
            }
        }
        self.leave();
        Ok(Json::Object(entries))
    }

    fn parse_array(&mut self) -> Result<Json, String> {
        self.expect('[')?;
        self.enter()?;
        let mut items = Vec::new();
        self.skip_whitespace();
        if self.peek() == Some(']') {
            self.next();
            self.leave();
            return Ok(Json::Array(items));
        }
        loop {
            let value = self.parse_value()?;
            items.push(value);
            self.skip_whitespace();
            match self.next() {
                Some(',') => continue,
                Some(']') => break,
                Some(ch) => {
                    return Err(self.error(format!("数组元素之间应为「,」或「]」，实际「{ch}」")))
                }
                None => return Err(self.error("数组未闭合")),
            }
        }
        self.leave();
        Ok(Json::Array(items))
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.expect('"')?;
        let mut out = String::new();
        loop {
            let ch = self.next().ok_or_else(|| self.error("字符串未闭合"))?;
            match ch {
                '"' => return Ok(out),
                '\\' => {
                    let escaped = self.next().ok_or_else(|| self.error("转义序列未完成"))?;
                    match escaped {
                        '"' => out.push('"'),
                        '\\' => out.push('\\'),
                        '/' => out.push('/'),
                        'b' => out.push('\u{08}'),
                        'f' => out.push('\u{0c}'),
                        'n' => out.push('\n'),
                        'r' => out.push('\r'),
                        't' => out.push('\t'),
                        'u' => self.parse_unicode_escape(&mut out)?,
                        other => {
                            return Err(self.error(format!("非法转义「\\{other}」")));
                        }
                    }
                }
                c if (c as u32) < 0x20 => {
                    return Err(self.error("字符串中含未转义的控制字符"));
                }
                c => out.push(c),
            }
        }
    }

    fn parse_hex4(&mut self) -> Result<u32, String> {
        let mut value = 0u32;
        for _ in 0..4 {
            let ch = self.next().ok_or_else(|| self.error("\\u 转义不足 4 位"))?;
            let digit = ch
                .to_digit(16)
                .ok_or_else(|| self.error(format!("\\u 转义含非法十六进制字符「{ch}」")))?;
            value = value * 16 + digit;
        }
        Ok(value)
    }

    fn parse_unicode_escape(&mut self, out: &mut String) -> Result<(), String> {
        let first = self.parse_hex4()?;
        if (0xD800..=0xDBFF).contains(&first) {
            // 高代理项必须跟一个低代理项，组成一个补充平面字符。
            if self.next() != Some('\\') || self.next() != Some('u') {
                return Err(self.error("高位代理项后缺少配对的 \\u 低位代理项"));
            }
            let second = self.parse_hex4()?;
            if !(0xDC00..=0xDFFF).contains(&second) {
                return Err(self.error("代理项配对非法"));
            }
            let code = 0x1_0000 + ((first - 0xD800) << 10) + (second - 0xDC00);
            let ch =
                char::from_u32(code).ok_or_else(|| self.error("代理项对应的 Unicode 标量无效"))?;
            out.push(ch);
        } else if (0xDC00..=0xDFFF).contains(&first) {
            return Err(self.error("出现了孤立的低代理项"));
        } else {
            let ch =
                char::from_u32(first).ok_or_else(|| self.error("\\u 转义不是合法 Unicode 标量"))?;
            out.push(ch);
        }
        Ok(())
    }

    fn parse_number(&mut self) -> Result<Json, String> {
        let start = self.position;
        while let Some(ch) = self.peek() {
            if ch.is_ascii_digit() || matches!(ch, '-' | '+' | '.' | 'e' | 'E') {
                self.position += 1;
            } else {
                break;
            }
        }
        let raw: String = self.chars[start..self.position].iter().collect();
        if raw.is_empty() {
            return Err(self.error("数字为空"));
        }
        if raw.parse::<f64>().is_err() {
            return Err(self.error(format!("数字格式非法「{raw}」")));
        }
        Ok(Json::Number(raw))
    }
}

/// 从 OpenAI 兼容响应中取出 `choices[0].message.content`。
pub fn extract_content(response: &Json) -> Result<&str, String> {
    let choices = response
        .get("choices")
        .and_then(Json::as_array)
        .ok_or_else(|| "响应 JSON 缺少 choices 数组。".to_string())?;
    let first = choices
        .first()
        .ok_or_else(|| "响应 JSON 的 choices 为空。".to_string())?;
    let message = first
        .get("message")
        .ok_or_else(|| "choices[0] 缺少 message 对象。".to_string())?;
    let content = message
        .get("content")
        .and_then(Json::as_str)
        .ok_or_else(|| "choices[0].message.content 不是字符串。".to_string())?;
    if content.trim().is_empty() {
        return Err("choices[0].message.content 为空。".to_string());
    }
    Ok(content)
}

/// 尽力从 API 错误响应中取出 `error.message`。
pub fn extract_api_error(body: &str) -> Option<String> {
    let value = parse(body).ok()?;
    value
        .get("error")
        .and_then(|error| error.get("message"))
        .and_then(Json::as_str)
        .map(|message| message.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn escapes_all_required_characters() {
        assert_eq!(escape("a\"b\\c\nd\te"), "a\\\"b\\\\c\\nd\\te");
        assert_eq!(escape("\u{08}\u{0c}"), "\\b\\f");
        assert_eq!(escape("\u{01}"), "\\u0001");
        assert_eq!(escape("中文"), "中文");
    }

    #[test]
    fn writer_round_trips_through_parser() {
        let value = Json::object(vec![
            ("model", Json::str("deepseek-chat")),
            (
                "messages",
                Json::Array(vec![
                    Json::object(vec![
                        ("role", Json::str("system")),
                        ("content", Json::str("引号\"与\n换行")),
                    ]),
                    Json::object(vec![
                        ("role", Json::str("user")),
                        ("content", Json::str("周易")),
                    ]),
                ]),
            ),
            ("stream", Json::Bool(false)),
            ("count", Json::num(6)),
            ("nothing", Json::Null),
        ]);
        let compact = value.compact();
        let parsed = parse(&compact).expect("应能解析自己写出的 JSON");
        assert_eq!(
            parsed.get("model").and_then(Json::as_str),
            Some("deepseek-chat")
        );
        assert_eq!(parsed.get("count").and_then(Json::as_str), None);
        assert_eq!(parsed.get("stream"), Some(&Json::Bool(false)));
        assert_eq!(parsed, value);
        let pretty = value.pretty();
        assert_eq!(parse(&pretty).unwrap(), value);
    }

    #[test]
    fn parses_string_escapes_and_surrogate_pairs() {
        let parsed = parse(r#"{"content":"a\"b\\c\n\u4f60\u597d\ud83d\ude00"}"#).unwrap();
        assert_eq!(
            parsed.get("content").and_then(Json::as_str),
            Some("a\"b\\c\n你好😀")
        );
    }

    #[test]
    fn extracts_content_from_response() {
        let response = parse(
            r#"{"id":"x","choices":[{"index":0,"message":{"role":"assistant","content":"乾卦讲的是自强不息。"},"finish_reason":"stop"}],"usage":{"total_tokens":10}}"#,
        )
        .unwrap();
        assert_eq!(extract_content(&response).unwrap(), "乾卦讲的是自强不息。");
    }

    #[test]
    fn rejects_bad_responses() {
        assert!(parse("not json").is_err());
        assert!(parse("").is_err());
        let empty = parse(r#"{"choices":[]}"#).unwrap();
        assert!(extract_content(&empty).is_err());
        let missing = parse(r#"{"choices":[{"message":{}}]}"#).unwrap();
        assert!(extract_content(&missing).is_err());
        let blank = parse(r#"{"choices":[{"message":{"content":"  "}}]}"#).unwrap();
        assert!(extract_content(&blank).is_err());
        assert!(parse(r#"{"a":1} trailing"#).is_err());
        assert!(parse(r#"{"a":1,"#).is_err());
    }

    #[test]
    fn extracts_api_error_message() {
        let body =
            r#"{"error":{"message":"Incorrect API key provided","type":"invalid_request_error"}}"#;
        assert_eq!(
            extract_api_error(body).as_deref(),
            Some("Incorrect API key provided")
        );
        assert_eq!(extract_api_error("oops"), None);
    }
}
