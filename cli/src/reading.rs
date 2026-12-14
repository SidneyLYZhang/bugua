//! 爻值、本卦/变卦与朱熹《易学启蒙》七条主读规则。

use crate::data::{CoreData, Hexagram};

/// 六个爻值，自初爻至上爻（自下而上）。
pub type Values = [u8; 6];

/// 解析用户输入的六位爻值。
///
/// * 必须恰好 6 个字符，只允许 `6/7/8/9`；
/// * 默认按「自初爻至上爻」理解；
/// * `from_top == true` 时用户按自上而下输入，内部先反转。
pub fn parse_values(input: &str, from_top: bool) -> Result<Values, String> {
    let text = input.trim();
    let chars: Vec<char> = text.chars().collect();
    if chars.len() != 6 {
        return Err(format!(
            "爻值必须恰好 6 个字符（当前 {} 个）：「{}」。请输入自初爻至上爻的 6/7/8/9，例如 798789。",
            chars.len(),
            text
        ));
    }
    let mut values = [0u8; 6];
    for (i, ch) in chars.iter().enumerate() {
        values[i] = match ch {
            '6' => 6,
            '7' => 7,
            '8' => 8,
            '9' => 9,
            _ => {
                return Err(format!(
                    "第 {} 个字符「{}」非法：爻值只能由 6、7、8、9 组成。",
                    i + 1,
                    ch
                ))
            }
        };
    }
    if from_top {
        values.reverse();
    }
    Ok(values)
}

/// 六爻阴阳：7、9 为阳（1），6、8 为阴（0）。
pub fn ben_lines(values: &Values) -> [u8; 6] {
    let mut lines = [0u8; 6];
    for (i, &value) in values.iter().enumerate() {
        lines[i] = if value == 7 || value == 9 { 1 } else { 0 };
    }
    lines
}

/// 变卦阴阳：在本卦基础上，每个动爻（6 或 9）取反。
pub fn changed_lines(values: &Values) -> [u8; 6] {
    let mut lines = ben_lines(values);
    for (i, &value) in values.iter().enumerate() {
        if value == 6 || value == 9 {
            lines[i] ^= 1;
        }
    }
    lines
}

/// 动爻位置（0 = 初爻）。
pub fn moving_positions(values: &Values) -> Vec<usize> {
    (0..6)
        .filter(|&i| values[i] == 6 || values[i] == 9)
        .collect()
}

/// 六爻阴阳的 `111000` 形式，便于错误信息与 JSON 使用。
pub fn values_text(values: &Values) -> String {
    values.iter().map(|v| char::from(b'0' + v)).collect()
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ReadKind {
    Judgment,
    Line,
    UseNine,
    UseSix,
}

impl ReadKind {
    /// JSON 字段 `kind` 的取值。
    pub fn id(self) -> &'static str {
        match self {
            ReadKind::Judgment => "judgment",
            ReadKind::Line => "line",
            ReadKind::UseNine => "use_nine",
            ReadKind::UseSix => "use_six",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Rank {
    /// 主读。
    Primary,
    /// 参读。
    Secondary,
    /// 并列，不分主次。
    Equal,
}

impl Rank {
    pub fn label(self) -> &'static str {
        match self {
            Rank::Primary => "主读",
            Rank::Secondary => "参读",
            Rank::Equal => "并列",
        }
    }

    pub fn id(self) -> &'static str {
        match self {
            Rank::Primary => "primary",
            Rank::Secondary => "secondary",
            Rank::Equal => "equal",
        }
    }
}

/// 一条主读/参读文本。
#[derive(Debug, Clone)]
pub struct ReadItem<'a> {
    pub kind: ReadKind,
    pub rank: Rank,
    /// 文本所属卦的序号。
    pub hex_index: u8,
    pub hex_name: &'a str,
    /// 0..=5 表示第几爻；卦辞与用九/用六为 None。
    pub position: Option<usize>,
    /// 卦辞、九三、用九……
    pub title: String,
    pub text: &'a str,
    pub xiao_xiang: Option<&'a str>,
    /// 文本取自变卦（用于 n=4/5/6 及三爻动的变卦卦辞）。
    pub from_changed: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Rule {
    Zero,
    One,
    Two,
    Three,
    Four,
    Five,
    SixUseNine,
    SixUseSix,
    SixChanged,
}

impl Rule {
    pub fn number(self) -> u8 {
        match self {
            Rule::Zero => 0,
            Rule::One => 1,
            Rule::Two => 2,
            Rule::Three => 3,
            Rule::Four => 4,
            Rule::Five => 5,
            Rule::SixUseNine | Rule::SixUseSix | Rule::SixChanged => 6,
        }
    }

    /// 朱熹七条的传统序号（1..=7）。
    pub fn ordinal(self) -> u8 {
        self.number() + 1
    }

    pub fn explanation(self) -> &'static str {
        match self {
            Rule::Zero => "六爻皆静，以本卦卦辞占。",
            Rule::One => "一爻动，以本卦动爻的爻辞占。",
            Rule::Two => "二爻动，合读本卦两动爻的爻辞，以位置较高者为主。",
            Rule::Three => "三爻动，合读本卦与变卦的卦辞，两者并列，不分主次。",
            Rule::Four => "四爻动，读变卦中两静爻的爻辞，以位置较低者为主。",
            Rule::Five => "五爻动，读变卦中唯一静爻的爻辞。",
            Rule::SixUseNine => "六爻皆动，本卦为乾且六爻全为老阳，读乾卦「用九」。",
            Rule::SixUseSix => "六爻皆动，本卦为坤且六爻全为老阴，读坤卦「用六」。",
            Rule::SixChanged => "六爻皆动，不是乾坤用九用六之例，读变卦卦辞。",
        }
    }
}

