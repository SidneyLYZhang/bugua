# 部署：一条命令起站

两种部署方式，同一套前端产物。差别只在 **API Key 走哪条通路**，而这个差别会直接显示在页面上，不会藏起来。

## 方式一：Docker（推荐，同源代理）

```bash
# 1. 取仓库
git clone https://github.com/SidneyLYZhang/bugua.git
cd bugua

# 2. 配置密钥（可选；不配则每次在页面里填，只存服务端内存）
cp .env.example .env
#   编辑 .env，填入 BUGUA_API_KEY 与 BUGUA_MODEL

# 3. 起站
docker compose up -d
```

打开 <http://localhost:8080>。

镜像里包含：静态资源 + 一个**零第三方依赖**的 Node 服务端（`server/server.mjs`），它负责静态托管、gzip、安全响应头，以及同源转发 `/api/llm`。

`docker compose down` 停站。镜像无状态、文件系统只读、以非 root 运行。

### 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `BUGUA_API_KEY` | 空 | 服务端密钥。设置后浏览器完全接触不到密钥，页面上连输入框都不出现 |
| `BUGUA_MODEL` | 空 | 默认模型名；未设置时页面上必须填 |
| `BUGUA_ENDPOINT` | `https://api.openai.com/v1` | 兼容 OpenAI Chat Completions 的接口根地址 |
| `PORT` / `HOST` | `8080` / `0.0.0.0` | 监听地址 |
| `BUGUA_MAX_BODY` | `262144` | 单次请求体上限（字节） |
| `BUGUA_UPSTREAM_TIMEOUT` | `120000` | 上游超时（毫秒） |

### 密钥边界（重要）

- **服务端密钥**（`BUGUA_API_KEY`）：只存在容器进程的环境与内存里，永远不下发到浏览器。适合自己部署、多设备共用的场景。
- **页面提交的密钥**：经 `/api/session` 交给服务端，存进程内存，以 `HttpOnly; SameSite=Strict` 会话 Cookie 索引，两小时过期，进程重启即失效。**不落盘、不进日志**，日志里只出现 `sk-****yz` 这样的脱敏形式。
- 本项目**不做**多设备同步、云端托管、跨机传输密钥，因此不需要非对称密码学，也不存在「先存后解」的长期密钥风险。理由见 `doc/adr/0004-symmetric-only-key-model.md`。

## 方式二：纯静态（零后端）

```bash
cd web
npm ci
npm run build
# 把 web/dist/ 整个目录交给任意静态托管（GitHub Pages、Nginx、OSS…）
```

此模式下页面会检测到没有 `/api/health`，自动切换为**浏览器直连**：密钥只留在页面内存，请求直接从浏览器发给你填的服务商。**代价**是若服务商不允许 CORS 就会失败，且密钥暴露在浏览器上下文里——页面会明确写出这一点。

## 自己构建镜像

```bash
docker build -t bugua-web .
docker run --rm -p 8080:8080 -e BUGUA_API_KEY=sk-xxx -e BUGUA_MODEL=gpt-4o-mini bugua-web
```

多阶段构建：`node:22-alpine` 里 `npm ci && npm run build`，运行阶段只带 `dist/` 与 `server.mjs`。

## 健康检查

```bash
curl -s http://localhost:8080/api/health
# {"ok":true,"proxy":true,"serverKey":true,"sessionKey":false,"defaultEndpoint":"…","defaultModel":"…"}
```

`proxy` 为 `true` 表示同源代理可用；`serverKey` 表示服务端已配置密钥。

## 本地开发

```bash
cd web && npm ci && npm run dev     # 前端热更新，端口 3000
node server/server.mjs              # 另开一个终端跑代理，端口 8080
```

开发时前端在 3000、代理在 8080，两者不同源，`/api/health` 探测会失败并退回直连模式。若要联调代理，先 `npm run build`，再让 `server.mjs` 托管 `web/dist`（`STATIC_DIR` 默认 `./dist`）。
