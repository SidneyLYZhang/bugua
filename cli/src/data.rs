//! 核心数据（`data/core.txt`）的结构定义与解析。
//!
//! 文件格式（UTF-8，`\n` 分行，行内 `\t` 分列，`#` 开头为注释）：
//!
//! ```text
//! H  index  name  fullName  symbol  lines  judgment  tuan  xiang  wenyan
//! Y  hexIndex  yaoName  yaoText  xiaoXiang
//! T  id  title  paragraphs
//! ```
//!
//! 字段内的转义只有 `\\`、`\n`、`\t`、`\r` 四种，且必须单趟扫描解码，
//! 不能先替换 `\n` 再替换 `\\`，否则 `\\n` 会被误解成换行。

use std::collections::HashMap;
use std::sync::OnceLock;

/// 编译期嵌入的核心数据（六十四卦、爻辞、四篇传）。
pub const CORE_TEXT: &str = include_str!("../data/core.txt");

/// 一卦的完整记录。`lines` 自下而上，`lines[0]` 是初爻。
#[derive(Debug, Clone)]
pub struct Hexagram {
    pub index: u8,
    pub name: String,
    pub full_name: String,
    pub symbol: String,
    pub lines: [u8; 6],
    pub judgment: String,
    pub tuan: String,
    pub xiang: String,
    pub wenyan: String,
}

/// 一条爻辞（含用九、用六）。
#[derive(Debug, Clone)]
pub struct Yao {
    pub hex_index: u8,
    pub name: String,
    pub text: String,
    pub xiao_xiang: String,
}

/// 一篇传（系辞、说卦、序卦、杂卦）。
#[derive(Debug, Clone)]
pub struct Treatise {
    pub id: String,
    pub title: String,
    pub paragraphs: String,
}

/// 解析后的核心数据。卦按 `index` 升序存放，下标 `i` 对应 `index == i + 1`。
#[derive(Debug)]
pub struct CoreData {
    pub hexagrams: Vec<Hexagram>,
    pub yaos: Vec<Yao>,
    pub treatises: Vec<Treatise>,
    by_key: HashMap<String, u8>,
}

impl CoreData {
    pub fn load() -> Result<Self, String> {
        parse_core(CORE_TEXT)
    }

    /// 按卦序（1..=64）取卦。
    pub fn hexagram(&self, index: u8) -> Option<&Hexagram> {
        self.hexagrams.get((index as usize).checked_sub(1)?)
    }

    /// 按卦名、通称、卦符、序号查找。允许在卦名后多加一个「卦」字。
    pub fn find(&self, needle: &str) -> Option<&Hexagram> {
        let key = needle.trim();
        if key.is_empty() {
            return None;
        }
        if let Some(&index) = self.by_key.get(key) {
            return self.hexagram(index);
        }
        if let Some(stripped) = key.strip_suffix('卦') {
            if !stripped.is_empty() {
                if let Some(&index) = self.by_key.get(stripped) {
                    return self.hexagram(index);
                }
            }
        }
        // 容忍 "01" 这类带前导零的序号。
        if key.chars().all(|c| c.is_ascii_digit()) {
            if let Ok(n) = key.parse::<u8>() {
                return self.hexagram(n);
            }
        }
        None
    }

    /// 按六爻阴阳（自下而上）精确匹配。
    pub fn by_lines(&self, lines: &[u8; 6]) -> Option<&Hexagram> {
        self.hexagrams.iter().find(|h| &h.lines == lines)
    }

    /// 某卦的全部爻记录（按数据顺序；乾、坤末尾多一条用九/用六）。
    pub fn yaos_of(&self, hex_index: u8) -> impl Iterator<Item = &Yao> {
        self.yaos.iter().filter(move |y| y.hex_index == hex_index)
    }

    /// 某卦第 `position` 爻（0 = 初爻）。数据里的爻题优先。
    pub fn yao(&self, hex_index: u8, position: usize) -> Option<&Yao> {
        self.yaos_of(hex_index).nth(position)
    }

    /// 取某卦的用九/用六。
    pub fn special_yao(&self, hex_index: u8, name: &str) -> Option<&Yao> {
        self.yaos_of(hex_index).find(|y| y.name == name)
    }

    /// 某卦第 `position` 爻的爻题；数据缺失时按规则生成。
    pub fn yao_title(&self, hex_index: u8, position: usize) -> String {
        if let Some(yao) = self.yao(hex_index, position) {
            return yao.name.clone();
        }
        let yang = self
            .hexagram(hex_index)
            .map(|h| h.lines.get(position).copied() == Some(1))
            .unwrap_or(false);
        yao_title(position, yang)
    }

