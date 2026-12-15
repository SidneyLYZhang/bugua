#!/usr/bin/env node
// 卜卦 Web 的单文件服务端：静态资源 + 同源 LLM 代理（BFF）。
//
// 为什么需要它：浏览器直连模型服务商时会遇到两个问题——多数服务商不放
// 开 CORS，且密钥会留在浏览器里。本进程把密钥留在服务端内存，浏览器只
// 发同源请求。纯静态部署（无本进程）时前端会自动降级为直连并明确提示
// 风险差异，见 doc/adr/0006-web-dual-byok-modes.md。
//
// 零第三方依赖：只用 node: 内置模块。

import { createServer } from 'node:http'
import { createReadStream, existsSync, statSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { extname, join, normalize, resolve, sep } from 'node:path'
import { randomBytes } from 'node:crypto'
import { request as httpsRequest } from 'node:https'
import { request as httpRequest } from 'node:http'

const PORT = Number(process.env.PORT || 8080)
const HOST = process.env.HOST || '0.0.0.0'
const STATIC_DIR = resolve(process.env.STATIC_DIR || './dist')
const SERVER_KEY = (process.env.BUGUA_API_KEY || '').trim()
const DEFAULT_ENDPOINT = (process.env.BUGUA_ENDPOINT || 'https://api.openai.com/v1').replace(/\/+$/, '')
const DEFAULT_MODEL = (process.env.BUGUA_MODEL || '').trim()
const MAX_BODY = Number(process.env.BUGUA_MAX_BODY || 256 * 1024)
const UPSTREAM_TIMEOUT = Number(process.env.BUGUA_UPSTREAM_TIMEOUT || 120000)
const SESSION_TTL = 2 * 60 * 60 * 1000
// 生成/思考参数的默认值。浏览器未保存过配置时直接沿用，避免每个用户重复填写。
const DEFAULT_TEMPERATURE = numberEnv('BUGUA_TEMPERATURE', 0, 2, false)
const DEFAULT_TOP_P = numberEnv('BUGUA_TOP_P', 0, 1, false)
const DEFAULT_MAX_TOKENS = numberEnv('BUGUA_MAX_TOKENS', 1, Infinity, true)
const DEFAULT_THINKING = enumEnv('BUGUA_THINKING', ['auto', 'enabled', 'disabled'], 'auto')
const DEFAULT_REASONING_EFFORT = enumEnv('BUGUA_REASONING_EFFORT', ['auto', 'low', 'medium', 'high', 'max'], 'auto')
const DEFAULT_THINKING_WIRE = enumEnv(
  'BUGUA_THINKING_WIRE',
  ['auto', 'thinking', 'reasoning_effort', 'reasoning', 'enable_thinking', 'none'],
  'auto',
)
const DEFAULT_OPTIONS = {
  temperature: DEFAULT_TEMPERATURE,
  topP: DEFAULT_TOP_P,
  maxTokens: DEFAULT_MAX_TOKENS,
  thinking: DEFAULT_THINKING,
  reasoningEffort: DEFAULT_REASONING_EFFORT,
  thinkingWire: DEFAULT_THINKING_WIRE,
}

function numberEnv(name, min, max, integer) {
  const raw = (process.env[name] || '').trim()
  if (!raw) return ''
  const value = Number(raw)
  const valid = Number.isFinite(value) && value >= min && value <= max && (!integer || Number.isInteger(value))
  if (!valid) {
    console.warn(`[config] 忽略不合法的 ${name}=${raw}`)
    return ''
  }
  return raw
}

function enumEnv(name, allowed, fallback) {
  const raw = (process.env[name] || '').trim()
  if (!raw) return fallback
  if (!allowed.includes(raw)) {
    console.warn(`[config] 忽略不合法的 ${name}=${raw}（可选：${allowed.join(' / ')}）`)
    return fallback
  }
  return raw
}

// 这些字段由服务端统一控制，不允许客户端通过 options 覆盖。
const PROTECTED_OPTION_KEYS = new Set(['model', 'messages', 'stream', 'stream_options'])
const UNSAFE_OPTION_KEYS = new Set(['__proto__', 'constructor', 'prototype', 'api_key', 'authorization'])

function normalizeOptions(raw) {
  if (raw === undefined || raw === null) return {}
  if (typeof raw !== 'object' || Array.isArray(raw)) {
    throw Object.assign(new Error('options 须为 JSON 对象'), { status: 400 })
  }
  const entries = Object.entries(raw)
  if (entries.length > 64) throw Object.assign(new Error('options 字段过多'), { status: 400 })
  const out = {}
  for (const [key, value] of entries) {
    if (PROTECTED_OPTION_KEYS.has(key)) {
      throw Object.assign(new Error(`options 不能包含 ${key}（该字段由服务端控制）`), { status: 400 })
    }
    if (UNSAFE_OPTION_KEYS.has(key) || typeof key !== 'string' || !key || key.length > 100) {
      throw Object.assign(new Error('options 含不合法字段名'), { status: 400 })
    }
    if (value === undefined) continue
    out[key] = value
  }
  return out
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.webmanifest': 'application/manifest+json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.avif': 'image/avif',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.txt': 'text/plain; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
}
const COMPRESSIBLE = new Set(['.html', '.js', '.mjs', '.css', '.json', '.svg', '.txt', '.webmanifest'])

// 会话：只存内存，进程重启即失效。绝不以任何形式落盘。
const sessions = new Map()

function newSid() {
  return randomBytes(32).toString('base64url')
}

function parseCookies(header) {
  const out = {}
  if (!header) return out
  for (const part of header.split(';')) {
    const idx = part.indexOf('=')
    if (idx < 0) continue
    out[part.slice(0, idx).trim()] = decodeURIComponent(part.slice(idx + 1).trim())
  }
  return out
}

function getSession(req) {
  const sid = parseCookies(req.headers.cookie)['bugua_sid']
  if (!sid) return null
  const s = sessions.get(sid)
  if (!s) return null
  if (Date.now() - s.created > SESSION_TTL) {
    sessions.delete(sid)
    return null
  }
  return { sid, ...s }
}

function keyOf(session) {
  if (SERVER_KEY) return { key: SERVER_KEY, source: 'env' }
  if (session) return { key: session.key, source: 'session' }
  return { key: '', source: 'none' }
}

/** 日志与错误里只出现脱敏后的密钥。 */
function redact(key) {
  if (!key) return '<none>'
  if (key.length <= 8) return '****'
  return `${key.slice(0, 3)}****${key.slice(-2)}`
}

function sendJson(res, status, payload, extraHeaders = {}) {
  const body = Buffer.from(JSON.stringify(payload), 'utf8')
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': body.length,
    'cache-control': 'no-store',
    ...extraHeaders,
  })
  res.end(body)
}

