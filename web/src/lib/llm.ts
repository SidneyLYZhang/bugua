// LLM 请求构造、模型能力适配、重试与响应解析。
//
// 设计要点：
// 1. 默认不发送 temperature：不同服务商的默认值与限制不同，留空最安全。
// 2. 已知模型按能力适配：Kimi K2.x/K3 与 OpenAI 推理模型固定采样参数，
//    DeepSeek/Kimi 用 thinking 或 reasoning_effort，OpenRouter 用统一 reasoning。
// 3. 未知模型仍可能因参数被拒：收到明确的参数错误时，移除/改写该参数重试一次。
// 4. 这里不依赖 React，可直接用 `node --test` 在模拟上游上验证。

export type ThinkingMode = 'auto' | 'enabled' | 'disabled'
export type ReasoningEffort = 'auto' | 'low' | 'medium' | 'high' | 'max'
export type ThinkingWire = 'auto' | 'thinking' | 'reasoning_effort' | 'reasoning' | 'enable_thinking' | 'none'
export type Provider = 'moonshot' | 'deepseek' | 'openai' | 'openrouter' | 'custom'
export type SamplingPolicy = 'free' | 'fixed' | 'fixed-when-thinking'
export type EffortLevel = 'low' | 'medium' | 'high' | 'max'
export type MaxTokensParam = 'max_tokens' | 'max_completion_tokens'

export interface LlmOptions {
  temperature: string
  topP: string
  maxTokens: string
  thinking: ThinkingMode
  reasoningEffort: ReasoningEffort
  thinkingWire: ThinkingWire
  extraBody: string
}

export interface LlmConfig extends LlmOptions {
  endpoint: string
  model: string
}

export const LLM_OPTION_DEFAULTS: LlmOptions = {
  temperature: '',
  topP: '',
  maxTokens: '',
  thinking: 'auto',
  reasoningEffort: 'auto',
  thinkingWire: 'auto',
  extraBody: '',
}

const THINKING_MODES: readonly ThinkingMode[] = ['auto', 'enabled', 'disabled']
const REASONING_EFFORTS: readonly ReasoningEffort[] = ['auto', 'low', 'medium', 'high', 'max']
const THINKING_WIRES: readonly ThinkingWire[] = ['auto', 'thinking', 'reasoning_effort', 'reasoning', 'enable_thinking', 'none']
const PROTECTED_EXTRA_KEYS = new Set(['model', 'messages', 'stream', 'stream_options', 'api_key', 'authorization', '__proto__', 'constructor', 'prototype'])

type EffortMap = Partial<Record<EffortLevel, string>>

const EFFORT_IDENTITY: Record<EffortLevel, string> = { low: 'low', medium: 'medium', high: 'high', max: 'max' }
const EFFORT_HIGH_MAX: Record<EffortLevel, string> = { low: 'low', medium: 'high', high: 'high', max: 'max' }
const EFFORT_OPENAI: Record<EffortLevel, string> = { low: 'low', medium: 'medium', high: 'high', max: 'high' }

export function defaultLlmConfig(partial: Partial<LlmConfig> = {}): LlmConfig {
  return {
    endpoint: partial.endpoint ?? '',
    model: partial.model ?? '',
    temperature: partial.temperature ?? LLM_OPTION_DEFAULTS.temperature,
    topP: partial.topP ?? LLM_OPTION_DEFAULTS.topP,
    maxTokens: partial.maxTokens ?? LLM_OPTION_DEFAULTS.maxTokens,
    thinking: partial.thinking ?? LLM_OPTION_DEFAULTS.thinking,
    reasoningEffort: partial.reasoningEffort ?? LLM_OPTION_DEFAULTS.reasoningEffort,
    thinkingWire: partial.thinkingWire ?? LLM_OPTION_DEFAULTS.thinkingWire,
    extraBody: partial.extraBody ?? LLM_OPTION_DEFAULTS.extraBody,
  }
}

function asString(value: unknown): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number' && Number.isFinite(value)) return String(value)
  return ''
}

function asEnum<T extends string>(value: unknown, allowed: readonly T[], fallback: T): T {
  return typeof value === 'string' && (allowed as readonly string[]).includes(value) ? value as T : fallback
}

