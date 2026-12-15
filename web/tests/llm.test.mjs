// LLM 请求适配的回归测试。运行：cd web && npm test
//
// 用本地模拟上游复现 Kimi 等厂商的参数约束，不需要真实密钥，也不访问外网。
import test from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import {
  adaptOptionsToError,
  buildUpstreamBody,
  capabilitySummary,
  defaultLlmConfig,
  detectCapabilities,
  parseChatResponse,
  planChatRequest,
  requestChatCompletion,
  validateLlmConfig,
} from '../src/lib/llm.ts'

async function createMockUpstream(handler) {
  const requests = []
  const server = createServer((req, res) => {
    const chunks = []
    req.on('data', (chunk) => chunks.push(chunk))
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8')
      let body = null
      try { body = JSON.parse(raw || '{}') } catch { /* 测试里允许空体 */ }
      requests.push({ url: req.url, headers: req.headers, body })
      const result = handler(body, req)
      res.writeHead(result.status || 200, { 'content-type': 'application/json; charset=utf-8' })
      res.end(JSON.stringify(result.json))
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

/** 复刻 Kimi 公开接口的约束：temperature 只能为 1。 */
function kimiConstraint(body) {
  if (body?.temperature !== undefined && body.temperature !== 1) {
    return {
      status: 400,
      json: { error: { message: 'invalid temperature: only 1 is allowed for this model', type: 'invalid_request_error' } },
    }
  }
  return {
    status: 200,
    json: {
      choices: [{
        message: {
          role: 'assistant',
          content: '解读正文',
          reasoning_content: '先看卦辞，再看动爻。',
        },
      }],
    },
  }
}

function configFor(endpoint, overrides = {}) {
  return defaultLlmConfig({ endpoint, model: 'kimi-k2.5', ...overrides })
}

// ---------------------------------------------------------------- 回归：原始故障

test('Kimi 模型在默认配置下不会因温度参数被拒', async () => {
  const upstream = await createMockUpstream(kimiConstraint)
  try {
    const result = await requestChatCompletion({
      mode: 'direct',
      config: configFor(upstream.endpoint),
      apiKey: 'sk-test',
      messages: [{ role: 'user', content: '请解读' }],
    })
    assert.equal(result.content, '解读正文')
    assert.equal(result.reasoning, '先看卦辞，再看动爻。')
    assert.equal(upstream.requests[0].body.temperature, undefined)
    assert.equal(upstream.requests[0].body.stream, false)
  } finally {
    await upstream.close()
  }
})

test('已知固定采样模型会省略 temperature 并给出提示', () => {
  const plan = planChatRequest(
    configFor('https://api.moonshot.cn/v1', { temperature: '0.3' }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal('temperature' in plan.options, false)
  assert.ok(plan.adjustments.some((line) => line.includes('temperature')))
  assert.equal(plan.capabilities.thinkingWire, 'thinking')
})

// ---------------------------------------------------------------- 模型能力适配

test('Kimi K3 使用 reasoning_effort，不发送 thinking 与温度参数', () => {
  const plan = planChatRequest(
    configFor('https://api.moonshot.cn/v1', {
      model: 'kimi-k3.1-pro',
      temperature: '0.3',
      topP: '0.9',
      thinking: 'enabled',
      reasoningEffort: 'max',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.deepEqual(plan.options.reasoning_effort, 'max')
  assert.equal('thinking' in plan.options, false)
  assert.equal('temperature' in plan.options, false)
  assert.equal('top_p' in plan.options, false)
  assert.ok(plan.capabilities.thinkingAlwaysOn)
  assert.ok(capabilitySummary(plan.capabilities).some((line) => line.includes('reasoning_effort')))
})

test('Kimi K3 选择关闭思考时给出无法关闭的提示', () => {
  const plan = planChatRequest(
    configFor('https://api.moonshot.cn/v1', { model: 'kimi-k3', thinking: 'disabled' }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal('thinking' in plan.options, false)
  assert.equal('reasoning_effort' in plan.options, false)
  assert.ok(plan.adjustments.some((line) => line.includes('始终开启思考')))
})

test('Kimi K2.6 的思考开关与不支持的思考强度', () => {
  const plan = planChatRequest(
    configFor('https://api.moonshot.cn/v1', {
      model: 'kimi-k2.6',
      thinking: 'disabled',
      reasoningEffort: 'high',
      temperature: '0.2',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.deepEqual(plan.options.thinking, { type: 'disabled' })
  assert.equal('temperature' in plan.options, false)
  assert.equal('reasoning_effort' in plan.options, false)
  assert.ok(plan.adjustments.some((line) => line.includes('思考强度')))
})

test('DeepSeek 思考开启时省略温度，关闭后恢复温度并发送 thinking', () => {
  const on = planChatRequest(
    configFor('https://api.deepseek.com/v1', {
      model: 'deepseek-flash',
      temperature: '0.7',
      reasoningEffort: 'medium',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal('temperature' in on.options, false)
  assert.equal(on.options.reasoning_effort, 'high')
  assert.equal('thinking' in on.options, false)

  const off = planChatRequest(
    configFor('https://api.deepseek.com/v1', {
      model: 'deepseek-flash',
      temperature: '0.7',
      thinking: 'disabled',
      topP: '0.8',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal(off.options.temperature, 0.7)
  assert.equal(off.options.top_p, 0.8)
  assert.deepEqual(off.options.thinking, { type: 'disabled' })
})

test('OpenAI 推理模型使用 max_completion_tokens 且关闭思考的规则不同', () => {
  const o3 = planChatRequest(
    configFor('https://api.openai.com/v1', {
      model: 'o3-mini',
      temperature: '0.3',
      maxTokens: '1024',
      reasoningEffort: 'high',
      thinking: 'disabled',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal(o3.options.max_completion_tokens, 1024)
  assert.equal('max_tokens' in o3.options, false)
  assert.equal('temperature' in o3.options, false)
  assert.equal(o3.options.reasoning_effort, 'high')
  assert.ok(o3.adjustments.some((line) => line.includes('始终开启思考')))

  const gpt5 = planChatRequest(
    configFor('https://api.openai.com/v1', {
      model: 'gpt-5',
      thinking: 'disabled',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal(gpt5.options.reasoning_effort, 'none')
})

test('OpenRouter 使用统一 reasoning 参数', () => {
  const kimi = planChatRequest(
    configFor('https://openrouter.ai/api/v1', {
      model: 'moonshotai/kimi-k2.6',
      thinking: 'disabled',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.deepEqual(kimi.options.reasoning, { enabled: false })
  assert.equal(kimi.capabilities.thinkingWire, 'reasoning')
  assert.equal('thinking' in kimi.options, false)
  assert.equal('temperature' in kimi.options, false)

  const unknown = planChatRequest(
    configFor('https://openrouter.ai/api/v1', {
      model: 'vendor/some-model',
      thinking: 'enabled',
      reasoningEffort: 'high',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.deepEqual(unknown.options.reasoning, { enabled: true, effort: 'high' })
})

test('Qwen 思考模型使用 enable_thinking', () => {
  const plan = planChatRequest(
    configFor('https://dashscope.aliyuncs.com/compatible-mode/v1', {
      model: 'qwen3-235b-a22b',
      thinking: 'disabled',
      temperature: '0.6',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal(plan.options.enable_thinking, false)
  assert.equal(plan.options.temperature, 0.6)
})

test('未识别模型默认不发送温度，支持自定义 JSON 参数', () => {
  const plan = planChatRequest(
    configFor('https://llm.example.com/v1', {
      model: 'my-model',
      extraBody: '{"enable_thinking": true, "vendor_flag": 1}',
    }),
    [{ role: 'user', content: '请解读' }],
  )
  assert.equal('temperature' in plan.options, false)
  assert.equal(plan.options.enable_thinking, true)
  assert.equal(plan.options.vendor_flag, 1)
})

test('自定义参数不能覆盖受保护字段，非法配置会被拒绝', () => {
  const config = configFor('https://llm.example.com/v1', { extraBody: '{"model":"evil"}' })
  assert.match(validateLlmConfig(config), /model/)
  assert.throws(
    () => planChatRequest(configFor('https://llm.example.com/v1', { temperature: '3' }), []),
    /temperature/,
  )
})

test('配置数值校验', () => {
  assert.match(validateLlmConfig(configFor('https://api.moonshot.cn/v1', { temperature: 'abc' })), /temperature/)
  assert.match(validateLlmConfig(configFor('https://api.moonshot.cn/v1', { topP: '2' })), /Top P/)
  assert.match(validateLlmConfig(configFor('https://api.moonshot.cn/v1', { maxTokens: '1.5' })), /整数/)
  assert.equal(validateLlmConfig(configFor('https://api.moonshot.cn/v1')), '')
})

// ---------------------------------------------------------------- 被拒后的重试

test('未知模型被拒 temperature 后自动重试成功', async () => {
  const upstream = await createMockUpstream(kimiConstraint)
  try {
    const result = await requestChatCompletion({
      mode: 'direct',
      config: configFor(upstream.endpoint, {
        model: 'vendor/unknown-model',
        temperature: '0.3',
      }),
      apiKey: 'sk-test',
      messages: [{ role: 'user', content: '请解读' }],
    })
    assert.equal(result.content, '解读正文')
    assert.equal(result.attempts, 2)
    assert.equal(upstream.requests.length, 2)
    assert.equal(upstream.requests[0].body.temperature, 0.3)
    assert.equal(upstream.requests[1].body.temperature, undefined)
    assert.ok(result.adjustments.some((line) => line.includes('temperature')))
  } finally {
    await upstream.close()
  }
})

test('adaptOptionsToError 只针对被拒参数做定向调整', () => {
  const base = { temperature: 0.3, top_p: 0.9, max_tokens: 512, thinking: { type: 'enabled' } }
  assert.equal(adaptOptionsToError({ ...base }, 'invalid temperature: only 1 is allowed for this model').options.temperature, undefined)
  assert.equal(adaptOptionsToError({ ...base }, 'Unsupported parameter: max_tokens').options.max_completion_tokens, 512)
  assert.equal(adaptOptionsToError({ ...base }, 'thinking is not supported for this model').options.thinking, undefined)
  assert.equal(adaptOptionsToError({ ...base }, 'invalid model name'), null)
  assert.equal(adaptOptionsToError({}, 'invalid temperature'), null)
})

// ---------------------------------------------------------------- 响应解析

test('响应解析兼容 reasoning_content、reasoning 与内联 think 标签', () => {
  const deepseek = parseChatResponse({
    choices: [{ message: { content: '正文', reasoning_content: '思考A' } }],
  })
  assert.deepEqual(deepseek, { content: '正文', reasoning: '思考A' })

  const openrouter = parseChatResponse({
    choices: [{ message: { content: [{ type: 'text', text: '正文B' }], reasoning: '思考B' } }],
  })
  assert.deepEqual(openrouter, { content: '正文B', reasoning: '思考B' })

  const inline = parseChatResponse({
    choices: [{ message: { content: '<think>先想一下</think>最终正文' } }],
  })
  assert.deepEqual(inline, { content: '最终正文', reasoning: '先想一下' })
})

test('buildUpstreamBody 不包含受保护字段以外的意外覆盖', () => {
  const plan = planChatRequest(configFor('https://api.moonshot.cn/v1', { maxTokens: '256' }), [])
  assert.deepEqual(buildUpstreamBody(plan), {
    model: 'kimi-k2.5',
    messages: [],
    stream: false,
    max_tokens: 256,
  })
})

test('能力识别：服务商与模型族', () => {
  assert.equal(detectCapabilities('https://api.moonshot.cn/v1', 'kimi-k3.1-pro').family, 'kimi-k3')
  assert.equal(detectCapabilities('https://openrouter.ai/api/v1', 'openai/o3').provider, 'openrouter')
  assert.equal(detectCapabilities('https://api.deepseek.com/v1', 'deepseek-reasoner').thinkingAlwaysOn, true)
})
