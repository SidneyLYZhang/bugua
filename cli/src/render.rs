//! 终端排版：CJK 宽度、卦象绘制、列表/卦/解卦文本。

use std::fmt::Write as _;

use crate::data::{self, CoreData, Hexagram};
use crate::extras::{self, Note, Word};
use crate::reading::{Rank, ReadItem, Reading};

/// 单个字符的终端显示宽度：ASCII/半角 1，CJK/全角 2，组合符与控制符 0。
pub fn char_width(ch: char) -> usize {
    let code = ch as u32;
    if code == 0 {
        return 0;
    }
    if code < 0x20 || (0x7F..0xA0).contains(&code) {
        return 0;
    }
    // 组合附加符号、变体选择符不占列。
    if matches!(code,
        0x0300..=0x036F | 0x1AB0..=0x1AFF | 0x1DC0..=0x1DFF |
        0x20D0..=0x20FF | 0xFE00..=0xFE0F | 0xFE20..=0xFE2F)
    {
        return 0;
    }
    if matches!(code,
        0x1100..=0x115F | 0x2329..=0x232A | 0x2E80..=0xA4CF |
        0xAC00..=0xD7A3 | 0xF900..=0xFAFF | 0xFE10..=0xFE19 |
        0xFE30..=0xFE6F | 0xFF00..=0xFF60 | 0xFFE0..=0xFFE6 |
        0x1F300..=0x1FAFF | 0x20000..=0x3FFFD)
    {
        return 2;
    }
    1
}

/// 字符串显示宽度。会跳过 ANSI CSI 转义序列，便于给带颜色的文本补空格。
pub fn display_width(text: &str) -> usize {
    let mut width = 0;
    let mut chars = text.chars().peekable();
    while let Some(ch) = chars.next() {
        if ch == '\x1b' {
            if chars.peek() == Some(&'[') {
                chars.next();
                for next in chars.by_ref() {
                    if matches!(next, '@'..='~') {
                        break;
                    }
                }
            }
            continue;
        }
        width += char_width(ch);
    }
    width
}

/// 右侧补空格到指定显示宽度；已超宽时原样返回。
pub fn pad_right(text: &str, width: usize) -> String {
    let current = display_width(text);
    if current >= width {
        text.to_string()
    } else {
        format!("{text}{}", " ".repeat(width - current))
    }
}

/// 左侧补空格到指定显示宽度。
pub fn pad_left(text: &str, width: usize) -> String {
    let current = display_width(text);
    if current >= width {
        text.to_string()
    } else {
        format!("{}{text}", " ".repeat(width - current))
    }
}

/// 按显示宽度截断，超出时以「……」结尾。
pub fn clip(text: &str, max_width: usize) -> String {
    if display_width(text) <= max_width {
        return text.to_string();
    }
    // 结尾「……」占 4 列。
    let budget = max_width.saturating_sub(4);
    let mut out = String::new();
    let mut width = 0;
    for ch in text.chars() {
        let w = char_width(ch);
        if width + w > budget {
            break;
        }
        out.push(ch);
        width += w;
    }
    out.push_str("……");
    out
}

#[derive(Debug, Clone, Copy)]
pub struct Style {
    enabled: bool,
}

impl Style {
    pub fn new(enabled: bool) -> Self {
        Style { enabled }
    }

    pub fn enabled(self) -> bool {
        self.enabled
    }

    pub fn paint(self, text: &str, code: &str) -> String {
        if self.enabled {
            format!("\x1b[{code}m{text}\x1b[0m")
        } else {
            text.to_string()
        }
    }

    pub fn bold(self, text: &str) -> String {
        self.paint(text, "1")
    }

    pub fn dim(self, text: &str) -> String {
        self.paint(text, "2")
    }

    pub fn cyan(self, text: &str) -> String {
        self.paint(text, "36")
    }

    pub fn yellow(self, text: &str) -> String {
        self.paint(text, "33")
    }

    pub fn magenta(self, text: &str) -> String {
        self.paint(text, "35")
    }

    pub fn red(self, text: &str) -> String {
        self.paint(text, "31")
    }

    pub fn green(self, text: &str) -> String {
        self.paint(text, "32")
    }
}

fn hex_title(hex: &Hexagram) -> String {
    format!("{} {}（{}）", hex.symbol, hex.name, hex.full_name)
}

