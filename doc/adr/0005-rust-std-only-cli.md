# CLI 用 Rust 且不依赖任何第三方 crate

CLI 的硬指标是「一个文件、体积尽可能小」。实测本机 `crates.io` 不可达（schannel 报 `SEC_E_NO_CREDENTIALS`），`rustup target add` 也无法添加 linux/macOS target，本地只有 `x86_64-pc-windows-msvc` 一个 target。故决定：CLI 以 Rust 仅用 `std` 实现——参数解析、紧凑数据格式解析、OS 随机数（Unix 读 `/dev/urandom`，Windows 经 FFI 调 `BCryptGenRandom`）全部自写；数据以构建期生成的紧凑格式用 `include_bytes!` 嵌入；linux/macOS 产物交由 GitHub Actions 矩阵构建。

## Consequences

- 没有 `serde`/`clap`/`flate2`，因此不使用 JSON 作为内嵌格式，改用免依赖的定长/分隔式紧凑编码换体积。
- 本地只能验证 Windows 产物；linux/macOS 的正确性依赖 CI 与纯 `std` 的可移植写法，发布前必须由 CI 跑一遍冒烟用例。
- 若将来确实需要 crate，唯一可行通道是用 Node 拉取 `.crate` 后 vendor（实测 `static.crates.io` 经 Node 可达），但这会牺牲「零依赖」带来的体积与可审计优势。