function readBody(req, limit) {
  return new Promise((resolvePromise, reject) => {
    let size = 0
    let done = false
    const chunks = []
    req.on('data', (chunk) => {
      if (done) return
      size += chunk.length
      if (size > limit) {
        done = true
        // 不要 destroy：拆掉 socket 会让 413 响应发不出去（实测客户端会看到
        // 连接被重置或代理的 502）。停止累积、丢弃剩余数据，让上层正常回 413。
        req.removeAllListeners('data')
        req.on('error', () => {})
        req.resume()
        reject(Object.assign(new Error('请求体过大'), { status: 413 }))
        return
      }
      chunks.push(chunk)
    })
    req.on('end', () => { if (!done) resolvePromise(Buffer.concat(chunks).toString('utf8')) })
    req.on('error', (err) => { if (!done) reject(err) })
  })
}

// 极简令牌桶：同一 IP 每分钟最多 20 次上游请求。
const buckets = new Map()
function allow(ip) {
  const now = Date.now()
  const b = buckets.get(ip) || { tokens: 20, at: now }
  const refill = Math.floor((now - b.at) / 60_000) * 20
  b.tokens = Math.min(20, b.tokens + refill)
  b.at = now
  if (b.tokens <= 0) return false
  b.tokens -= 1
  buckets.set(ip, b)
  return true
}
setInterval(() => {
  const cutoff = Date.now() - SESSION_TTL
  for (const [sid, s] of sessions) if (s.created < cutoff) sessions.delete(sid)
}, 10 * 60_000).unref()

function securityHeaders() {
  return {
    'x-content-type-options': 'nosniff',
    'referrer-policy': 'no-referrer',
    'x-frame-options': 'DENY',
    // 同源页面无需内联脚本；保留 style 内联是因为设计系统用了 CSS 变量。
    'content-security-policy':
      "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    'permissions-policy': 'geolocation=(), microphone=(), camera=()',
  }
}

// ------------------------------------------------------------------ 上游代理