    pub fn treatise(&self, id: &str) -> Option<&Treatise> {
        self.treatises.iter().find(|t| t.id == id)
    }
}

/// 进程内共享的核心数据；首次访问时解析。
///
/// 数据在编译期嵌入且由生成器保证合法，解析失败意味着构建产物损坏，
/// 此时直接带明确信息终止比带着空数据继续运行更安全。
pub fn core() -> &'static CoreData {
    static CORE: OnceLock<Result<CoreData, String>> = OnceLock::new();
    match CORE.get_or_init(CoreData::load) {
        Ok(data) => data,
        Err(err) => panic!("内嵌核心数据损坏：{err}"),
    }
}

/// 单趟反转义。遇到未知转义（如 `\q`）时原样保留反斜杠与字符。
pub fn unescape(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut chars = input.chars();
    while let Some(ch) = chars.next() {
        if ch != '\\' {
            out.push(ch);
            continue;
        }
        match chars.next() {
            Some('n') => out.push('\n'),
            Some('t') => out.push('\t'),
            Some('r') => out.push('\r'),
            Some('\\') => out.push('\\'),
            Some(other) => {
                out.push('\\');
                out.push(other);
            }
            None => out.push('\\'),
        }
    }
    out
}

/// 第 `position` 爻（0 = 初爻）的爻题，如 `初九`、`六二`、`上六`。
pub fn yao_title(position: usize, yang: bool) -> String {
    let number = if yang { "九" } else { "六" };
    match position {
        0 => format!("初{number}"),
        5 => format!("上{number}"),
        1 => format!("{number}二"),
        2 => format!("{number}三"),
        3 => format!("{number}四"),
        4 => format!("{number}五"),
        _ => format!("{number}{}", position + 1),
    }
}

/// 三条阴阳线（自下而上）对应的八卦名与卦符。
pub fn trigram(lines: &[u8]) -> (&'static str, char) {
    match lines {
        [1, 1, 1] => ("乾", '☰'),
        [1, 1, 0] => ("兑", '☱'),
        [1, 0, 1] => ("离", '☲'),
        [1, 0, 0] => ("震", '☳'),
        [0, 1, 1] => ("巽", '☴'),
        [0, 1, 0] => ("坎", '☵'),
        [0, 0, 1] => ("艮", '☶'),
        [0, 0, 0] => ("坤", '☷'),
        _ => ("？", '？'),
    }
}

/// 返回 `(上卦名, 下卦名)`。
pub fn upper_lower(hex: &Hexagram) -> (&'static str, &'static str) {
    let (lower, _) = trigram(&hex.lines[0..3]);
    let (upper, _) = trigram(&hex.lines[3..6]);
    (upper, lower)
}

/// 形如 `上乾下坤` 的上下卦描述。
pub fn trigram_text(hex: &Hexagram) -> String {
    let (upper, lower) = upper_lower(hex);
    format!("上{upper}下{lower}")
}

/// 把六爻阴阳写成 `111000` 这样的字符串。
pub fn lines_text(lines: &[u8; 6]) -> String {
    lines
        .iter()
        .map(|&b| if b == 1 { '1' } else { '0' })
        .collect()
}

