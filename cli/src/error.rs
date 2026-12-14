//! 统一错误类型与退出码。
//!
//! 退出码约定：
//! * 0 成功；
//! * 1 内部错误（内嵌数据损坏等）；
//! * 2 参数或输入错误；
//! * 3 找不到 curl；
//! * 4 网络或 HTTP 错误；
//! * 5 响应解析失败。

use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ErrorKind {
    Internal,
    Usage,
    MissingCurl,
    Network,
    ResponseParse,
}

impl ErrorKind {
    pub fn exit_code(self) -> i32 {
        match self {
            ErrorKind::Internal => 1,
            ErrorKind::Usage => 2,
            ErrorKind::MissingCurl => 3,
            ErrorKind::Network => 4,
            ErrorKind::ResponseParse => 5,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Error {
    pub kind: ErrorKind,
    pub message: String,
}

impl Error {
    pub fn new(kind: ErrorKind, message: impl Into<String>) -> Self {
        Error {
            kind,
            message: message.into(),
        }
    }

    pub fn internal(message: impl Into<String>) -> Self {
        Error::new(ErrorKind::Internal, message)
    }

    pub fn usage(message: impl Into<String>) -> Self {
        Error::new(ErrorKind::Usage, message)
    }

    pub fn missing_curl() -> Self {
        Error::new(
            ErrorKind::MissingCurl,
            "未找到 curl。可用 --print-request 打印请求体后自行投递，或安装 curl。",
        )
    }

    pub fn network(message: impl Into<String>) -> Self {
        Error::new(ErrorKind::Network, message)
    }

    pub fn response_parse(message: impl Into<String>) -> Self {
        Error::new(ErrorKind::ResponseParse, message)
    }

    pub fn exit_code(&self) -> i32 {
        self.kind.exit_code()
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for Error {}