/** 从 localStorage 或服务端默认值里读取选项，丢弃未知/非法字段。 */
export function sanitizeLlmOptions(raw: unknown): LlmOptions {
  const record = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw as Record<string, unknown> : {}
  return {
    temperature: asString(record.temperature),
    topP: asString(record.topP),
    maxTokens: asString(record.maxTokens),
    thinking: asEnum(record.thinking, THINKING_MODES, LLM_OPTION_DEFAULTS.thinking),
    reasoningEffort: asEnum(record.reasoningEffort, REASONING_EFFORTS, LLM_OPTION_DEFAULTS.reasoningEffort),
    thinkingWire: asEnum(record.thinkingWire, THINKING_WIRES, LLM_OPTION_DEFAULTS.thinkingWire),
    extraBody: asString(record.extraBody),
  }
}

/** 解析并校验配置中的数值参数与自定义 JSON 参数，返回空串表示通过。 */
export function validateLlmConfig(config: LlmConfig): string {
  const temperature = config.temperature.trim()
  if (temperature) {
    const value = Number(temperature)
    if (!Number.isFinite(value) || value < 0 || value > 2) {
      return '温度 temperature 需为 0 到 2 之间的数字；留空表示使用服务商默认值。'
    }
  }
  const topP = config.topP.trim()
  if (topP) {
    const value = Number(topP)
    if (!Number.isFinite(value) || value < 0 || value > 1) {
      return 'Top P 需为 0 到 1 之间的数字；留空表示使用服务商默认值。'
    }
  }
  const maxTokens = config.maxTokens.trim()
  if (maxTokens) {
    const value = Number(maxTokens)
    if (!Number.isInteger(value) || value < 1) {
      return '最大输出 tokens 需为正整数；留空表示使用服务商默认值。'
    }
  }
  const extraBody = config.extraBody.trim()
  if (extraBody) {
    try {
      parseExtraBody(extraBody)
    } catch (reason) {
      return reason instanceof Error ? reason.message : '自定义请求参数不合法。'
    }
  }
  return ''
}

/** 解析高级设置里的 JSON；禁止覆盖由程序控制的字段。 */
export function parseExtraBody(text: string): Record<string, unknown> {
  const trimmed = text.trim()
  if (!trimmed) return {}
  let parsed: unknown
  try {
    parsed = JSON.parse(trimmed)
  } catch {
    throw new Error('自定义请求参数不是合法 JSON。')
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('自定义请求参数必须是 JSON 对象，例如 {"enable_thinking": true}。')
  }
  const record = parsed as Record<string, unknown>
  for (const key of Object.keys(record)) {
    if (PROTECTED_EXTRA_KEYS.has(key)) {
      throw new Error(`自定义请求参数不能包含 ${key}（该字段由程序统一控制）。`)
    }
  }
  return record
}

// ------------------------------------------------------------------ 能力识别

interface FamilyCapabilities {
  family: string
  familyLabel: string
  reasoning: boolean
  thinkingAlwaysOn: boolean
  canDisableThinking: boolean
  thinkingWire: Exclude<ThinkingWire, 'auto'>
  effortValues: EffortMap | null
  sampling: SamplingPolicy
  fixedTemperature: number | null
  fixedTopP: number | null
  maxTokensParam: MaxTokensParam
  notes: string[]
}

export interface LlmCapabilities extends Omit<FamilyCapabilities, 'family'> {
  provider: Provider
  providerLabel: string
  family: string
}

const PROVIDER_LABELS: Record<Provider, string> = {
  moonshot: 'Kimi（Moonshot）',
  deepseek: 'DeepSeek',
  openai: 'OpenAI',
  openrouter: 'OpenRouter',
  custom: '自定义 OpenAI 兼容接口',
}

function providerOf(endpoint: string): Provider {
  let host = ''
  try {
    host = new URL(endpoint).hostname.toLowerCase()
  } catch {
    host = ''
  }
  if (host.includes('moonshot') || host.includes('kimi')) return 'moonshot'
  if (host.includes('deepseek')) return 'deepseek'
  if (host.includes('openrouter')) return 'openrouter'
  if (host === 'api.openai.com' || host.endsWith('.openai.com')) return 'openai'
  return 'custom'
}

function freeCapability(overrides: Partial<FamilyCapabilities> = {}): FamilyCapabilities {
  return {
    family: 'unknown',
    familyLabel: '未识别的模型',
    reasoning: false,
    thinkingAlwaysOn: false,
    canDisableThinking: false,
    thinkingWire: 'none',
    effortValues: null,
    sampling: 'free',
    fixedTemperature: null,
    fixedTopP: null,
    maxTokensParam: 'max_tokens',
    notes: [],
    ...overrides,
  }
}