function callUpstream({ endpoint, model, apiKey, messages, options = {} }) {
  return new Promise((resolvePromise, reject) => {
    let url
    try {
      url = new URL(`${endpoint.replace(/\/+$/, '')}/chat/completions`)
    } catch {
      reject(Object.assign(new Error('接口地址不合法'), { status: 400 }))
      return
    }
    if (url.protocol !== 'https:' && url.protocol !== 'http:') {
      reject(Object.assign(new Error('接口地址协议不支持'), { status: 400 }))
      return
    }
    // options 已经过 normalizeOptions：不含 model/messages/stream 等受保护字段。
    const payload = Buffer.from(JSON.stringify({ model, messages, stream: false, ...options }), 'utf8')
    const mod = url.protocol === 'https:' ? httpsRequest : httpRequest
    const req = mod(
      url,
      {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          'content-length': payload.length,
          authorization: `Bearer ${apiKey}`,
          'user-agent': 'bugua-web/1.0',
        },
      },
      (up) => {
        const chunks = []
        up.on('data', (c) => chunks.push(c))
        up.on('end', () => {
          resolvePromise({
            status: up.statusCode || 502,
            contentType: up.headers['content-type'] || 'application/json',
            body: Buffer.concat(chunks),
          })
        })
      },
    )
    req.setTimeout(UPSTREAM_TIMEOUT, () => {
      req.destroy(Object.assign(new Error('上游超时'), { status: 504 }))
    })
    req.on('error', (err) => {
      // 错误信息里不要带出 Authorization。
      reject(Object.assign(new Error(`上游请求失败：${err.code || err.message}`), { status: 502 }))
    })
    req.end(payload)
  })
}

// ------------------------------------------------------------------ 静态文件

function safePath(urlPath) {
  const decoded = decodeURIComponent(urlPath.split('?')[0])
  const normalized = normalize(decoded).replace(/^([/\\])+/, '')
  const absolute = resolve(join(STATIC_DIR, normalized))
  if (absolute !== STATIC_DIR && !absolute.startsWith(STATIC_DIR + sep)) return null
  return absolute
}

function serveFile(req, res, filePath) {
  const stat = statSync(filePath)
  const ext = extname(filePath).toLowerCase()
  const headers = {
    'content-type': MIME[ext] || 'application/octet-stream',
    ...securityHeaders(),
  }
  // 带内容哈希的产物可长期缓存；index.html 必须每次回源。
  headers['cache-control'] = /-[A-Za-z0-9_]{8}\.(js|css)$/.test(filePath)
    ? 'public, max-age=31536000, immutable'
    : ext === '.html'
      ? 'no-cache'
      : 'public, max-age=3600'

  const wantsGzip = COMPRESSIBLE.has(ext) && /\bgzip\b/.test(req.headers['accept-encoding'] || '')
  if (wantsGzip && stat.size > 1024) {
    const chunks = []
    const stream = createReadStream(filePath)
    stream.on('data', (c) => chunks.push(c))
    stream.on('end', () => {
      const body = gzipSync(Buffer.concat(chunks), { level: 6 })
      res.writeHead(200, { ...headers, 'content-encoding': 'gzip', 'content-length': body.length, vary: 'Accept-Encoding' })
      res.end(body)
    })
    stream.on('error', () => {
      res.writeHead(500, headers)
      res.end()
    })
    return
  }

  res.writeHead(200, { ...headers, 'content-length': stat.size })
  if (req.method === 'HEAD') return res.end()
  createReadStream(filePath).pipe(res)
}

// ------------------------------------------------------------------ 路由