#[derive(Debug)]
pub struct Reading<'a> {
    pub values: Values,
    pub moving: Vec<usize>,
    pub ben: &'a Hexagram,
    pub bian: Option<&'a Hexagram>,
    pub rule: Rule,
    pub items: Vec<ReadItem<'a>>,
}

impl<'a> Reading<'a> {
    /// 按七条规则构造解卦结果。
    pub fn build(data: &'a CoreData, values: &Values) -> Result<Self, String> {
        let lines = ben_lines(values);
        let ben = data.by_lines(&lines).ok_or_else(|| {
            format!(
                "内部数据错误：找不到六爻为 {} 的卦。",
                crate::data::lines_text(&lines)
            )
        })?;
        let moving = moving_positions(values);
        let bian = if moving.is_empty() {
            None
        } else {
            let changed = changed_lines(values);
            Some(data.by_lines(&changed).ok_or_else(|| {
                format!(
                    "内部数据错误：找不到六爻为 {} 的变卦。",
                    crate::data::lines_text(&changed)
                )
            })?)
        };

        let mut items: Vec<ReadItem<'a>> = Vec::new();
        let rule = match moving.len() {
            0 => {
                items.push(judgment_item(ben, Rank::Primary, false));
                Rule::Zero
            }
            1 => {
                items.push(line_item(data, ben, moving[0], Rank::Primary, false)?);
                Rule::One
            }
            2 => {
                // 以位置较高者为主，故主读放在前面显示。
                let (lower, higher) = (moving[0], moving[1]);
                items.push(line_item(data, ben, higher, Rank::Primary, false)?);
                items.push(line_item(data, ben, lower, Rank::Secondary, false)?);
                Rule::Two
            }
            3 => {
                let bian = bian.ok_or_else(|| "内部数据错误：有动爻却缺少变卦。".to_string())?;
                items.push(judgment_item(ben, Rank::Equal, false));
                items.push(judgment_item(bian, Rank::Equal, true));
                Rule::Three
            }
            4 => {
                let bian = bian.ok_or_else(|| "内部数据错误：有动爻却缺少变卦。".to_string())?;
                let statics: Vec<usize> = (0..6)
                    .filter(|&i| values[i] == 7 || values[i] == 8)
                    .collect();
                if statics.len() != 2 {
                    return Err(format!(
                        "内部数据错误：四爻动应有两个静爻，实际 {} 个。",
                        statics.len()
                    ));
                }
                // 读变卦中两个静爻；以位置较低者为主。
                items.push(line_item(data, bian, statics[0], Rank::Primary, true)?);
                items.push(line_item(data, bian, statics[1], Rank::Secondary, true)?);
                Rule::Four
            }
            5 => {
                let bian = bian.ok_or_else(|| "内部数据错误：有动爻却缺少变卦。".to_string())?;
                let only = (0..6)
                    .find(|&i| values[i] == 7 || values[i] == 8)
                    .ok_or_else(|| "内部数据错误：五爻动时应有且仅有一个静爻。".to_string())?;
                items.push(line_item(data, bian, only, Rank::Primary, true)?);
                Rule::Five
            }
            6 => {
                let bian = bian.ok_or_else(|| "内部数据错误：有动爻却缺少变卦。".to_string())?;
                if ben.index == 1 && values.iter().all(|&v| v == 9) {
                    let yao = data
                        .special_yao(1, "用九")
                        .ok_or_else(|| "内部数据错误：乾卦缺少「用九」。".to_string())?;
                    items.push(special_item(yao, ReadKind::UseNine, Rank::Primary, ben));
                    Rule::SixUseNine
                } else if ben.index == 2 && values.iter().all(|&v| v == 6) {
                    let yao = data
                        .special_yao(2, "用六")
                        .ok_or_else(|| "内部数据错误：坤卦缺少「用六」。".to_string())?;
                    items.push(special_item(yao, ReadKind::UseSix, Rank::Primary, ben));
                    Rule::SixUseSix
                } else {
                    items.push(judgment_item(bian, Rank::Primary, true));
                    Rule::SixChanged
                }
            }
            _ => return Err("内部数据错误：动爻数超过 6。".to_string()),
        };

        Ok(Reading {
            values: *values,
            moving,
            ben,
            bian,
            rule,
            items,
        })
    }

