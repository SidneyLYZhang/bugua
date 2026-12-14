//! 《周易》六十四卦命令行工具（仅用 Rust 标准库）。
//!
//! 本 crate 不依赖任何第三方库：参数解析、数据解析、JSON 生成与解析、
//! 密码学随机数、HTTP 请求（经系统 curl）与终端排版全部自行实现。

pub mod args;
pub mod cast;
pub mod cli;
pub mod data;
pub mod error;
pub mod extras;
pub mod interpret;
pub mod json;
pub mod reading;
pub mod render;
pub mod rng;

pub use cli::{execute, Env, Output};
pub use error::{Error, ErrorKind};
