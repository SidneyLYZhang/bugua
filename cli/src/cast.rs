//! 起卦：铜钱法与揲蓍法。
//!
//! 六爻一律自初爻起记录，`values[0]` 是第 1 次所得。

use crate::rng::Random;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CastMethod {
    Coin,
    Yarrow,
}

impl CastMethod {
    pub fn id(self) -> &'static str {
        match self {
            CastMethod::Coin => "coin",
            CastMethod::Yarrow => "yarrow",
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            CastMethod::Coin => "铜钱法",
            CastMethod::Yarrow => "揲蓍法",
        }
    }

    pub fn parse(value: &str) -> Option<Self> {
        match value {
            "coin" => Some(CastMethod::Coin),
            "yarrow" => Some(CastMethod::Yarrow),
            _ => None,
        }
    }
}

/// 一爻揲蓍的三变记录，便于 `--json` 审计与教学复现。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct YarrowLine {
    /// 该爻的爻值：6/7/8/9。
    pub value: u8,
    /// 三变各自的归奇数（第一变 5/9，后两变 4/8）。
    pub changes: [u8; 3],
    /// 三变后的余额（36/32/28/24）。
    pub balance: u8,
}

#[derive(Debug, Clone)]
pub struct CastResult {
    pub method: CastMethod,
    pub values: [u8; 6],
    /// 仅揲蓍法保留三变明细。
    pub yarrow: Option<[YarrowLine; 6]>,
}

/// 按指定方法起卦，第 1 次为初爻。
pub fn cast(method: CastMethod, rng: &mut Random) -> Result<CastResult, String> {
    match method {
        CastMethod::Coin => {
            let mut values = [0u8; 6];
            for slot in values.iter_mut() {
                *slot = coin_yao(rng)?;
            }
            Ok(CastResult {
                method,
                values,
                yarrow: None,
            })
        }
        CastMethod::Yarrow => {
            let mut traces = [YarrowLine::default(); 6];
            let mut values = [0u8; 6];
            for (index, slot) in traces.iter_mut().enumerate() {
                *slot = yarrow_yao(rng)?;
                values[index] = slot.value;
            }
            Ok(CastResult {
                method,
                values,
                yarrow: Some(traces),
            })
        }
    }
}

/// 铜钱法一爻：三枚铜钱，字面记 2、背面记 3，三枚之和为 6/7/8/9。
pub fn coin_yao(rng: &mut Random) -> Result<u8, String> {
    let mut sum = 0u8;
    for _ in 0..3 {
        // 0 = 字（2），1 = 背（3）。
        sum += 2 + rng.below(2)? as u8;
    }
    Ok(sum)
}