    /// 主读项（n=3 时有两项并列）。
    pub fn primary_items(&self) -> impl Iterator<Item = &ReadItem<'a>> {
        self.items
            .iter()
            .filter(|item| item.rank == Rank::Primary || item.rank == Rank::Equal)
    }
}

fn judgment_item<'a>(hex: &'a Hexagram, rank: Rank, from_changed: bool) -> ReadItem<'a> {
    ReadItem {
        kind: ReadKind::Judgment,
        rank,
        hex_index: hex.index,
        hex_name: &hex.name,
        position: None,
        title: "卦辞".to_string(),
        text: &hex.judgment,
        xiao_xiang: None,
        from_changed,
    }
}

fn line_item<'a>(
    data: &'a CoreData,
    hex: &'a Hexagram,
    position: usize,
    rank: Rank,
    from_changed: bool,
) -> Result<ReadItem<'a>, String> {
    let yao = data.yao(hex.index, position).ok_or_else(|| {
        format!(
            "内部数据错误：{} 缺少第 {} 爻（{}）。",
            hex.name,
            position + 1,
            crate::data::yao_title(position, hex.lines[position] == 1)
        )
    })?;
    Ok(ReadItem {
        kind: ReadKind::Line,
        rank,
        hex_index: hex.index,
        hex_name: &hex.name,
        position: Some(position),
        title: yao.name.clone(),
        text: &yao.text,
        xiao_xiang: Some(&yao.xiao_xiang),
        from_changed,
    })
}