/// 64 卦表。
pub fn render_list(data: &CoreData, style: Style) -> String {
    let headers = ["序号", "卦符", "卦名", "通称", "上下卦"];
    let mut widths = headers.map(display_width);
    for hex in &data.hexagrams {
        widths[0] = widths[0].max(hex.index.to_string().len());
        widths[1] = widths[1].max(display_width(&hex.symbol));
        widths[2] = widths[2].max(display_width(&hex.name));
        widths[3] = widths[3].max(display_width(&hex.full_name));
        widths[4] = widths[4].max(display_width(&data::trigram_text(hex)));
    }
    let mut out = String::new();
    let header_cells: Vec<String> = headers
        .iter()
        .zip(widths.iter())
        .map(|(text, &width)| pad_right(&style.bold(text), width))
        .collect();
    writeln!(out, "{}", header_cells.join("  ").trim_end()).ok();
    for hex in &data.hexagrams {
        let index = pad_left(&style.dim(&hex.index.to_string()), widths[0]);
        let symbol = pad_right(&style.cyan(&hex.symbol), widths[1]);
        let name = pad_right(&style.bold(&hex.name), widths[2]);
        let full_name = pad_right(&hex.full_name, widths[3]);
        let trigrams = data::trigram_text(hex);
        writeln!(out, "{index}  {symbol}  {name}  {full_name}  {trigrams}").ok();
    }
    out
}

/// 单个卦象，不含变卦。`values` 为 None 时不显示爻值。
pub fn draw_hexagram(
    data: &CoreData,
    hex: &Hexagram,
    values: Option<&[u8; 6]>,
    show_markers: bool,
    ascii: bool,
    style: Style,
) -> Vec<String> {
    let mut rows = Vec::with_capacity(6);
    for position in (0..6).rev() {
        let yang = hex.lines[position] == 1;
        let glyph = if ascii {
            if yang {
                "======="
            } else {
                "=== ==="
            }
        } else if yang {
            "━━━━━"
        } else {
            "━━ ━━"
        };
        let title = data.yao_title(hex.index, position);
        let title = pad_right(&style.cyan(&title), 4);
        match values {
            Some(values) => {
                let value = values[position];
                let moving = value == 6 || value == 9;
                let drawing = if moving {
                    style.yellow(glyph)
                } else {
                    glyph.to_string()
                };
                let marker = if show_markers && moving {
                    let mark = if ascii {
                        if value == 9 {
                            "o"
                        } else {
                            "x"
                        }
                    } else if value == 9 {
                        "○"
                    } else {
                        "✕"
                    };
                    format!(" {}", style.yellow(mark))
                } else {
                    "  ".to_string()
                };
                rows.push(format!("{title}  {value}  {drawing}{marker}"));
            }
            None => rows.push(format!("{title}  {glyph}")),
        }
    }
    rows
}

/// 变卦各爻按静爻记 7（阳）/8（阴），仅用于展示。
fn static_values(hex: &Hexagram) -> [u8; 6] {
    let mut values = [0u8; 6];
    for (i, &line) in hex.lines.iter().enumerate() {
        values[i] = if line == 1 { 7 } else { 8 };
    }
    values
}

/// 本卦与变卦并排，逐行对齐。
pub fn render_hexagram_pair(
    data: &CoreData,
    reading: &Reading<'_>,
    ascii: bool,
    style: Style,
) -> String {
    let left_header = format!("本卦：{}", hex_title(reading.ben));
    let left_rows = draw_hexagram(data, reading.ben, Some(&reading.values), true, ascii, style);

    let separator = if ascii { "  |  " } else { "  │  " };
    let mut out = String::new();

    match reading.bian {
        Some(bian) => {
            let right_header = format!("变卦：{}", hex_title(bian));
            let bian_values = static_values(bian);
            let right_rows = draw_hexagram(data, bian, Some(&bian_values), false, ascii, style);
            let left_width = std::iter::once(display_width(&left_header))
                .chain(left_rows.iter().map(|row| display_width(row)))
                .max()
                .unwrap_or(0);

            writeln!(
                out,
                "{}{}{}",
                pad_right(&style.bold(&left_header), left_width),
                style.dim(separator),
                style.bold(&right_header)
            )
            .ok();
            for (left, right) in left_rows.iter().zip(right_rows.iter()) {
                let line = format!(
                    "{}{}{}",
                    pad_right(left, left_width),
                    style.dim(separator),
                    right
                );
                writeln!(out, "{}", line.trim_end()).ok();
            }
            if ascii {
                writeln!(
                    out,
                    "{}",
                    style.dim("（变卦各爻按静爻记 7/8；o 老阳动，x 老阴动）")
                )
                .ok();
            } else {
                writeln!(
                    out,
                    "{}",
                    style.dim("（变卦各爻按静爻记 7/8；○ 老阳动，✕ 老阴动）")
                )
                .ok();
            }
        }
        None => {
            writeln!(out, "{}", style.bold(&left_header)).ok();
            for row in &left_rows {
                writeln!(out, "{}", row.trim_end()).ok();
            }
            writeln!(out, "{}", style.dim("（无动爻，故无变卦）")).ok();
        }
    }
    out
}