function openaiReasoning(canDisableThinking: boolean, family: string, familyLabel: string): FamilyCapabilities {
  return freeCapability({
    family,
    familyLabel,
    reasoning: true,
    thinkingAlwaysOn: !canDisableThinking,
    canDisableThinking,
    thinkingWire: 'reasoning_effort',
    effortValues: EFFORT_OPENAI,
    sampling: 'fixed',
    fixedTemperature: 1,
    maxTokensParam: 'max_completion_tokens',
    notes: [
      '推理模型不接受自定义 temperature / top_p，已自动省略。',
      canDisableThinking ? '可用 reasoning_effort="none" 关闭思考（并非所有型号都支持）。' : '该模型始终开启思考，无法关闭。',
      '输出上限使用 max_completion_tokens 字段。',
    ],
  })
}

function detectModelFamily(model: string): FamilyCapabilities {
  const normalized = model.trim().toLowerCase()
  const id = normalized.split('/').pop() || ''

  if (/^kimi-k3(\.\d+)?(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k3',
      familyLabel: 'Kimi K3 系列',
      reasoning: true,
      thinkingAlwaysOn: true,
      canDisableThinking: false,
      thinkingWire: 'reasoning_effort',
      effortValues: EFFORT_HIGH_MAX,
      sampling: 'fixed',
      fixedTemperature: 1,
      fixedTopP: 0.95,
      notes: [
        'K3 不支持 thinking 参数，思考始终开启；强度用 reasoning_effort（low / high / max）。',
        '该系列固定 temperature=1.0、top_p=0.95 等采样参数，传入其他值会报错，故不发送温度与 top_p。',
      ],
    })
  }
  if (/^kimi-k2\.7(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k2.7',
      familyLabel: 'Kimi K2.7 Code',
      reasoning: true,
      thinkingAlwaysOn: true,
      canDisableThinking: false,
      thinkingWire: 'none',
      sampling: 'fixed',
      fixedTemperature: 1,
      fixedTopP: 0.95,
      notes: [
        'Kimi K2.7 Code 始终开启思考与保留式思考，不支持 thinking 与 reasoning_effort 参数。',
        '该系列固定 temperature=1.0、top_p=0.95 等采样参数，故不发送温度与 top_p。',
      ],
    })
  }
  if (/^kimi-k2\.6(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k2.6',
      familyLabel: 'Kimi K2.6',
      reasoning: true,
      canDisableThinking: true,
      thinkingWire: 'thinking',
      sampling: 'fixed',
      fixedTemperature: 1,
      fixedTopP: 0.95,
      notes: [
        'Kimi K2.6 默认开启思考，可用 thinking.type="disabled" 关闭（仅支持 enabled）。',
        '思考模式固定 temperature=1.0，非思考模式固定 0.6；均不可自定义，故不发送温度与 top_p。',
      ],
    })
  }
  if (/^kimi-k2\.5(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k2.5',
      familyLabel: 'Kimi K2.5',
      reasoning: true,
      canDisableThinking: true,
      thinkingWire: 'thinking',
      sampling: 'fixed',
      fixedTemperature: 1,
      fixedTopP: 0.95,
      notes: [
        'Kimi K2.5 可用 thinking.type 控制思考开关。',
        '公开接口固定 temperature=1.0、top_p=0.95 等采样参数；传入其他值会返回 “invalid temperature: only 1 is allowed for this model”，故不发送温度与 top_p。',
      ],
    })
  }
  if (/^kimi-k2-thinking(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k2-thinking',
      familyLabel: 'Kimi K2 Thinking',
      reasoning: true,
      thinkingAlwaysOn: true,
      canDisableThinking: false,
      thinkingWire: 'none',
      sampling: 'fixed',
      fixedTemperature: 1,
      fixedTopP: 0.95,
      notes: [
        'Kimi K2 Thinking 始终开启思考，不接受 thinking / reasoning_effort 参数。',
        '该系列固定 temperature=1.0、top_p=0.95 等采样参数，故不发送温度与 top_p。',
      ],
    })
  }
  if (/^kimi-k2(-|$)/.test(id)) {
    return freeCapability({
      family: 'kimi-k2',
      familyLabel: 'Kimi K2 系列（非思考）',
      notes: ['该型号按非思考模型处理，采样参数可自由设置。'],
    })
  }
  if (/^kimi-/.test(id) || /^moonshot-/.test(id)) {
    return freeCapability({
      family: 'kimi-generic',
      familyLabel: 'Kimi / Moonshot 通用模型',
      notes: ['未识别为思考模型；如实际为推理模型，可在高级设置中指定思考参数格式。'],
    })
  }
  if (/^deepseek-reasoner(-|$)/.test(id) || /^deepseek-r1(-|$)/.test(id)) {
    return freeCapability({
      family: 'deepseek-reasoner',
      familyLabel: 'DeepSeek Reasoner / R1',
      reasoning: true,
      thinkingAlwaysOn: true,
      canDisableThinking: false,
      thinkingWire: 'none',
      sampling: 'fixed-when-thinking',
      notes: ['该模型始终开启思考；思考模式下 temperature 会被忽略，系统会自动省略。'],
    })
  }
  if (/^deepseek/.test(id)) {
    return freeCapability({
      family: 'deepseek-chat',
      familyLabel: 'DeepSeek 思考模型',
      reasoning: true,
      canDisableThinking: true,
      thinkingWire: 'thinking',
      effortValues: EFFORT_HIGH_MAX,
      sampling: 'fixed-when-thinking',
      notes: [
        '默认开启思考，可用 thinking.type="disabled" 关闭。',
        '思考强度用 reasoning_effort（low / high / max；medium 会映射为 high）。',
        '思考模式下 temperature 不生效，系统会自动省略。',
      ],
    })
  }
  if (/^gpt-5/.test(id)) {
    return openaiReasoning(true, 'openai-gpt-5', 'OpenAI GPT-5 系列（推理）')
  }
  if (/^o\d+(-|$)/.test(id)) {
    return openaiReasoning(false, 'openai-o-series', 'OpenAI o 系列（推理）')
  }
  if (/^gpt-/.test(id) || /^chatgpt-/.test(id) || /^o[1-4]/.test(id)) {
    return freeCapability({
      family: 'openai-chat',
      familyLabel: 'OpenAI Chat 模型',
    })
  }
  if (/^claude/.test(id)) {
    return freeCapability({
      family: 'claude',
      familyLabel: 'Claude（经兼容接口）',
      reasoning: true,
      canDisableThinking: true,
      thinkingWire: 'reasoning',
      effortValues: EFFORT_IDENTITY,
      notes: ['按 reasoning 参数（enabled / effort）推断；实际字段随服务商而异，被拒时会自动移除。'],
    })
  }
  if (/^qwen3/.test(id) || /^qwq/.test(id) || /qwen.*thinking/.test(id)) {
    return freeCapability({
      family: 'qwen-thinking',
      familyLabel: 'Qwen 思考模型',
      reasoning: true,
      canDisableThinking: true,
      thinkingWire: 'enable_thinking',
      notes: ['按通义千问兼容接口的 enable_thinking 开关处理；如服务商使用其他字段，可填写自定义参数。'],
    })
  }
  return freeCapability()
}

