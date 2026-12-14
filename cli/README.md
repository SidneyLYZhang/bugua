# bugua CLI

零第三方依赖的《周易》六十四卦命令行工具，仅用 Rust 标准库实现。数据在编译期
由 `include_str!` 嵌入 `data/core.txt` 与 `data/extras.txt`。

## 构建

```powershell
cargo build --release
.\target\release\bugua.exe list
```

`Cargo.toml` 的 `[dependencies]` 为空；参数解析、数据解析、JSON 生成与解析、
随机数、终端排版均为自写代码。

## 命令

```text
bugua list
bugua gua <卦名|序号|卦符> [--all-sections]
bugua read <6位爻值> [--from-top] [--question <文本>]
bugua cast [--coin|--yarrow] [--seed <u64>] [--question <文本>]
bugua interpret <6位爻值> [--question <文本>] [--provider <名称>] [--model <名称>]
               [--endpoint <URL>] [--api-key <密钥>|--key-stdin] [--print-request]
```

公共选项：`--json`、`--no-color`、`--ascii`、`--question`。`--no-color`、
`NO_COLOR`、`TERM=dumb` 以及「stdout 不是终端」都会关闭 ANSI 转义。

爻值：6 老阴（动）、7 少阳（静）、8 少阴（静）、9 老阳（动）。输入默认自初爻
至上爻；`--from-top` 表示按自上而下输入。主读文本依朱熹《易学启蒙》七条确定。

## LLM 解读配置

优先级：命令行参数 > 环境变量 > `~/.config/bugua/config.toml` > 内置默认。

```toml
provider = "deepseek"
endpoint = "https://api.deepseek.com/v1"
model = "deepseek-chat"
api_key = "sk-..."
```

环境变量：`BUGUA_PROVIDER`、`BUGUA_ENDPOINT`、`BUGUA_MODEL`、`BUGUA_API_KEY`。
`model` 必填；`api_key` 在真正发送时必填。`--print-request` 可在没有密钥、没有
curl 的情况下审计请求体，Authorization 头显示为脱敏值。

安全约定：

- 密钥绝不写入日志或错误信息；必须显示时脱敏为 `sk-****xy`。
- 优先用 `--key-stdin` 或 `BUGUA_API_KEY`，避免密钥进入 shell 历史。
- 使用磁盘上的配置文件时会提示权限风险；建议 `chmod 600`（Unix）或收紧
  `icacls` 权限（Windows）。
- `interpret` 经系统 `curl` 发送，参数以数组传给 `Command`，不拼 shell 字符串；
  请求体从 stdin 喂入。

## 退出码

0 成功；1 内部错误；2 参数或输入错误；3 未找到 curl；4 网络或 HTTP 错误；
5 响应解析失败。

## 测试

```powershell
cargo test
```

覆盖：七条主读分支、64 卦全量往返、输入校验、揲蓍 1000 次统计、数据解析、
JSON 转义/解析、脱敏、配置优先级、`--print-request`（不发网络请求）。