fn fill(text: &str, max_width: usize) -> String {
    clip(&text.replace('\n', " "), max_width)
}

fn format_note(note: &Note, index: usize) -> String {
    let mut out = String::new();
    let source = if note.source_ref.is_empty() {
        note.source.clone()
    } else if note.source_ref.starts_with('《') {
        format!("{}{}", note.source, note.source_ref)
    } else {
        format!("{}《{}》", note.source, note.source_ref)
    };
    writeln!(out, "{}. 〔{}〕{}", index + 1, note.section, source).ok();
    writeln!(out, "   原句：{}", fill(&note.quote, 90)).ok();
    writeln!(out, "   注文：{}", fill(&note.note, 260)).ok();
    if !note.note_translation.is_empty() {
        writeln!(out, "   白话：{}", fill(&note.note_translation, 220)).ok();
    }
    if !note.source_url.is_empty() {
        writeln!(out, "   出处：{}", note.source_url).ok();
    }
    out
}

fn format_word(word: &Word) -> String {
    let mut out = String::new();
    let traditional = if word.traditional.is_empty() || word.traditional == word.character {
        String::new()
    } else {
        format!("（繁体 {}）", word.traditional)
    };
    writeln!(
        out,
        "{}{} ［{}｜{}］",
        word.character, traditional, word.level, word.types
    )
    .ok();
    for reading in &word.readings {
        writeln!(
            out,
            "  {}：{}",
            reading.pinyin,
            fill(&reading.display_gloss(), 240)
        )
        .ok();
    }
    if !word.note.is_empty() {
        writeln!(out, "  辨析：{}", fill(&word.note, 220)).ok();
    }
    out
}

/// 某卦的注疏摘录（终端内节引，JSON 中保留全文）。
pub fn append_notes(out: &mut String, hex: &Hexagram, limit: usize, style: Style) {
    let data = extras::extras();
    let notes: Vec<&Note> = data.notes_for(hex.index).take(limit).collect();
    if notes.is_empty() {
        return;
    }
    let total = data.notes_for(hex.index).count();
    writeln!(
        out,
        "\n{}",
        style.bold(&format!(
            "【注疏】{hex_name} 共 {total} 条，节引前 {} 条",
            notes.len(),
            hex_name = hex.name
        ))
    )
    .ok();
    for (index, note) in notes.iter().enumerate() {
        write!(out, "{}", format_note(note, index)).ok();
    }
}

/// 与卦名相关的字词（易读错字表）。
pub fn append_words(out: &mut String, hex: &Hexagram, style: Style) {
    let data = extras::extras();
    let words = data.words_for_name(&hex.name);
    if words.is_empty() {
        return;
    }
    writeln!(
        out,
        "\n{}",
        style.bold(&format!("【卦名用字·{}】", hex.name))
    )
    .ok();
    for word in words {
        write!(out, "{}", format_word(word)).ok();
    }
}