export function detectCapabilities(endpoint: string, model: string): LlmCapabilities {
  const provider = providerOf(endpoint)
  const base = detectModelFamily(model)
  const notes = [...base.notes]
  let thinkingWire = base.thinkingWire
  let effortValues = base.effortValues
  let canDisableThinking = base.canDisableThinking
  let maxTokensParam = base.maxTokensParam

  if (provider === 'openrouter') {
    // OpenRouter 用统一 reasoning 参数把思考能力适配到各厂商。
    thinkingWire = 'reasoning'
    maxTokensParam = 'max_tokens'
    if (base.reasoning || base.family === 'unknown') {
      canDisableThinking = base.canDisableThinking || !base.thinkingAlwaysOn
      if (!base.family || base.family === 'unknown') effortValues = EFFORT_IDENTITY
      notes.push('OpenRouter：统一用 reasoning（enabled / effort）参数控制思考。')
    }
  } else if (provider === 'custom') {
    notes.push('按模型名推断能力；接口行为不同时，可在高级设置中选择思考参数格式或填写自定义参数。')
  } else if (provider === 'moonshot' && base.family === 'unknown') {
    notes.push('未识别的 Kimi 模型：按通用参数发送；如为思考模型，请在高级设置中指定思考参数格式。')
  }

  return {
    provider,
    providerLabel: PROVIDER_LABELS[provider],
    family: base.family,
    familyLabel: base.familyLabel,
    reasoning: base.reasoning,
    thinkingAlwaysOn: base.thinkingAlwaysOn,
    canDisableThinking,
    thinkingWire,
    effortValues,
    sampling: base.sampling,
    fixedTemperature: base.fixedTemperature,
    fixedTopP: base.fixedTopP,
    maxTokensParam,
    notes,
  }
}