fn parse_error(line_no: usize, message: impl std::fmt::Display) -> String {
    format!("core.txt 第 {line_no} 行解析失败：{message}")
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

fn parse_u8(value: &str, line_no: usize, name: &str) -> Result<u8, String> {
    value
        .parse::<u8>()
        .map_err(|_| parse_error(line_no, format!("{name} 不是合法整数：{value}")))
}

/// 解析核心数据。
pub fn parse_core(text: &str) -> Result<CoreData, String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let mut hexagrams = Vec::new();
    let mut yaos = Vec::new();
    let mut treatises = Vec::new();

    for (offset, raw) in text.split('\n').enumerate() {
        let line_no = offset + 1;
        let raw = raw.strip_suffix('\r').unwrap_or(raw);
        if raw.is_empty() || raw.starts_with('#') {
            continue;
        }
        let fields: Vec<String> = raw.split('\t').map(unescape).collect();
        match fields[0].as_str() {
            "H" => {
                if fields.len() != 10 {
                    return Err(parse_error(
                        line_no,
                        format!("H 记录应有 10 列，实际 {} 列", fields.len()),
                    ));
                }
                let index = parse_u8(field(&fields, 1, line_no, "index")?, line_no, "index")?;
                let line_text = field(&fields, 5, line_no, "lines")?;
                let chars: Vec<char> = line_text.chars().collect();
                if chars.len() != 6 {
                    return Err(parse_error(
                        line_no,
                        format!("lines 必须是 6 个 0/1 字符，实际「{line_text}」"),
                    ));
                }
                let mut lines = [0u8; 6];
                for (i, ch) in chars.iter().enumerate() {
                    lines[i] = match ch {
                        '0' => 0,
                        '1' => 1,
                        _ => {
                            return Err(parse_error(
                                line_no,
                                format!("lines 含非法字符「{ch}」（只允许 0/1）"),
                            ))
                        }
                    };
                }
                hexagrams.push(Hexagram {
                    index,
                    name: field(&fields, 2, line_no, "name")?.to_string(),
                    full_name: field(&fields, 3, line_no, "fullName")?.to_string(),
                    symbol: field(&fields, 4, line_no, "symbol")?.to_string(),
                    lines,
                    judgment: field(&fields, 6, line_no, "judgment")?.to_string(),
                    tuan: field(&fields, 7, line_no, "tuan")?.to_string(),
                    xiang: field(&fields, 8, line_no, "xiang")?.to_string(),
                    wenyan: field(&fields, 9, line_no, "wenyan")?.to_string(),
                });
            }
            "Y" => {
                if fields.len() != 5 {
                    return Err(parse_error(
                        line_no,
                        format!("Y 记录应有 5 列，实际 {} 列", fields.len()),
                    ));
                }
                let hex_index =
                    parse_u8(field(&fields, 1, line_no, "hexIndex")?, line_no, "hexIndex")?;
                yaos.push(Yao {
                    hex_index,
                    name: field(&fields, 2, line_no, "yaoName")?.to_string(),
                    text: field(&fields, 3, line_no, "yaoText")?.to_string(),
                    xiao_xiang: field(&fields, 4, line_no, "xiaoXiang")?.to_string(),
                });
            }
            "T" => {
                if fields.len() != 4 {
                    return Err(parse_error(
                        line_no,
                        format!("T 记录应有 4 列，实际 {} 列", fields.len()),
                    ));
                }
                treatises.push(Treatise {
                    id: field(&fields, 1, line_no, "id")?.to_string(),
                    title: field(&fields, 2, line_no, "title")?.to_string(),
                    paragraphs: field(&fields, 3, line_no, "paragraphs")?.to_string(),
                });
            }
            other => {
                return Err(parse_error(line_no, format!("未知记录类型「{other}」")));
            }
        }
    }

    if hexagrams.len() != 64 {
        return Err(format!("core.txt 应有 64 卦，实际 {} 卦", hexagrams.len()));
    }
    hexagrams.sort_by_key(|h| h.index);
    for (position, hex) in hexagrams.iter().enumerate() {
        let expected = (position + 1) as u8;
        if hex.index != expected {
            return Err(format!(
                "卦序不连续：第 {} 条应为第 {} 卦，实际为第 {} 卦",
                position + 1,
                expected,
                hex.index
            ));
        }
    }

    // 六十四卦两两不同，避免按阴阳匹配时出现歧义。
    for i in 0..hexagrams.len() {
        for j in (i + 1)..hexagrams.len() {
            if hexagrams[i].lines == hexagrams[j].lines {
                return Err(format!(
                    "第 {} 卦与第 {} 卦的六爻阴阳完全相同",
                    hexagrams[i].index, hexagrams[j].index
                ));
            }
        }
    }
    if treatises.is_empty() {
        return Err("core.txt 缺少 T（传）记录".to_string());
    }

    // 每卦六爻必须齐全，且数据中的爻题与规则一致。
    for hex in &hexagrams {
        for position in 0..6 {
            let expected = yao_title(position, hex.lines[position] == 1);
            if !yaos
                .iter()
                .any(|y| y.hex_index == hex.index && y.name == expected)
            {
                return Err(format!(
                    "第 {} 卦（{}）缺少爻题「{}」的记录",
                    hex.index, hex.name, expected
                ));
            }
        }
    }

    let mut by_key: HashMap<String, u8> = HashMap::new();
    for hex in &hexagrams {
        for key in [
            hex.index.to_string(),
            hex.name.clone(),
            hex.full_name.clone(),
            hex.symbol.clone(),
        ] {
            if let Some(previous) = by_key.insert(key.clone(), hex.index) {
                if previous != hex.index {
                    return Err(format!(
                        "索引键「{key}」同时指向第 {previous} 卦与第 {} 卦",
                        hex.index
                    ));
                }
            }
        }
    }

    Ok(CoreData {
        hexagrams,
        yaos,
        treatises,
        by_key,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unescape_handles_two_char_sequences_in_one_pass() {
        assert_eq!(unescape(r"a\nb"), "a\nb");
        assert_eq!(unescape(r"a\tb"), "a\tb");
        assert_eq!(unescape(r"a\rb"), "a\rb");
        // 关键陷阱：\\n 是「反斜杠 + n」，不是换行。
        assert_eq!(unescape(r"a\\nb"), "a\\nb");
        // 更长的反斜杠串也不能被二次解码。
        assert_eq!(unescape(r"\\n"), "\\n");
        assert_eq!(unescape(r"C:\\tmp\\x"), "C:\\tmp\\x");
        assert_eq!(unescape(r"尾部\\"), "尾部\\");
        // 未知转义原样保留。
        assert_eq!(unescape(r"\q"), "\\q");
        assert_eq!(unescape("普通文本"), "普通文本");
    }

    #[test]
    fn core_data_has_64_consecutive_hexagrams() {
        let data = core();
        assert_eq!(data.hexagrams.len(), 64);
        for (i, hex) in data.hexagrams.iter().enumerate() {
            assert_eq!(hex.index as usize, i + 1, "卦序必须从 1 连到 64");
            assert_eq!(hex.lines.len(), 6);
            assert!(!hex.name.is_empty());
            assert!(!hex.full_name.is_empty());
            assert_eq!(hex.symbol.chars().count(), 1);
            // 每卦六条爻辞都要能按位置取到。
            for position in 0..6 {
                let yao = data.yao(hex.index, position).expect("缺少爻记录");
                assert_eq!(yao.name, yao_title(position, hex.lines[position] == 1));
                assert!(!yao.text.is_empty());
            }
        }
        assert!(data.treatises.len() >= 4);
    }

    #[test]
    fn lookup_by_every_identifier() {
        let data = core();
        for hex in &data.hexagrams {
            assert_eq!(data.find(&hex.name).map(|h| h.index), Some(hex.index));
            assert_eq!(data.find(&hex.full_name).map(|h| h.index), Some(hex.index));
            assert_eq!(data.find(&hex.symbol).map(|h| h.index), Some(hex.index));
            assert_eq!(
                data.find(&hex.index.to_string()).map(|h| h.index),
                Some(hex.index)
            );
            assert_eq!(
                data.find(&format!("{}卦", hex.name)).map(|h| h.index),
                Some(hex.index)
            );
            assert_eq!(data.by_lines(&hex.lines).map(|h| h.index), Some(hex.index));
            let (upper, lower) = upper_lower(hex);
            assert_ne!(upper, "？");
            assert_ne!(lower, "？");
        }
        assert!(data.find("不存在的卦").is_none());
        assert!(data.find("").is_none());
    }

    #[test]
    fn hexagram_lines_are_unique() {
        let data = core();
        let mut seen = std::collections::HashSet::new();
        for hex in &data.hexagrams {
            assert!(seen.insert(hex.lines), "第 {} 卦阴阳重复", hex.index);
        }
    }

    #[test]
    fn yao_titles_follow_rule() {
        assert_eq!(yao_title(0, true), "初九");
        assert_eq!(yao_title(0, false), "初六");
        assert_eq!(yao_title(1, true), "九二");
        assert_eq!(yao_title(2, false), "六三");
        assert_eq!(yao_title(3, true), "九四");
        assert_eq!(yao_title(4, false), "六五");
        assert_eq!(yao_title(5, true), "上九");
        assert_eq!(yao_title(5, false), "上六");
    }

    #[test]
    fn known_data_spot_checks() {
        let data = core();
        let qian = data.find("乾").unwrap();
        assert_eq!(qian.index, 1);
        assert_eq!(lines_text(&qian.lines), "111111");
        assert_eq!(qian.symbol, "䷀");
        assert_eq!(trigram_text(qian), "上乾下乾");
        let kun = data.find("坤").unwrap();
        assert_eq!(lines_text(&kun.lines), "000000");
        assert_eq!(trigram_text(kun), "上坤下坤");
        let zhun = data.find("水雷屯").unwrap();
        assert_eq!(zhun.index, 3);
        assert_eq!(lines_text(&zhun.lines), "100010");
        assert_eq!(trigram_text(zhun), "上坎下震");
        assert!(data.special_yao(1, "用九").is_some());
        assert!(data.special_yao(2, "用六").is_some());
        assert!(data.special_yao(3, "用九").is_none());
    }
}