/// 揲蓍法一爻：49 策起，三变后余额换算爻值。
///
/// 每一变：把当前 `n` 策分成左 `L`、右 `R = n - L`，`L` 在 `1..=n-2`
/// 内均匀取值（保证 `R >= 2`）；从右堆取 1 根挂起；`a = L % 4`、
/// `b = (R - 1) % 4`（余 0 记 4）；归奇 `t = 1 + a + b`。
pub fn yarrow_yao(rng: &mut Random) -> Result<YarrowLine, String> {
    let mut remaining = 49u32;
    let mut changes = [0u8; 3];
    for (variant, slot) in changes.iter_mut().enumerate() {
        // L 可取 1..=n-2，共 n-2 个值；n 至少为 24，不会下溢。
        let left = 1 + rng.below((remaining - 2) as u64)? as u32;
        let right = remaining - left;
        let a = match left % 4 {
            0 => 4,
            value => value,
        };
        let b = match (right - 1) % 4 {
            0 => 4,
            value => value,
        };
        let t = 1 + a + b;
        let legal = if variant == 0 {
            t == 5 || t == 9
        } else {
            t == 4 || t == 8
        };
        if !legal {
            return Err(format!(
                "揲蓍法内部错误：第 {} 变得归奇数 {}（L={}，R={}），不在允许集合内。",
                variant + 1,
                t,
                left,
                right
            ));
        }
        remaining -= t;
        *slot = t as u8;
    }

    let value = match remaining {
        36 => 9,
        32 => 8,
        28 => 7,
        24 => 6,
        other => {
            return Err(format!(
                "揲蓍法内部错误：三变后余额为 {}，应为 36/32/28/24。",
                other
            ))
        }
    };

    Ok(YarrowLine {
        value,
        changes,
        balance: remaining as u8,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn coin_values_are_in_range() {
        let mut rng = Random::seeded(7);
        for _ in 0..1000 {
            let value = coin_yao(&mut rng).unwrap();
            assert!((6..=9).contains(&value), "铜钱爻值越界：{value}");
        }
    }

    #[test]
    fn coin_cast_is_deterministic_for_seed() {
        let mut first = Random::seeded(42);
        let mut second = Random::seeded(42);
        let a = cast(CastMethod::Coin, &mut first).unwrap();
        let b = cast(CastMethod::Coin, &mut second).unwrap();
        assert_eq!(a.values, b.values);
        assert!(a.yarrow.is_none());
    }

    #[test]
    fn yarrow_traces_follow_legal_sets() {
        let mut rng = Random::seeded(2026);
        for _ in 0..200 {
            let line = yarrow_yao(&mut rng).unwrap();
            assert!(line.changes[0] == 5 || line.changes[0] == 9);
            assert!(line.changes[1] == 4 || line.changes[1] == 8);
            assert!(line.changes[2] == 4 || line.changes[2] == 8);
            assert!([36, 32, 28, 24].contains(&line.balance));
            let expected = match line.balance {
                36 => 9,
                32 => 8,
                28 => 7,
                24 => 6,
                _ => unreachable!(),
            };
            assert_eq!(line.value, expected);
            let sum: u16 = line.changes.iter().map(|&c| c as u16).sum();
            assert_eq!(49 - sum, line.balance as u16);
        }
    }

    /// 需求要求的 sanity 检查：用 `--seed` 起卦 1000 次，老阴（6）应明显
    /// 少于少阴（8）；不断言精确概率，也不断言其他爻值的比例。
    #[test]
    fn yarrow_1000_casts_prefer_8_over_6() {
        let mut counts = [0usize; 4]; // 下标 6/7/8/9
        let mut lines = 0usize;
        for seed in 0..1000u64 {
            let mut rng = Random::seeded(seed);
            let result = cast(CastMethod::Yarrow, &mut rng).unwrap();
            let traces = result.yarrow.unwrap();
            for trace in traces {
                assert!([36, 32, 28, 24].contains(&trace.balance));
                assert!((6..=9).contains(&trace.value));
                counts[(trace.value - 6) as usize] += 1;
                lines += 1;
            }
        }
        assert_eq!(lines, 6000);
        let six = counts[0];
        let eight = counts[2];
        assert!(six < eight, "老阴 {six} 应少于少阴 {eight}");
        assert!(
            six * 2 < eight,
            "老阴 {six} 应明显少于少阴 {eight}（sanity，不断言精确概率）"
        );
        // 四种爻值都应出现，避免随机源失效。
        assert!(counts.iter().all(|&count| count > 0), "统计：{counts:?}");
        eprintln!(
            "揲蓍 1000 次起卦（6000 爻）统计：6={} 7={} 8={} 9={}",
            counts[0], counts[1], counts[2], counts[3]
        );
    }

    #[test]
    fn yarrow_cast_is_deterministic_for_seed() {
        let mut first = Random::seeded(99);
        let mut second = Random::seeded(99);
        let a = cast(CastMethod::Yarrow, &mut first).unwrap();
        let b = cast(CastMethod::Yarrow, &mut second).unwrap();
        assert_eq!(a.values, b.values);
        assert_eq!(a.yarrow, b.yarrow);
    }
}