function wireLabel(wire: Exclude<ThinkingWire, 'auto'>): string {
  switch (wire) {
    case 'thinking': return 'thinking.type（enabled / disabled）'
    case 'reasoning_effort': return 'reasoning_effort'
    case 'reasoning': return 'reasoning（enabled / effort）'
    case 'enable_thinking': return 'enable_thinking'
    case 'none': return '无'
  }
}

/** 生成配置面板里的能力说明，帮助用户理解为什么某些参数不会发送。 */
export function capabilitySummary(capabilities: LlmCapabilities): string[] {
  const lines = [`服务商：${capabilities.providerLabel}；模型：${capabilities.familyLabel}`]
  if (capabilities.reasoning) {
    if (capabilities.thinkingAlwaysOn) lines.push('思考：模型始终开启思考，无法关闭。')
    else if (capabilities.thinkingWire !== 'none') lines.push(`思考：可通过 ${wireLabel(capabilities.thinkingWire)} 控制开关。`)
    else lines.push('思考：模型可能默认思考，但未识别到控制参数。')
    if (capabilities.effortValues) {
      lines.push(`思考强度：可选 ${Object.keys(capabilities.effortValues).join(' / ')}。`)
    }
  } else if (capabilities.thinkingWire !== 'none') {
    lines.push(`思考：未识别为思考模型，但可通过 ${wireLabel(capabilities.thinkingWire)} 尝试开启。`)
  } else {
    lines.push('思考：未识别该模型的思考参数；可在高级设置中手动指定。')
  }
  if (capabilities.sampling === 'fixed') {
    const fixed = [
      capabilities.fixedTemperature !== null ? `temperature=${capabilities.fixedTemperature}` : '',
      capabilities.fixedTopP !== null ? `top_p=${capabilities.fixedTopP}` : '',
    ].filter(Boolean).join('、')
    lines.push(`采样：模型固定采样参数${fixed ? `（${fixed}）` : ''}，不会发送温度与 top_p。`)
  } else if (capabilities.sampling === 'fixed-when-thinking') {
    lines.push('采样：思考模式下温度等参数会被忽略，系统会自动省略；关闭思考后才发送。')
  } else {
    lines.push('采样：温度与 top_p 可自由设置，留空则跟随服务商默认值。')
  }
  lines.push(`最大输出字段：${capabilities.maxTokensParam}。`)
  return [...lines, ...capabilities.notes]
}

// ------------------------------------------------------------------ 请求构造

export interface ChatRequestPlan {
  model: string
  messages: ChatMessage[]
  options: Record<string, unknown>
  adjustments: string[]
  capabilities: LlmCapabilities
}

export interface ChatMessage {
  role: string
  content: string
}

function optionalNumber(text: string, label: string): number | null {
  const trimmed = text.trim()
  if (!trimmed) return null
  const value = Number(trimmed)
  if (!Number.isFinite(value)) throw new Error(`${label} 不是有效数字。`)
  return value
}