/// `gua` 命令的完整文本输出。
pub fn render_gua(
    data: &CoreData,
    hex: &Hexagram,
    all_sections: bool,
    ascii: bool,
    style: Style,
) -> String {
    let mut out = String::new();
    writeln!(
        out,
        "{}  {}  {}  {}",
        style.bold(&format!("第 {} 卦", hex.index)),
        style.cyan(&hex.symbol),
        style.bold(&hex.name),
        data::trigram_text(hex)
    )
    .ok();
    writeln!(out, "{}", style.dim(&hex.full_name)).ok();
    writeln!(out).ok();
    for row in draw_hexagram(data, hex, None, false, ascii, style) {
        writeln!(out, "{}", row.trim_end()).ok();
    }

    writeln!(out, "\n{}", style.bold("【卦辞】")).ok();
    writeln!(out, "{}", hex.judgment).ok();

    writeln!(out, "\n{}", style.bold("【爻辞】")).ok();
    for position in 0..6 {
        if let Some(yao) = data.yao(hex.index, position) {
            writeln!(out, "{}：{}", style.cyan(&yao.name), yao.text).ok();
            if !yao.xiao_xiang.is_empty() {
                writeln!(out, "  象曰：{}", style.dim(&yao.xiao_xiang)).ok();
            }
        }
    }
    for special in ["用九", "用六"] {
        if let Some(yao) = data.special_yao(hex.index, special) {
            writeln!(out, "{}：{}", style.cyan(&yao.name), yao.text).ok();
            if !yao.xiao_xiang.is_empty() {
                writeln!(out, "  象曰：{}", style.dim(&yao.xiao_xiang)).ok();
            }
        }
    }

    if all_sections {
        if !hex.tuan.is_empty() {
            writeln!(out, "\n{}", style.bold("【彖传】")).ok();
            writeln!(out, "{}", hex.tuan).ok();
        }
        if !hex.xiang.is_empty() {
            writeln!(out, "\n{}", style.bold("【大象传】")).ok();
            writeln!(out, "{}", hex.xiang).ok();
        }
        if !hex.wenyan.is_empty() {
            writeln!(out, "\n{}", style.bold("【文言】")).ok();
            writeln!(out, "{}", hex.wenyan).ok();
        }
    }

    append_notes(&mut out, hex, 3, style);
    append_words(&mut out, hex, style);
    out
}