const server = createServer(async (req, res) => {
  const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`)
  const path = url.pathname

  try {
    if (path === '/api/health') {
      sendJson(res, 200, {
        ok: true,
        proxy: true,
        serverKey: Boolean(SERVER_KEY),
        sessionKey: Boolean(getSession(req)),
        defaultEndpoint: DEFAULT_ENDPOINT,
        defaultModel: DEFAULT_MODEL,
        defaults: DEFAULT_OPTIONS,
      }, securityHeaders())
      return
    }

    if (path === '/api/session') {
      if (req.method === 'POST') {
        if (SERVER_KEY) {
          sendJson(res, 409, { error: '服务端已配置密钥（BUGUA_API_KEY），无需再提交' })
          return
        }
        const raw = await readBody(req, MAX_BODY)
        let body
        try {
          body = JSON.parse(raw || '{}')
        } catch {
          sendJson(res, 400, { error: '请求体不是合法 JSON' })
          return
        }
        const key = String(body.api_key || '').trim()
        if (!key || /[\u0000-\u001f\u007f]/.test(key)) {
          sendJson(res, 400, { error: '密钥为空或含控制字符' })
          return
        }
        const sid = newSid()
        sessions.set(sid, { key, created: Date.now() })
        console.log(`[session] 已登记临时密钥 ${redact(key)}`)
        sendJson(res, 200, { ok: true }, {
          'set-cookie': `bugua_sid=${sid}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${SESSION_TTL / 1000}`,
        })
        return
      }
      if (req.method === 'DELETE') {
        const s = getSession(req)
        if (s) sessions.delete(s.sid)
        sendJson(res, 200, { ok: true }, {
          'set-cookie': 'bugua_sid=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0',
        })
        return
      }
      sendJson(res, 405, { error: '不支持的方法' })
      return
    }

    if (path === '/api/llm') {
      if (req.method !== 'POST') {
        sendJson(res, 405, { error: '不支持的方法' })
        return
      }
      const ip = req.socket.remoteAddress || 'unknown'
      if (!allow(ip)) {
        sendJson(res, 429, { error: '请求过于频繁，请稍后再试' })
        return
      }
      const session = getSession(req)
      const { key } = keyOf(session)
      if (!key) {
        sendJson(res, 401, {
          error: '服务端未配置密钥。可设置 BUGUA_API_KEY 环境变量后重启，或在页面中提交密钥（仅存本进程内存）。',
        })
        return
      }
      const raw = await readBody(req, MAX_BODY)
      let body
      try {
        body = JSON.parse(raw || '{}')
      } catch {
        sendJson(res, 400, { error: '请求体不是合法 JSON' })
        return
      }
      const model = String(body.model || DEFAULT_MODEL).trim()
      const endpoint = String(body.endpoint || DEFAULT_ENDPOINT).trim().replace(/\/+$/, '')
      const messages = body.messages
      if (!model) {
        sendJson(res, 400, { error: '缺少 model' })
        return
      }
      if (!Array.isArray(messages) || messages.length === 0) {
        sendJson(res, 400, { error: '缺少 messages' })
        return
      }
      for (const m of messages) {
        if (!m || typeof m.content !== 'string' || typeof m.role !== 'string') {
          sendJson(res, 400, { error: 'messages 结构不合法' })
          return
        }
      }
      const options = normalizeOptions(body.options)
      console.log(`[llm] ${req.method} model=${model} key=${redact(key)} msgs=${messages.length} options=${Object.keys(options).join(',') || '-'}`)
      const up = await callUpstream({ endpoint, model, apiKey: key, messages, options })
      res.writeHead(up.status === 200 ? 200 : up.status, {
        'content-type': up.contentType,
        'content-length': up.body.length,
        'cache-control': 'no-store',
        ...securityHeaders(),
      })
      res.end(up.body)
      return
    }

    if (path.startsWith('/api/')) {
      sendJson(res, 404, { error: '未知接口' })
      return
    }

    if (req.method !== 'GET' && req.method !== 'HEAD') {
      res.writeHead(405, securityHeaders())
      res.end()
      return
    }

    const target = safePath(path)
    if (target && existsSync(target) && statSync(target).isFile()) {
      serveFile(req, res, target)
      return
    }
    // SPA 回退：非静态资源的路径一律交给 index.html（HashRouter 之外的保护）。
    const index = join(STATIC_DIR, 'index.html')
    if (existsSync(index)) {
      serveFile(req, res, index)
      return
    }
    res.writeHead(503, { ...securityHeaders(), 'content-type': 'text/plain; charset=utf-8' })
    res.end('静态资源未就绪：请先运行 npm run build，或设置 STATIC_DIR。')
  } catch (err) {
    const status = err && err.status ? err.status : 500
    if (status >= 500) console.error('[error]', err && err.message ? err.message : err)
    if (!res.headersSent) sendJson(res, status, { error: err && err.message ? err.message : '内部错误' })
    else res.end()
  }
})

server.listen(PORT, HOST, () => {
  const keyState = SERVER_KEY ? `服务端密钥 ${redact(SERVER_KEY)}（来自 BUGUA_API_KEY）` : '未设服务端密钥，需在页面提交或设置 BUGUA_API_KEY'
  console.log(`卜卦 Web 已启动 http://${HOST}:${PORT}`)
  console.log(`  静态目录：${STATIC_DIR}`)
  console.log(`  默认接口：${DEFAULT_ENDPOINT}${DEFAULT_MODEL ? `  默认模型：${DEFAULT_MODEL}` : ''}`)
  console.log(`  密钥状态：${keyState}`)
  console.log('  密钥只存本进程内存，不落盘、不入日志。')
})

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    console.log(`\n收到 ${sig}，正在关闭……`)
    server.close(() => process.exit(0))
    setTimeout(() => process.exit(0), 3000).unref()
  })
}