export function planChatRequest(config: LlmConfig, messages: ChatMessage[]): ChatRequestPlan {
  const validation = validateLlmConfig(config)
  if (validation) throw new Error(validation)
  const capabilities = detectCapabilities(config.endpoint, config.model)
  const wire = config.thinkingWire === 'auto' ? capabilities.thinkingWire : config.thinkingWire
  const adjustments: string[] = []
  const options: Record<string, unknown> = {}
  const overrideWire = config.thinkingWire !== 'auto'
  const allowToggle = capabilities.canDisableThinking || overrideWire
  const thinkingDisabled = config.thinking === 'disabled' && allowToggle

  const temperature = optionalNumber(config.temperature, 'temperature')
  const topP = optionalNumber(config.topP, 'top_p')
  const maxTokens = optionalNumber(config.maxTokens, 'max_tokens')
  const thinkingActive = config.thinking === 'disabled'
    ? !allowToggle
    : config.thinking === 'enabled'
      ? true
      : capabilities.reasoning
  const blockedSampling = capabilities.sampling === 'fixed'
    || (capabilities.sampling === 'fixed-when-thinking' && thinkingActive)

  if (blockedSampling) {
    if (temperature !== null) adjustments.push(`该模型固定采样参数，已忽略 temperature=${config.temperature.trim()}。`)
    if (topP !== null) adjustments.push(`该模型固定采样参数，已忽略 top_p=${config.topP.trim()}。`)
  } else {
    if (temperature !== null) options.temperature = temperature
    if (topP !== null) options.top_p = topP
  }
  if (maxTokens !== null) options[capabilities.maxTokensParam] = maxTokens

  const effortRequested = config.reasoningEffort !== 'auto'
  let effortValue: string | null = null
  if (effortRequested) {
    const effort = config.reasoningEffort as EffortLevel
    const mapped = capabilities.effortValues?.[effort]
    if (mapped) {
      effortValue = mapped
      if (mapped !== effort) adjustments.push(`思考强度「${effort}」在该服务商映射为「${mapped}」。`)
    } else if (overrideWire) {
      effortValue = effort
    } else {
      adjustments.push(`该模型不支持思考强度设置，已忽略「${effort}」。`)
    }
  }

  if (wire === 'enable_thinking' && effortValue) {
    adjustments.push('enable_thinking 不支持思考强度，已忽略强度设置。')
    effortValue = null
  }

  switch (wire) {
    case 'thinking': {
      if (config.thinking === 'enabled') {
        options.thinking = { type: 'enabled' }
      } else if (config.thinking === 'disabled') {
        if (allowToggle) options.thinking = { type: 'disabled' }
        else adjustments.push('该模型始终开启思考，无法通过 thinking 关闭。')
      }
      if (effortValue && !thinkingDisabled) options.reasoning_effort = effortValue
      break
    }
    case 'reasoning_effort': {
      if (config.thinking === 'disabled') {
        if (allowToggle) options.reasoning_effort = 'none'
        else adjustments.push('该模型始终开启思考，无法关闭。')
      } else if (config.thinking === 'enabled' && !effortValue && overrideWire && !capabilities.reasoning) {
        options.reasoning_effort = 'high'
      }
      if (effortValue && !thinkingDisabled) options.reasoning_effort = effortValue
      break
    }
    case 'reasoning': {
      const reasoning: Record<string, unknown> = {}
      if (config.thinking === 'enabled') reasoning.enabled = true
      else if (config.thinking === 'disabled') {
        if (allowToggle) reasoning.enabled = false
        else adjustments.push('该模型始终开启思考，无法关闭。')
      }
      if (effortValue && !thinkingDisabled) reasoning.effort = effortValue
      if (Object.keys(reasoning).length > 0) options.reasoning = reasoning
      break
    }
    case 'enable_thinking': {
      if (config.thinking === 'enabled') options.enable_thinking = true
      else if (config.thinking === 'disabled') {
        if (allowToggle) options.enable_thinking = false
        else adjustments.push('该模型始终开启思考，无法关闭。')
      }
      break
    }
    case 'none': {
      if (overrideWire) {
        if (config.thinking !== 'auto' || effortRequested) {
          adjustments.push('思考参数格式设为「不发送」，思考模式与强度设置不会生效。')
        }
      } else if (config.thinking !== 'auto') {
        if (config.thinking === 'disabled' && capabilities.thinkingAlwaysOn) {
          adjustments.push('该模型始终开启思考，无法关闭。')
        } else if (!(config.thinking === 'enabled' && capabilities.thinkingAlwaysOn)) {
          adjustments.push('未识别该模型的思考控制参数，已忽略思考模式设置；可在高级设置中选择参数格式或填写自定义参数。')
        }
      }
      break
    }
  }
  if (thinkingDisabled && effortRequested && effortValue !== null) {
    adjustments.push('思考模式已关闭，思考强度设置被忽略。')
  }

  const extra = parseExtraBody(config.extraBody)
  return {
    model: config.model.trim(),
    messages,
    options: { ...options, ...extra },
    adjustments: [...new Set(adjustments)],
    capabilities,
  }
}

/** 直连时实际发送的请求体。 */
export function buildUpstreamBody(plan: ChatRequestPlan): Record<string, unknown> {
  return { model: plan.model, messages: plan.messages, stream: false, ...plan.options }
}

// ------------------------------------------------------------------ 响应解析

export interface ChatResult {
  content: string
  reasoning: string
  adjustments: string[]
  capabilities: LlmCapabilities
  attempts: number
}