fn special_item<'a>(
    yao: &'a crate::data::Yao,
    kind: ReadKind,
    rank: Rank,
    hex: &'a Hexagram,
) -> ReadItem<'a> {
    ReadItem {
        kind,
        rank,
        hex_index: hex.index,
        hex_name: &hex.name,
        position: None,
        title: yao.name.clone(),
        text: &yao.text,
        xiao_xiang: Some(&yao.xiao_xiang),
        from_changed: false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::data::{core, yao_title};

    fn reading(values: [u8; 6]) -> Reading<'static> {
        Reading::build(core(), &values).expect("解卦不应失败")
    }

    #[test]
    fn n0_reads_ben_judgment() {
        // 乾，六爻皆静。
        let r = reading([7, 7, 7, 7, 7, 7]);
        assert_eq!(r.rule, Rule::Zero);
        assert_eq!(r.ben.name, "乾");
        assert!(r.bian.is_none());
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].kind, ReadKind::Judgment);
        assert_eq!(r.items[0].rank, Rank::Primary);
        assert!(r.items[0].text.contains("元亨"));
        assert!(r.items[0].hex_name == "乾");
    }

    #[test]
    fn n1_reads_ben_moving_line() {
        // 乾初九动。
        let r = reading([9, 7, 7, 7, 7, 7]);
        assert_eq!(r.rule, Rule::One);
        assert_eq!(r.bian.unwrap().name, "姤");
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].title, "初九");
        assert!(r.items[0].text.contains("潜龙勿用"));
        assert!(!r.items[0].from_changed);
    }

    #[test]
    fn n2_reads_two_ben_lines_high_one_primary() {
        // 乾九二、九四动，以九四为主。
        let r = reading([7, 9, 7, 9, 7, 7]);
        assert_eq!(r.rule, Rule::Two);
        assert_eq!(r.moving, vec![1, 3]);
        assert_eq!(r.items.len(), 2);
        assert_eq!(r.items[0].rank, Rank::Primary);
        assert_eq!(r.items[0].title, "九四");
        assert!(r.items[0].text.contains("或跃在渊"));
        assert!(!r.items[0].from_changed);
        assert_eq!(r.items[1].title, "九二");
        assert!(r.items[1].text.contains("见龙在田"));
        assert_eq!(r.items[1].rank, Rank::Secondary);
    }

    #[test]
    fn n3_reads_both_judgments_equally() {
        // 乾上三爻动，变卦为泰。
        let r = reading([7, 7, 7, 9, 9, 9]);
        assert_eq!(r.rule, Rule::Three);
        let bian = r.bian.unwrap();
        assert_eq!(bian.name, "泰");
        assert_eq!(r.items.len(), 2);
        assert_eq!(r.items[0].kind, ReadKind::Judgment);
        assert_eq!(r.items[0].hex_name, "乾");
        assert_eq!(r.items[0].rank, Rank::Equal);
        assert_eq!(r.items[1].hex_name, "泰");
        assert_eq!(r.items[1].rank, Rank::Equal);
        assert!(r.items[1].text.contains("小往大来"));
        assert!(r.items[1].from_changed);
    }

    #[test]
    fn n4_reads_bian_static_lines_low_one_primary() {
        // 大壮下四爻为老阳、上两爻为少阴，四爻动，变卦为坤。
        let r = reading([9, 9, 9, 9, 8, 8]);
        assert_eq!(r.rule, Rule::Four);
        assert_eq!(r.ben.name, "大壮");
        let bian = r.bian.unwrap();
        assert_eq!(bian.name, "坤");
        assert_eq!(r.items.len(), 2);
        assert_eq!(r.items[0].rank, Rank::Primary);
        assert_eq!(r.items[0].title, "六五");
        assert!(r.items[0].text.contains("黄裳"));
        assert_eq!(r.items[0].hex_name, "坤");
        assert!(r.items[0].from_changed);
        assert_eq!(r.items[1].title, "上六");
        assert!(r.items[1].text.contains("龙战于野"));
        assert_eq!(r.items[1].rank, Rank::Secondary);
    }

    #[test]
    fn n5_reads_bian_single_static_line() {
        // 夬上爻为静爻，其余五爻动；变卦为坤。
        let r = reading([9, 9, 9, 9, 9, 8]);
        assert_eq!(r.rule, Rule::Five);
        assert_eq!(r.ben.name, "夬");
        let bian = r.bian.unwrap();
        assert_eq!(bian.name, "坤");
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].title, "上六");
        assert!(r.items[0].text.contains("龙战于野"));
        assert_eq!(r.items[0].hex_name, "坤");
        assert!(r.items[0].from_changed);
    }

    #[test]
    fn n6_qian_all_nines_reads_use_nine() {
        let r = reading([9, 9, 9, 9, 9, 9]);
        assert_eq!(r.rule, Rule::SixUseNine);
        assert_eq!(r.ben.name, "乾");
        assert_eq!(r.bian.unwrap().name, "坤");
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].kind, ReadKind::UseNine);
        assert_eq!(r.items[0].title, "用九");
        assert!(r.items[0].text.contains("群龙无首"));
    }

    #[test]
    fn n6_kun_all_sixes_reads_use_six() {
        let r = reading([6, 6, 6, 6, 6, 6]);
        assert_eq!(r.rule, Rule::SixUseSix);
        assert_eq!(r.ben.name, "坤");
        assert_eq!(r.bian.unwrap().name, "乾");
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].kind, ReadKind::UseSix);
        assert_eq!(r.items[0].title, "用六");
        assert!(r.items[0].text.contains("利永贞"));
    }

    #[test]
    fn n6_other_hex_reads_bian_judgment() {
        // 屯六爻全动，变卦为鼎。
        let r = reading([9, 6, 6, 6, 9, 6]);
        assert_eq!(r.rule, Rule::SixChanged);
        assert_eq!(r.ben.name, "屯");
        assert_eq!(r.bian.unwrap().name, "鼎");
        assert_eq!(r.items.len(), 1);
        assert_eq!(r.items[0].kind, ReadKind::Judgment);
        assert_eq!(r.items[0].hex_name, "鼎");
        assert!(r.items[0].from_changed);
    }

    #[test]
    fn parse_values_accepts_only_six_digits() {
        assert_eq!(parse_values("678978", false).unwrap(), [6, 7, 8, 9, 7, 8]);
        assert_eq!(parse_values(" 678978 ", false).unwrap(), [6, 7, 8, 9, 7, 8]);
        assert_eq!(parse_values("987876", true).unwrap(), [6, 7, 8, 7, 8, 9]);
        for bad in [
            "",
            "12345",
            "7777777",
            "000000",
            "77777a",
            "６７８９７８",
            "7 8 9 7 8",
        ] {
            assert!(parse_values(bad, false).is_err(), "「{bad}」应被拒绝");
        }
    }

    #[test]
    fn ben_and_changed_lines_follow_rules() {
        // 6/8 阴，7/9 阳；6/9 为动爻。
        let values = [6, 7, 8, 9, 7, 8];
        assert_eq!(ben_lines(&values), [0, 1, 0, 1, 1, 0]);
        assert_eq!(changed_lines(&values), [1, 1, 0, 0, 1, 0]);
        assert_eq!(moving_positions(&values), vec![0, 3]);
        assert_eq!(values_text(&values), "678978");
    }

    #[test]
    fn all_yao_titles_match_data() {
        let data = core();
        for hex in &data.hexagrams {
            for position in 0..6 {
                assert_eq!(
                    data.yao_title(hex.index, position),
                    yao_title(position, hex.lines[position] == 1)
                );
            }
        }
    }

    #[test]
    fn all_64_hexagrams_round_trip_static_and_all_moving() {
        let data = core();
        assert_eq!(data.hexagrams.len(), 64);
        for hex in &data.hexagrams {
            // 静爻序列：阳→7、阴→8，必须解析回同一卦且无变卦。
            let static_values: [u8; 6] =
                std::array::from_fn(|i| if hex.lines[i] == 1 { 7 } else { 8 });
            let reading = Reading::build(data, &static_values).unwrap();
            assert_eq!(reading.ben.index, hex.index, "静爻应回到本卦");
            assert!(reading.bian.is_none(), "无动爻时不应有变卦");
            assert!(reading.moving.is_empty());
            assert_eq!(reading.rule, Rule::Zero);

            // 全动序列：阳→9、阴→6，本卦不变，变卦必须是阴阳互补卦。
            let moving_values: [u8; 6] =
                std::array::from_fn(|i| if hex.lines[i] == 1 { 9 } else { 6 });
            let reading = Reading::build(data, &moving_values).unwrap();
            assert_eq!(reading.ben.index, hex.index, "全动时本卦仍应匹配");
            let bian = reading.bian.expect("六爻全动必有变卦");
            let expected: [u8; 6] = std::array::from_fn(|i| 1 - hex.lines[i]);
            assert_eq!(
                bian.lines, expected,
                "第 {} 卦的变卦应为阴阳互补卦",
                hex.index
            );
            assert_eq!(reading.rule.number(), 6);
            assert_eq!(reading.moving.len(), 6);
        }
    }
}
