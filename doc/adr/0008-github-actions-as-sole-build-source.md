# GitHub Actions 是唯一的多平台构建来源

本机只能产出 `x86_64-pc-windows-msvc` 的 Rust 二进制（已安装 target 仅此一个，`rustup target add` 失败），也没有 Docker 与可用的 Go 模块构建。若声称支持 linux/macOS，就必须由能联网的环境产出并验证。故决定：Linux/macOS 的 CLI 二进制、Docker 镜像、GitHub Pages 静态站全部由 GitHub Actions 构建与发布；本地只负责 Windows 产物的快速验证与单元测试。

## Consequences

- 发布物一律带校验和；任何「本地能编过」都不构成跨平台正确的证据，CI 必须跑一遍冒烟用例（`bugua read 789867` 的固定输出断言）。
- 因为无法本地验证 Linux/macOS，跨平台代码必须严格留在 `std` 之内，且路径、终端宽度、随机数、HOME 目录四处要按平台分支实现并各写测试。
- Pages 站点使用纯静态模式（浏览器直连模型服务商），正好作为 ADR 0006 第二条通路的真实演练。
- Docker 镜像不做本地构建验证；镜像体积与启动可用性由 CI 断言，发布前以 CI 产物为准。