interface ProviderPayload {
  choices?: Array<{
    finish_reason?: string | null
    message?: {
      content?: unknown
      reasoning_content?: unknown
      reasoning?: unknown
      reasoning_details?: unknown
    }
  }>
  error?: unknown
  message?: unknown
}

function contentToText(value: unknown): string {
  if (typeof value === 'string') return value
  if (!Array.isArray(value)) return ''
  return value.map((part) => {
    if (typeof part === 'string') return part
    if (part && typeof part === 'object') {
      const text = (part as Record<string, unknown>).text
      if (typeof text === 'string') return text
    }
    return ''
  }).join('')
}

function reasoningDetailsToText(value: unknown): string {
  if (!Array.isArray(value)) return ''
  return value.map((part) => {
    if (!part || typeof part !== 'object') return ''
    const record = part as Record<string, unknown>
    if (typeof record.text === 'string') return record.text
    if (typeof record.summary === 'string') return record.summary
    return ''
  }).filter(Boolean).join('\n')
}

/** 从 OpenAI Chat Completions 响应里取出正文与思考内容。 */
export function parseChatResponse(data: unknown): { content: string; reasoning: string } {
  const payload = (data && typeof data === 'object' ? data : {}) as ProviderPayload
  const message = payload.choices?.[0]?.message
  let content = contentToText(message?.content).trim()
  const reasoningParts: string[] = []
  if (typeof message?.reasoning_content === 'string' && message.reasoning_content.trim()) {
    reasoningParts.push(message.reasoning_content.trim())
  }
  if (typeof message?.reasoning === 'string' && message.reasoning.trim()) {
    reasoningParts.push(message.reasoning.trim())
  }
  const details = reasoningDetailsToText(message?.reasoning_details)
  if (details.trim()) reasoningParts.push(details.trim())
  if (reasoningParts.length === 0 && content) {
    // 部分兼容接口把思考过程内联在 <think>...</think> 里。
    const inline: string[] = []
    content = content.replace(/<(think(?:ing)?)>([\s\S]*?)<\/\1>/gi, (_match, _tag: string, inner: string) => {
      if (inner.trim()) inline.push(inner.trim())
      return ''
    }).trim()
    if (inline.length > 0) reasoningParts.push(inline.join('\n'))
  }
  return { content, reasoning: reasoningParts.join('\n\n') }
}

function errorDetail(data: unknown, status: number, rawText: string): string {
  if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>
    const error = record.error
    if (error && typeof error === 'object') {
      const message = (error as Record<string, unknown>).message
      if (typeof message === 'string' && message) return message
    }
    if (typeof error === 'string' && error) return error
    if (typeof record.message === 'string' && record.message) return record.message
  }
  const fallback = rawText.trim()
  if (fallback && !fallback.startsWith('<')) return fallback.slice(0, 300)
  return `HTTP ${status}`
}

function hasChoices(data: unknown): boolean {
  if (!data || typeof data !== 'object') return false
  const choices = (data as Record<string, unknown>).choices
  return Array.isArray(choices) && choices.length > 0
}

// ------------------------------------------------------------------ 参数被拒后的定向重试

const UNSUPPORTED_HINT = /(not supported|unsupported|does not support|not allowed|unrecognized|unknown|invalid|must be|only\s+\S+\s+is allowed|cannot|not implemented|expects?)/i

function mentions(text: string, name: string): boolean {
  return text.includes(name)
}

interface Adaptation {
  options: Record<string, unknown>
  note: string
}