fn role_label(reading: &Reading<'_>, hex_index: u8) -> &'static str {
    let is_ben = reading.ben.index == hex_index;
    let is_bian = reading.bian.map(|h| h.index) == Some(hex_index);
    match (is_ben, is_bian) {
        (true, true) => "本卦/变卦",
        (true, false) => "本卦",
        (false, true) => "变卦",
        (false, false) => "卦",
    }
}

fn format_read_item(reading: &Reading<'_>, item: &ReadItem<'_>, style: Style) -> String {
    let mut out = String::new();
    let role = role_label(reading, item.hex_index);
    let header = format!(
        "▍{}｜{}·{}·{}",
        item.rank.label(),
        role,
        item.hex_name,
        item.title
    );
    let header = match item.rank {
        Rank::Primary => style.bold(&style.yellow(&header)),
        Rank::Secondary => style.dim(&header),
        Rank::Equal => style.bold(&header),
    };
    writeln!(out, "{header}").ok();
    writeln!(out, "{}", item.text).ok();
    if let Some(xiao) = item.xiao_xiang {
        if !xiao.is_empty() {
            writeln!(out, "  象曰：{}", style.dim(xiao)).ok();
        }
    }
    out
}

/// `read` / `cast` 共用的解卦正文（不含所问与起卦信息）。
pub fn render_reading_body(
    data: &CoreData,
    reading: &Reading<'_>,
    ascii: bool,
    style: Style,
) -> String {
    let mut out = String::new();
    writeln!(out, "{}", style.bold("【卦象】")).ok();
    write!(out, "{}", render_hexagram_pair(data, reading, ascii, style)).ok();

    writeln!(
        out,
        "\n{}",
        style.bold(&format!(
            "【主读·第 {} 条】{}",
            reading.rule.ordinal(),
            reading.rule.explanation()
        ))
    )
    .ok();
    if reading.moving.is_empty() {
        writeln!(out, "动爻：无").ok();
    } else {
        let names: Vec<String> = reading
            .moving
            .iter()
            .map(|&position| data.yao_title(reading.ben.index, position))
            .collect();
        writeln!(out, "动爻：{}（共 {} 爻）", names.join("、"), names.len()).ok();
    }
    writeln!(out).ok();
    for item in &reading.items {
        write!(out, "{}", format_read_item(reading, item, style)).ok();
        writeln!(out).ok();
    }

    // 注疏：只列主读文本涉及的卦，避免一次输出过多。
    let mut used: Vec<u8> = Vec::new();
    for item in &reading.items {
        if !used.contains(&item.hex_index) {
            used.push(item.hex_index);
        }
    }
    let mut first = true;
    for hex_index in used {
        let Some(hex) = data.hexagram(hex_index) else {
            continue;
        };
        let notes: Vec<&Note> = extras::extras().notes_for(hex_index).take(3).collect();
        if notes.is_empty() {
            continue;
        }
        if first {
            writeln!(out, "{}", style.bold("【注疏】")).ok();
            first = false;
        }
        writeln!(
            out,
            "{}",
            style.bold(&format!(
                "▸ {}·{}（前 3 条）",
                role_label(reading, hex_index),
                hex.name
            ))
        )
        .ok();
        for (index, note) in notes.iter().enumerate() {
            write!(out, "{}", format_note(note, index)).ok();
        }
    }

    writeln!(
        out,
        "{}",
        style.dim("（本工具只呈现经文与主读依据，不作事件预测。）")
    )
    .ok();
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::data::core;
    use crate::reading::Reading;

    #[test]
    fn cjk_width_is_two_ascii_is_one() {
        assert_eq!(display_width("abc"), 3);
        assert_eq!(display_width("中文"), 4);
        assert_eq!(display_width("乾为天"), 6);
        assert_eq!(display_width("䷀"), 2);
        assert_eq!(display_width("━━━━━"), 5);
        assert_eq!(display_width("○✕"), 2);
        assert_eq!(display_width("a中b"), 4);
        // ANSI 转义不占列。
        assert_eq!(display_width("\x1b[31m红\x1b[0m"), 2);
        assert_eq!(display_width("e\u{0301}"), 1);
    }

    #[test]
    fn padding_uses_display_width() {
        assert_eq!(pad_right("中", 4), "中  ");
        assert_eq!(pad_right("中", 1), "中");
        assert_eq!(pad_left("中", 4), "  中");
        assert_eq!(clip("一二三四五", 6), "一……");
        assert_eq!(clip("abcdefg", 6), "ab……");
        assert_eq!(clip("abc", 5), "abc");
    }

    #[test]
    fn diagram_rows_align_and_mark_moving_lines() {
        let data = core();
        let hex = data.find("乾").unwrap();
        let values = [9u8, 9, 9, 9, 9, 9];
        let rows = draw_hexagram(data, hex, Some(&values), true, false, Style::new(false));
        assert_eq!(rows.len(), 6);
        let width = display_width(&rows[0]);
        assert!(rows.iter().all(|row| display_width(row) == width));
        assert!(rows.iter().all(|row| row.contains('○')));
        // 上爻在最上面。
        assert!(rows[0].starts_with("上九"));
        assert!(rows[5].starts_with("初九"));
        let ascii_rows = draw_hexagram(data, hex, Some(&values), true, true, Style::new(false));
        assert!(ascii_rows.iter().all(|row| row.contains("=======")));
        assert!(ascii_rows.iter().all(|row| row.contains('o')));
        assert!(ascii_rows.iter().all(|row| !row.contains('○')));
    }

    #[test]
    fn pair_is_side_by_side_and_aligned() {
        let data = core();
        // 乾之坤（六爻全动）。
        let reading = Reading::build(data, &[9, 9, 9, 9, 9, 9]).unwrap();
        let text = render_hexagram_pair(data, &reading, false, Style::new(false));
        let lines: Vec<&str> = text.lines().collect();
        assert!(lines[0].contains("本卦："));
        assert!(lines[0].contains("变卦："));
        assert!(lines[0].contains("│"));
        // 去掉表头与说明后，六个卦象行都含分隔符。
        let diagram: Vec<&&str> = lines.iter().filter(|line| line.contains('│')).collect();
        assert_eq!(diagram.len(), 7); // 1 表头 + 6 爻
        assert!(text.contains("○ 老阳动"));
    }

    #[test]
    fn color_can_be_disabled() {
        let data = core();
        let hex = data.find("乾").unwrap();
        let plain = render_gua(data, hex, false, false, Style::new(false));
        assert!(!plain.contains("\x1b["));
        let colored = render_gua(data, hex, false, false, Style::new(true));
        assert!(colored.contains("\x1b["));
        assert_eq!(
            display_width(colored.lines().next().unwrap()),
            display_width(plain.lines().next().unwrap())
        );
    }

    #[test]
    fn list_has_64_rows_plus_header() {
        let data = core();
        let text = render_list(data, Style::new(false));
        assert_eq!(text.lines().count(), 65);
    }
}
