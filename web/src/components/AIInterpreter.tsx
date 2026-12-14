import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { Bot, Check, Copy, KeyRound, LoaderCircle, Settings, Square, X } from 'lucide-react'
import MarkdownView from './MarkdownView'
import type { DivinationMethod, Reading } from '../lib/divination'
import { copyText } from '../lib/clipboard'

export default function AIInterpreter({ reading, question, method }: {
  reading: Reading
  question: string
  method: DivinationMethod
}) {
  const [open, setOpen] = useState(false)
  const [endpoint, setEndpoint] = useState(() => localStorage.getItem('guanyi-ai-endpoint') || 'https://api.openai.com/v1')
  const [model, setModel] = useState(() => localStorage.getItem('guanyi-ai-model') || '')
  const [apiKey, setApiKey] = useState('')
  const [answer, setAnswer] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  // proxy = 由本站服务端代发（Docker 模式）；direct = 浏览器直连（纯静态模式）。
  // 两者的密钥边界不同，必须让用户看得见差异，见 doc/adr/0006-web-dual-byok-modes.md。
  const [mode, setMode] = useState<'unknown' | 'proxy' | 'direct'>('unknown')
  const [serverKey, setServerKey] = useState(false)
  const [sessionKey, setSessionKey] = useState(false)

  useEffect(() => {
    let alive = true
    fetch('/api/health', { headers: { accept: 'application/json' } })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (!alive) return
        if (data?.proxy) {
          setMode('proxy')
          setServerKey(Boolean(data.serverKey))
          setSessionKey(Boolean(data.sessionKey))
          if (data.defaultModel) setModel((prev) => prev || data.defaultModel)
          if (data.defaultEndpoint) setEndpoint((prev) => prev || data.defaultEndpoint)
        } else {
          setMode('direct')
        }
      })
      .catch(() => { if (alive) setMode('direct') })
    return () => { alive = false }
  }, [])

  // 只有「浏览器直连」或「服务端与本会话都没密钥」时才需要用户现场填密钥。
  const needsClientKey = mode === 'direct' || (mode === 'proxy' && !serverKey && !sessionKey)

  const validate = () => {
    if (mode === 'direct' && !/^https?:\/\//.test(endpoint)) return '接口地址须以 http:// 或 https:// 开头。'
    if (!model.trim()) return '请填写你的服务商提供的模型名称。'
    if (needsClientKey && !apiKey.trim()) return '请填写本次使用的 API Key。刷新或关闭页面后会被清除。'
    return ''
  }

  const requestInterpretation = async () => {
    const validation = validate()
    if (validation) { setError(validation); setOpen(true); return }
    setLoading(true)
    setError('')
    setAnswer('')
    setCopied(false)
    const controller = new AbortController()
    abortRef.current = controller
    const targetText = reading.targets.map((target) => [
      `${target.title}${target.primary ? '（主读）' : '（参读）'}：${target.text}`,
      target.xiang ? `小象：${target.xiang}` : '',
      target.note?.quote_translation ? `原句直译：${target.note.quote_translation}` : '',
      target.note?.note_translation ? `传统注疏白话节选：${target.note.note_translation.slice(0, 1800)}` : '',
    ].filter(Boolean).join('\n')).join('\n\n')
    const userPrompt = `所问：${question}\n起卦方式：${method === 'coin' ? '铜钱摇卦' : '蓍草揲蓍'}\n六爻数值（从初爻到上爻）：${reading.values.join('、')}\n本卦：第${reading.original.index}卦 ${reading.original.fullName}，卦辞：${reading.original.judgment}\n动爻位置（从0开始）：${reading.moving.join('、') || '无'}\n变卦：${reading.moving.length ? `${reading.changed.fullName}，卦辞：${reading.changed.judgment}` : '六爻皆静'}\n主读规则：${reading.rule}\n\n应读文本：\n${targetText}`
    try {
      const messages = [
        { role: 'system', content: '你是严谨的《周易》文本研读助手。不得声称能够预测未来，不把卦辞当作事实预言。严格区分经文原文、传统注疏和现代诠释。围绕用户的问题，依次写：一、主读文本的层次；二、关键意象与动爻位置；三、回到所问之事的几种可能理解；四、可在现实中验证或复盘的行动。避免绝对吉凶断语。医疗、法律、投资等重大问题必须建议咨询专业人士。以简体中文回答，控制在900字内。' },
        { role: 'user', content: userPrompt },
      ]

      let response: Response
      if (mode === 'proxy') {
        // 先把密钥交给同源服务端存进内存（仅当服务端自己没配置密钥时）。
        if (needsClientKey) {
          const registered = await fetch('/api/session', {
            method: 'POST',
            signal: controller.signal,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ api_key: apiKey.trim() }),
          })
          if (!registered.ok) {
            const detail = await registered.json().catch(() => null)
            throw new Error(detail?.error || `密钥登记失败：HTTP ${registered.status}`)
          }
          setSessionKey(true)
        }
        response = await fetch('/api/llm', {
          method: 'POST',
          signal: controller.signal,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ model: model.trim(), endpoint, messages }),
        })
      } else {
        response = await fetch(`${endpoint.replace(/\/$/, '')}/chat/completions`, {
          method: 'POST',
          signal: controller.signal,
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${apiKey.trim()}` },
          body: JSON.stringify({ model: model.trim(), messages, temperature: 0.3, stream: false }),
        })
      }
      const data = await response.json().catch(() => null)
      if (!response.ok) {
        const detail = data?.error?.message || data?.message || `HTTP ${response.status}`
        throw new Error(`服务商返回错误：${detail}`)
      }
      const content = data?.choices?.[0]?.message?.content
      if (typeof content !== 'string' || !content.trim()) throw new Error('接口已返回，但没有找到可显示的正文。请确认该接口兼容 OpenAI Chat Completions 格式。')
      setAnswer(content)
    } catch (reason) {
      if (reason instanceof DOMException && reason.name === 'AbortError') setError('已停止本次生成；未保留任何结果。')
      else if (reason instanceof TypeError) setError(mode === 'proxy'
        ? '未能连接本站服务端。请确认容器仍在运行，或改用纯静态部署的直连模式。'
        : '浏览器未能连接接口。常见原因是服务商不允许浏览器跨域访问、网络不可用或地址有误；请检查服务商的浏览器直连与 CORS 支持。')
      else setError(reason instanceof Error ? reason.message : '生成失败，请检查配置。')
    } finally {
      setLoading(false)
      abortRef.current = null
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const validation = validate()
    if (validation) { setError(validation); return }
    localStorage.setItem('guanyi-ai-endpoint', endpoint)
    localStorage.setItem('guanyi-ai-model', model)
    setOpen(false)
    void requestInterpretation()
  }

  const saveOnly = () => {
    const validation = validate()
    if (validation) { setError(validation); return }
    localStorage.setItem('guanyi-ai-endpoint', endpoint)
    localStorage.setItem('guanyi-ai-model', model)
    setOpen(false)
    setError('')
  }

  return (
    <section className="ai-interpreter">
      <div className="ai-heading"><div>
        <p className="eyebrow">{mode === 'proxy' ? 'BYOK · 本站代理转发' : 'BYOK · 浏览器直连'}</p>
        <h2>让 AI 协助对照文本</h2>
        {mode === 'proxy'
          ? <p>问题、卦爻数值与主读原文将经<strong>本站服务端</strong>转发给你指定的服务商。密钥只存活在服务端进程内存，不写入磁盘、不进入日志；浏览器不直接接触服务商。</p>
          : <p>把你的问题、卦爻数值和主读原文发给你选择的服务商。密钥只留在当前页面内存，不写入本地存储，也不经过本站服务器。</p>}
      </div><Bot size={36} /></div>
      {error && <div className="ai-error" role="alert">{error}</div>}
      {loading && <div className="ai-loading"><LoaderCircle className="spin" /><p>正在等待你的服务商返回解读……</p><button onClick={() => abortRef.current?.abort()}><Square size={14} />停止生成</button></div>}
      {answer && <div className="ai-answer"><div className="ai-answer-meta"><span>AI 生成 · 请与上方经文核对</span><button onClick={async () => { await copyText(answer); setCopied(true) }}>{copied ? <Check size={15} /> : <Copy size={15} />}{copied ? '已复制' : '复制解读'}</button></div><MarkdownView>{answer}</MarkdownView></div>}
      {!loading && <div className="ai-actions">
        <Dialog.Root open={open} onOpenChange={setOpen}>
          <button className="secondary-button" onClick={() => setOpen(true)}><Settings size={16} />配置接口</button>
          <button className="primary-button" onClick={() => { if ((!needsClientKey || apiKey) && model) void requestInterpretation(); else setOpen(true) }}><KeyRound size={16} />{answer ? '重新生成解读' : needsClientKey ? '使用我的 API Key 生成' : '生成解读'}</button>
          <Dialog.Portal>
            <Dialog.Overlay className="dialog-overlay" />
            <Dialog.Content className="ai-settings" aria-describedby="ai-settings-description">
              <div className="dialog-head"><div><Dialog.Title>配置本地 AI 解读</Dialog.Title><Dialog.Description id="ai-settings-description">兼容 OpenAI Chat Completions 格式的接口。</Dialog.Description></div><Dialog.Close className="icon-button" aria-label="关闭设置"><X /></Dialog.Close></div>
                <form onSubmit={submit}>
                <label>接口根地址<input value={endpoint} onChange={(e) => setEndpoint(e.target.value)} placeholder="https://api.openai.com/v1" inputMode="url" disabled={mode === 'proxy' && !needsClientKey} /></label>
                <label>模型名称<input value={model} onChange={(e) => setModel(e.target.value)} placeholder="填写你的服务商支持的模型 ID" autoComplete="off" /></label>
                {needsClientKey && <label>API Key<div className="key-input"><KeyRound size={17} /><input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="仅本次页面会话使用" autoComplete="off" /></div></label>}
                <div className="privacy-note"><strong>密钥边界</strong>
                  {mode === 'proxy'
                    ? <p>{serverKey
                      ? '本站服务端已通过环境变量配置密钥，你无需填写，密钥也不会下发到浏览器。'
                      : '提交后密钥只存于本站服务端进程内存（HttpOnly 会话，两小时过期），不落盘、不入日志；浏览器的 localStorage 只保存接口地址与模型名。'}接口地址与模型名会保存在此浏览器，方便下次填写。</p>
                    : <p>API Key 不进入 localStorage，刷新即清空；接口地址和模型名会保存在此浏览器，方便下次填写。点击生成时，浏览器会直接请求上述地址。若服务商不允许 CORS，本地直连会失败，本站不会替你中转。</p>}
                </div>
                {error && <p className="form-error" role="alert">{error}</p>}
                <div className="dialog-actions"><button type="button" className="quiet-button" onClick={saveOnly}>仅保存本次配置</button><button type="submit" className="primary-button">保存并生成</button></div>
              </form>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
        {apiKey && <button className="quiet-button" onClick={() => { setApiKey(''); setAnswer('') }}>清除内存中的密钥</button>}
      </div>}
    </section>
  )
}