/** 根据服务商报错只移除/改写一个被拒的参数；返回 null 表示无需/无法继续重试。 */
export function adaptOptionsToError(options: Record<string, unknown>, message: string): Adaptation | null {
  const text = message.toLowerCase()
  if (!UNSUPPORTED_HINT.test(text)) return null

  if (mentions(text, 'temperature') && 'temperature' in options) {
    const next = { ...options }
    delete next.temperature
    return { options: next, note: '服务商不接受该 temperature，已移除温度参数并使用其默认值。' }
  }
  if (mentions(text, 'top_p') && 'top_p' in options) {
    const next = { ...options }
    delete next.top_p
    return { options: next, note: '服务商不接受该 top_p，已移除 top_p 参数。' }
  }
  if (mentions(text, 'max_completion_tokens') && 'max_completion_tokens' in options) {
    const next = { ...options }
    delete next.max_completion_tokens
    return { options: next, note: '服务商不接受 max_completion_tokens，已移除输出上限参数。' }
  }
  if (mentions(text, 'max_tokens') && 'max_tokens' in options) {
    const next = { ...options }
    delete next.max_tokens
    if (!('max_completion_tokens' in next)) {
      next.max_completion_tokens = options.max_tokens
      return { options: next, note: '服务商不接受 max_tokens，已改用 max_completion_tokens。' }
    }
    return { options: next, note: '服务商不接受 max_tokens，已移除输出上限参数。' }
  }
  if (mentions(text, 'enable_thinking') && 'enable_thinking' in options) {
    const next = { ...options }
    delete next.enable_thinking
    return { options: next, note: '服务商不接受 enable_thinking，已移除该参数。' }
  }
  if (mentions(text, 'reasoning_effort') && 'reasoning_effort' in options) {
    const next = { ...options }
    delete next.reasoning_effort
    return { options: next, note: '服务商不接受 reasoning_effort，已移除思考强度参数。' }
  }
  if (mentions(text, 'thinking') && 'thinking' in options) {
    const next = { ...options }
    delete next.thinking
    return { options: next, note: '服务商不接受 thinking 参数，已移除思考开关。' }
  }
  if (mentions(text, 'reasoning') && 'reasoning' in options) {
    const next = { ...options }
    delete next.reasoning
    return { options: next, note: '服务商不接受 reasoning 参数，已移除该思考参数。' }
  }
  return null
}

// ------------------------------------------------------------------ 调用

export interface RequestChatOptions {
  mode: 'direct' | 'proxy'
  config: LlmConfig
  apiKey: string
  messages: ChatMessage[]
  signal?: AbortSignal
}

const MAX_ATTEMPTS = 4

async function sendOnce(
  mode: 'direct' | 'proxy',
  config: LlmConfig,
  model: string,
  messages: ChatMessage[],
  options: Record<string, unknown>,
  apiKey: string,
  signal?: AbortSignal,
): Promise<{ response: Response; data: unknown; rawText: string }> {
  const response = mode === 'proxy'
    ? await fetch('/api/llm', {
        method: 'POST',
        signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model, endpoint: config.endpoint, messages, options }),
      })
    : await fetch(`${config.endpoint.replace(/\/+$/, '')}/chat/completions`, {
        method: 'POST',
        signal,
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${apiKey}` },
        body: JSON.stringify({ model, messages, stream: false, ...options }),
      })
  const rawText = await response.text().catch(() => '')
  let data: unknown = null
  if (rawText) {
    try { data = JSON.parse(rawText) } catch { data = null }
  }
  return { response, data, rawText }
}

export async function requestChatCompletion(request: RequestChatOptions): Promise<ChatResult> {
  const { mode, config, apiKey, messages, signal } = request
  const plan = planChatRequest(config, messages)
  const adjustments = [...plan.adjustments]
  let options = { ...plan.options }
  let lastDetail = ''

  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
    const { response, data, rawText } = await sendOnce(mode, config, plan.model, messages, options, apiKey, signal)
    const interfaceError = data && typeof data === 'object'
      && (data as Record<string, unknown>).error
      && !hasChoices(data)
      ? errorDetail(data, response.status, rawText)
      : ''
    if (response.ok && !interfaceError) {
      const parsed = parseChatResponse(data)
      if (!parsed.content) {
        if (parsed.reasoning) {
          throw new Error('模型只返回了思考内容，没有最终正文。可提高最大输出 tokens、关闭思考模式或更换模型后重试。')
        }
        const reason = (data as ProviderPayload | null)?.choices?.[0]?.finish_reason
        throw new Error(`接口已返回，但没有找到可显示的正文${reason ? `（finish_reason=${reason}）` : ''}。请确认该接口兼容 OpenAI Chat Completions 格式。`)
      }
      return {
        content: parsed.content,
        reasoning: parsed.reasoning,
        adjustments,
        capabilities: plan.capabilities,
        attempts: attempt,
      }
    }
    const detail = interfaceError || errorDetail(data, response.status, rawText)
    lastDetail = detail
    const adapted = adaptOptionsToError(options, detail)
    if (!adapted || attempt === MAX_ATTEMPTS) break
    options = adapted.options
    adjustments.push(adapted.note)
  }

  const tried = adjustments.length > 0 ? `（已自动调整：${adjustments.join('；')}）` : ''
  throw new Error(`服务商返回错误：${lastDetail}${tried}`)
}
