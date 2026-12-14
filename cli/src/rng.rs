//! 随机数：系统 CSPRNG（混入起卦时刻）与可复现的 splitmix64。

use std::time::{SystemTime, UNIX_EPOCH};

/// splitmix64 的黄金分割常数。
pub const GOLDEN_GAMMA: u64 = 0x9E37_79B9_7F4A_7C15;

/// splitmix64 的一步混合。
pub fn splitmix64(state: &mut u64) -> u64 {
    *state = state.wrapping_add(GOLDEN_GAMMA);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

/// 确定性 PRNG：splitmix64。`--seed` 模式使用。
#[derive(Debug, Clone)]
pub struct SplitMix64 {
    state: u64,
}

impl SplitMix64 {
    pub fn new(seed: u64) -> Self {
        SplitMix64 { state: seed }
    }

    pub fn next_u64(&mut self) -> u64 {
        splitmix64(&mut self.state)
    }
}

fn now_nanos() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0)
}

/// 系统密码学随机源。
///
/// * Windows：`BCryptGenRandom`（bcrypt.dll）；
/// * Unix：读取 `/dev/urandom`。
///
/// 每次取数都会把当前时刻的纳秒值与 CSPRNG 输出、内部计数器一起做
/// splitmix64 混合，使「起卦时刻」参与结果。
#[derive(Debug)]
pub struct CryptoRng {
    buffer: [u8; 64],
    position: usize,
    time_seed: u64,
    counter: u64,
}

impl CryptoRng {
    pub fn new() -> Result<Self, String> {
        let mut buffer = [0u8; 64];
        fill_os(&mut buffer)?;
        let nanos = now_nanos();
        let time_seed =
            (nanos as u64) ^ ((nanos >> 64) as u64) ^ (((nanos >> 32) as u64).rotate_left(23));
        Ok(CryptoRng {
            buffer,
            position: 0,
            time_seed,
            counter: 0,
        })
    }

    fn refill(&mut self) -> Result<(), String> {
        fill_os(&mut self.buffer)?;
        self.position = 0;
        Ok(())
    }

    pub fn next_u64(&mut self) -> Result<u64, String> {
        if self.position + 8 > self.buffer.len() {
            self.refill()?;
        }
        let mut bytes = [0u8; 8];
        bytes.copy_from_slice(&self.buffer[self.position..self.position + 8]);
        self.position += 8;

        let raw = u64::from_le_bytes(bytes);
        let now = now_nanos() as u64;
        self.counter = self.counter.wrapping_add(1);
        let mut state =
            raw ^ self.time_seed ^ now.rotate_left(17) ^ self.counter.wrapping_mul(GOLDEN_GAMMA);
        Ok(splitmix64(&mut state))
    }
}

#[cfg(windows)]
mod platform {
    use core::ffi::c_void;

    // 说明：Windows 上取系统密码学随机数必须调用 Win32 API，标准库没有
    // 公开的等价接口，因此这里声明一个 extern 函数。`unsafe` 仅用于跨
    // FFI 边界调用 BCryptGenRandom；参数与缓冲区长度均由本模块校验，
    // 这是全项目唯一使用 unsafe 的地方。
    #[link(name = "bcrypt")]
    unsafe extern "system" {
        fn BCryptGenRandom(
            h_algorithm: *mut c_void,
            pb_buffer: *mut u8,
            cb_buffer: u32,
            dw_flags: u32,
        ) -> i32;
    }

    /// `BCRYPT_USE_SYSTEM_PREFERRED_RNG`：句柄传 NULL，使用系统首选 RNG。
    const BCRYPT_USE_SYSTEM_PREFERRED_RNG: u32 = 0x0000_0002;

    pub(super) fn fill_os(buffer: &mut [u8]) -> Result<(), String> {
        if buffer.is_empty() {
            return Ok(());
        }
        let len = u32::try_from(buffer.len())
            .map_err(|_| format!("随机数缓冲区过大：{} 字节", buffer.len()))?;
        // 安全性：buffer 是可写切片且长度已转入 u32；句柄为 NULL 是
        // BCRYPT_USE_SYSTEM_PREFERRED_RNG 模式的要求；调用期间缓冲区
        // 独占借用，不会被移动或释放。
        let status = unsafe {
            BCryptGenRandom(
                core::ptr::null_mut(),
                buffer.as_mut_ptr(),
                len,
                BCRYPT_USE_SYSTEM_PREFERRED_RNG,
            )
        };
        if status >= 0 {
            Ok(())
        } else {
            Err(format!(
                "调用 BCryptGenRandom 失败（NTSTATUS=0x{:08X}），无法取得安全随机数。",
                status as u32
            ))
        }
    }
}

