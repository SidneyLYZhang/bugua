// 服务端代理的接口测试。运行：node --test server/server.test.mjs
//
// 启动真实的 server.mjs，再用本地模拟上游确认 options 被正确转发、受保护字段被拒绝。
import test from 'node:test'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createServer } from 'node:http'
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer as createNetServer } from 'node:net'

const here = dirname(fileURLToPath(import.meta.url))

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = createNetServer()
    probe.on('error', reject)
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address()
      probe.close(() => resolve(port))
    })
  })
}

async function startUpstream() {
  const requests = []
  const server = createServer((req, res) => {
    const chunks = []
    req.on('data', (chunk) => chunks.push(chunk))
    req.on('end', () => {
      let body = null
      try { body = JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}') } catch { /* 允许空体 */ }
      requests.push({ url: req.url, headers: req.headers, body })
      res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' })
      res.end(JSON.stringify({ choices: [{ message: { role: 'assistant', content: '假上游正文' } }] }))
    })
  })
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const { port } = server.address()
  return {
    endpoint: `http://127.0.0.1:${port}/v1`,
    requests,
    close: () => new Promise((resolve) => server.close(resolve)),
  }
}

async function startProxy(env) {
  const port = await freePort()
  const staticDir = mkdtempSync(join(tmpdir(), 'bugua-proxy-test-'))
  writeFileSync(join(staticDir, 'index.html'), '<!doctype html><title>ok</title>')
  const child = spawn(process.execPath, [join(here, 'server.mjs')], {
    env: {
      ...process.env,
      HOST: '127.0.0.1',
      PORT: String(port),
      STATIC_DIR: staticDir,
      BUGUA_API_KEY: 'sk-test',
      ...env,
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let logs = ''
  child.stdout.on('data', (chunk) => { logs += chunk })
  child.stderr.on('data', (chunk) => { logs += chunk })
  const baseUrl = `http://127.0.0.1:${port}`
  const deadline = Date.now() + 5000
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`代理提前退出：${logs}`)
    try {
      const response = await fetch(`${baseUrl}/api/health`)
      if (response.ok) break
    } catch { /* 还没监听 */ }
    await new Promise((resolve) => setTimeout(resolve, 50))
  }
  return {
    baseUrl,
    logs: () => logs,
    async stop() {
      await new Promise((resolve) => {
        const timer = setTimeout(() => {
          child.kill('SIGKILL')
          resolve()
        }, 2000)
        timer.unref()
        child.once('exit', () => {
          clearTimeout(timer)
          resolve()
        })
        child.kill()
      })
      rmSync(staticDir, { recursive: true, force: true })
    },
  }
}

test('代理转发 LLM options、拒绝受保护字段并暴露默认配置', async () => {
  const upstream = await startUpstream()
  const proxy = await startProxy({
    BUGUA_ENDPOINT: upstream.endpoint,
    BUGUA_TEMPERATURE: '0.2',
    BUGUA_TOP_P: '0.9',
    BUGUA_MAX_TOKENS: '512',
    BUGUA_THINKING: 'enabled',
    BUGUA_REASONING_EFFORT: 'high',
    BUGUA_THINKING_WIRE: 'reasoning_effort',
  })
  try {
    const health = await (await fetch(`${proxy.baseUrl}/api/health`)).json()
    assert.deepEqual(health.defaults, {
      temperature: '0.2',
      topP: '0.9',
      maxTokens: '512',
      thinking: 'enabled',
      reasoningEffort: 'high',
      thinkingWire: 'reasoning_effort',
    })

    const options = {
      reasoning_effort: 'high',
      max_tokens: 512,
      thinking: { type: 'disabled' },
      custom_nested: { flag: true },
    }
    const response = await fetch(`${proxy.baseUrl}/api/llm`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        model: 'kimi-k3',
        messages: [{ role: 'user', content: '请解读' }],
        options,
      }),
    })
    assert.equal(response.status, 200, proxy.logs())
    const data = await response.json()
    assert.equal(data.choices[0].message.content, '假上游正文')
    assert.equal(upstream.requests.length, 1)
    assert.deepEqual(upstream.requests[0].body, {
      model: 'kimi-k3',
      messages: [{ role: 'user', content: '请解读' }],
      stream: false,
      ...options,
    })
    assert.equal(upstream.requests[0].headers.authorization, 'Bearer sk-test')

    const protectedResponse = await fetch(`${proxy.baseUrl}/api/llm`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        model: 'kimi-k3',
        messages: [{ role: 'user', content: '请解读' }],
        options: { model: 'evil', stream: true },
      }),
    })
    assert.equal(protectedResponse.status, 400)
    const protectedError = await protectedResponse.json()
    assert.match(protectedError.error, /model/)
    assert.equal(upstream.requests.length, 1)

    const badOptions = await fetch(`${proxy.baseUrl}/api/llm`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        model: 'kimi-k3',
        messages: [{ role: 'user', content: '请解读' }],
        options: 'not-an-object',
      }),
    })
    assert.equal(badOptions.status, 400)
  } finally {
    await proxy.stop()
    await upstream.close()
  }
})
