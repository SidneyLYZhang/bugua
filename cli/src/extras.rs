//! 扩展数据（`data/extras.txt`）的结构定义与解析，仅在 `full` feature 下编译。
//!
//! 文件格式：
//!
//! ```text
//! N  hexIndex  id  section  quote  source  sourceRef  sourceUrl  note  noteTranslation  quoteTranslation
//! W  char  traditional  level  types  readings  modern  shuowen  kangxi  note  sourceUrl
//! ```
//!
//! 字段内的转义规则与核心数据相同（`\\`、`\n`、`\t`、`\r`）。

use std::sync::OnceLock;

use crate::data::unescape;

/// 编译期嵌入的扩展数据。仅在 `full` feature 下进入二进制。
pub const EXTRAS_TEXT: &str = include_str!("../data/extras.txt");

/// 一条注疏。
#[derive(Debug, Clone)]
pub struct Note {
    pub hex_index: u8,
    pub id: String,
    pub section: String,
    pub quote: String,
    pub source: String,
    pub source_ref: String,
    pub source_url: String,
    pub note: String,
    pub note_translation: String,
    pub quote_translation: String,
}

/// 一个语境读音。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct WordReading {
    pub pinyin: String,
    /// 释义与书证，原文中的 `~` 保留为分隔符。
    pub gloss: String,
}

impl WordReading {
    pub fn display_gloss(&self) -> String {
        let mut out = String::new();
        for (index, part) in self.gloss.split('~').enumerate() {
            if index > 0 {
                if out.ends_with('。') {
                    out.push_str("例：");
                } else {
                    out.push_str("；例：");
                }
            }
            out.push_str(part);
        }
        out
    }
}

/// 一个易读错字条目。
#[derive(Debug, Clone)]
pub struct Word {
    pub character: String,
    pub traditional: String,
    pub level: String,
    pub types: String,
    pub readings: Vec<WordReading>,
    pub readings_raw: String,
    pub modern: String,
    pub shuowen: String,
    pub kangxi: String,
    pub note: String,
    pub source_url: String,
}

/// 解析后的扩展数据。
#[derive(Debug)]
pub struct ExtrasData {
    pub notes: Vec<Note>,
    pub words: Vec<Word>,
}

impl ExtrasData {
    pub fn load() -> Result<Self, String> {
        parse_extras(EXTRAS_TEXT)
    }

    /// 某卦的注疏，按文件顺序。
    pub fn notes_for(&self, hex_index: u8) -> impl Iterator<Item = &Note> {
        self.notes.iter().filter(move |n| n.hex_index == hex_index)
    }

    /// 与卦名用字相关的字词条目：字出现在卦名中即算相关。
    /// 例如「乾」卦取「乾」，「小畜」卦取「畜」。
    pub fn words_for_name(&self, name: &str) -> Vec<&Word> {
        let mut out: Vec<&Word> = Vec::new();
        for ch in name.chars() {
            for word in &self.words {
                if word.character.starts_with(ch)
                    && !out
                        .iter()
                        .any(|existing| existing.character == word.character)
                {
                    out.push(word);
                }
            }
        }
        out
    }
}

/// 进程内共享的扩展数据；首次访问时解析。
pub fn extras() -> &'static ExtrasData {
    static EXTRAS: OnceLock<Result<ExtrasData, String>> = OnceLock::new();
    match EXTRAS.get_or_init(ExtrasData::load) {
        Ok(data) => data,
        Err(err) => panic!("内嵌扩展数据损坏：{err}"),
    }
}

fn parse_error(line_no: usize, message: impl std::fmt::Display) -> String {
    format!("extras.txt 第 {line_no} 行解析失败：{message}")
}

fn field<'a>(
    fields: &'a [String],
    index: usize,
    line_no: usize,
    name: &str,
) -> Result<&'a str, String> {
    fields
        .get(index)
        .map(|s| s.as_str())
        .ok_or_else(|| parse_error(line_no, format!("缺少字段「{name}」")))
}

/// 解析 `qián~释义~书证|gān~释义` 形式的读音串。
pub fn parse_readings(raw: &str) -> Vec<WordReading> {
    raw.split('|')
        .filter(|entry| !entry.trim().is_empty())
        .map(|entry| {
            let mut parts = entry.splitn(2, '~');
            let pinyin = parts.next().unwrap_or("").trim().to_string();
            let gloss = parts.next().unwrap_or("").trim().to_string();
            WordReading { pinyin, gloss }
        })
        .collect()
}