#[cfg(unix)]
mod platform {
    use std::io::Read;

    pub(super) fn fill_os(buffer: &mut [u8]) -> Result<(), String> {
        let mut file = std::fs::File::open("/dev/urandom")
            .map_err(|err| format!("无法打开 /dev/urandom：{err}"))?;
        file.read_exact(buffer)
            .map_err(|err| format!("读取 /dev/urandom 失败：{err}"))
    }
}

#[cfg(not(any(windows, unix)))]
mod platform {
    pub(super) fn fill_os(_buffer: &mut [u8]) -> Result<(), String> {
        Err("当前平台没有可用的系统密码学随机数源。".to_string())
    }
}

use platform::fill_os;

/// 随机源：系统 CSPRNG 或 `--seed` 指定的确定性 PRNG。
#[derive(Debug)]
pub enum Random {
    Crypto(CryptoRng),
    Seeded(SplitMix64),
}

impl Random {
    pub fn system() -> Result<Self, String> {
        Ok(Random::Crypto(CryptoRng::new()?))
    }

    pub fn seeded(seed: u64) -> Self {
        Random::Seeded(SplitMix64::new(seed))
    }

    pub fn is_reproducible(&self) -> bool {
        matches!(self, Random::Seeded(_))
    }

    pub fn next_u64(&mut self) -> Result<u64, String> {
        match self {
            Random::Crypto(rng) => rng.next_u64(),
            Random::Seeded(rng) => Ok(rng.next_u64()),
        }
    }

    /// `[0, upper)` 内的均匀随机数，用拒绝采样消除取模偏差。
    pub fn below(&mut self, upper: u64) -> Result<u64, String> {
        if upper == 0 {
            return Err("内部错误：随机数上界不能为 0。".to_string());
        }
        // 2^64 mod upper：令 rem = (2^64 - 1) mod upper，则 m = (rem + 1) mod upper。
        // 拒绝 [2^64 - m, 2^64) 后剩余区间长度是 upper 的整数倍。
        let rem = u64::MAX % upper;
        let m = (rem + 1) % upper;
        let limit = if m == 0 { None } else { Some(u64::MAX - m + 1) };
        loop {
            let value = self.next_u64()?;
            match limit {
                Some(limit) if value >= limit => continue,
                _ => return Ok(value % upper),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn splitmix_is_deterministic_and_seed_sensitive() {
        let mut a = SplitMix64::new(42);
        let mut b = SplitMix64::new(42);
        let mut c = SplitMix64::new(43);
        let first: Vec<u64> = (0..8).map(|_| a.next_u64()).collect();
        let second: Vec<u64> = (0..8).map(|_| b.next_u64()).collect();
        assert_eq!(first, second);
        assert_ne!(first[0], c.next_u64());
        assert!(first.iter().any(|&x| x != first[0]));
    }

    #[test]
    fn seeded_random_below_is_in_range() {
        let mut rng = Random::seeded(20260614);
        for _ in 0..1000 {
            let value = rng.below(6).unwrap();
            assert!(value < 6);
        }
        assert!(rng.below(0).is_err());
    }

    #[test]
    fn seeded_flag_marks_reproducible() {
        assert!(Random::seeded(1).is_reproducible());
        assert!(!Random::system()
            .map(|r| r.is_reproducible())
            .unwrap_or(true));
    }

    #[cfg(any(windows, unix))]
    #[test]
    fn system_random_source_works() {
        let mut rng = Random::system().expect("系统 CSPRNG 应可用");
        let values: Vec<u64> = (0..16).map(|_| rng.next_u64().unwrap()).collect();
        assert!(values.iter().any(|&v| v != values[0]), "随机数不应恒定");
    }
}