/// 解析扩展数据。
pub fn parse_extras(text: &str) -> Result<ExtrasData, String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let mut notes = Vec::new();
    let mut words = Vec::new();

    for (offset, raw) in text.split('\n').enumerate() {
        let line_no = offset + 1;
        let raw = raw.strip_suffix('\r').unwrap_or(raw);
        if raw.is_empty() || raw.starts_with('#') {
            continue;
        }
        let fields: Vec<String> = raw.split('\t').map(unescape).collect();
        match fields[0].as_str() {
            "N" => {
                if fields.len() != 11 {
                    return Err(parse_error(
                        line_no,
                        format!("N 记录应有 11 列，实际 {} 列", fields.len()),
                    ));
                }
                let hex_index = field(&fields, 1, line_no, "hexIndex")?
                    .parse::<u8>()
                    .map_err(|_| parse_error(line_no, "hexIndex 不是合法整数"))?;
                // 0 表示该注疏属于系辞/说卦等总论，不属于某一卦。
                if hex_index > 64 {
                    return Err(parse_error(line_no, format!("hexIndex 越界：{hex_index}")));
                }
                notes.push(Note {
                    hex_index,
                    id: field(&fields, 2, line_no, "id")?.to_string(),
                    section: field(&fields, 3, line_no, "section")?.to_string(),
                    quote: field(&fields, 4, line_no, "quote")?.to_string(),
                    source: field(&fields, 5, line_no, "source")?.to_string(),
                    source_ref: field(&fields, 6, line_no, "sourceRef")?.to_string(),
                    source_url: field(&fields, 7, line_no, "sourceUrl")?.to_string(),
                    note: field(&fields, 8, line_no, "note")?.to_string(),
                    note_translation: field(&fields, 9, line_no, "noteTranslation")?.to_string(),
                    quote_translation: field(&fields, 10, line_no, "quoteTranslation")?.to_string(),
                });
            }
            "W" => {
                if fields.len() != 11 {
                    return Err(parse_error(
                        line_no,
                        format!("W 记录应有 11 列，实际 {} 列", fields.len()),
                    ));
                }
                let character = field(&fields, 1, line_no, "char")?.to_string();
                if character.is_empty() {
                    return Err(parse_error(line_no, "char 不能为空"));
                }
                let readings_raw = field(&fields, 5, line_no, "readings")?.to_string();
                words.push(Word {
                    character,
                    traditional: field(&fields, 2, line_no, "traditional")?.to_string(),
                    level: field(&fields, 3, line_no, "level")?.to_string(),
                    types: field(&fields, 4, line_no, "types")?.to_string(),
                    readings: parse_readings(&readings_raw),
                    readings_raw,
                    modern: field(&fields, 6, line_no, "modern")?.to_string(),
                    shuowen: field(&fields, 7, line_no, "shuowen")?.to_string(),
                    kangxi: field(&fields, 8, line_no, "kangxi")?.to_string(),
                    note: field(&fields, 9, line_no, "note")?.to_string(),
                    source_url: field(&fields, 10, line_no, "sourceUrl")?.to_string(),
                });
            }
            other => {
                return Err(parse_error(line_no, format!("未知记录类型「{other}」")));
            }
        }
    }

    if notes.is_empty() {
        return Err("extras.txt 缺少 N（注疏）记录".to_string());
    }
    if words.is_empty() {
        return Err("extras.txt 缺少 W（字词）记录".to_string());
    }

    Ok(ExtrasData { notes, words })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extras_data_parses() {
        let data = extras();
        assert!(!data.notes.is_empty());
        assert!(!data.words.is_empty());
        for note in &data.notes {
            assert!(note.hex_index <= 64);
            assert!(!note.note.is_empty());
        }
        for word in &data.words {
            assert!(!word.character.is_empty());
            assert!(
                !word.readings.is_empty(),
                "字「{}」缺少读音",
                word.character
            );
        }
    }

    #[test]
    fn readings_split_on_pipe_and_tilde() {
        let readings = parse_readings("qián~健。~乾：元亨|gān~干燥。");
        assert_eq!(readings.len(), 2);
        assert_eq!(readings[0].pinyin, "qián");
        assert_eq!(readings[0].gloss, "健。~乾：元亨");
        assert_eq!(readings[0].display_gloss(), "健。例：乾：元亨");
        assert_eq!(readings[1].pinyin, "gān");
    }

    #[test]
    fn words_match_hexagram_name() {
        let data = extras();
        let qian = data.words_for_name("乾");
        assert!(qian.iter().any(|w| w.character == "乾"));
        // 组合卦名按单字匹配。
        let xiaoxu = data.words_for_name("小畜");
        assert!(xiaoxu.iter().any(|w| w.character == "畜"));
        assert!(data.words_for_name("不存在的卦名").is_empty());
    }

    #[test]
    fn notes_are_grouped_by_hexagram() {
        let data = extras();
        let notes: Vec<_> = data.notes_for(1).collect();
        assert!(!notes.is_empty());
        assert!(notes.iter().all(|n| n.hex_index == 1));
    }
}
