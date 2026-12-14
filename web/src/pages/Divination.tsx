import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, CircleDot, RotateCcw, ShieldCheck } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import CoinRitual from '../components/CoinRitual'
import ReadingResult from '../components/ReadingResult'
import SectionHeading from '../components/SectionHeading'
import YarrowRitual from '../components/YarrowRitual'
import { buildReading } from '../lib/divination'
import type { DivinationMethod, Reading } from '../lib/divination'

type Stage = 'setup' | 'ritual' | 'result'

export default function Divination() {
  const [params, setParams] = useSearchParams()
  const [method, setMethod] = useState<DivinationMethod>(params.get('method') === 'yarrow' ? 'yarrow' : 'coin')
  const [stage, setStage] = useState<Stage>('setup')
  const [question, setQuestion] = useState('')
  const [timeframe, setTimeframe] = useState('')
  const [error, setError] = useState('')
  const [reading, setReading] = useState<Reading | null>(null)
  const fullQuestion = `${timeframe.trim()}${timeframe.trim() ? '，' : ''}${question.trim()}`

  const selectMethod = (value: DivinationMethod) => {
    setMethod(value)
    setParams({ method: value })
  }
  const start = (event: FormEvent) => {
    event.preventDefault()
    if (question.trim().length < 4) { setError('请把问题写得再具体一些，至少四个字，并尽量说明对象与时间范围。'); return }
    setError('')
    setStage('ritual')
  }
  const complete = (values: number[]) => {
    try {
      setReading(buildReading(values))
      setStage('result')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '排卦失败。')
    }
  }
  const reset = () => {
    if (stage !== 'setup' && !window.confirm('确定重新起卦吗？当前六爻与尚未导出的解读将被清除。')) return
    setStage('setup')
    setReading(null)
    setError('')
  }

  return (
    <div className="page-container divination-page">
      {stage !== 'result' && <SectionHeading
        eyebrow="参与式起卦 · 每次操作均由你确认"
        title={stage === 'setup' ? '先把问题说清楚' : method === 'coin' ? '六掷，自成一卦' : '十八变，自成一卦'}
        description={stage === 'setup' ? '选择一种方法，写下具体的问题。程序只负责演算、校验和寻辞，不预先替你设定结果。' : `所问：${fullQuestion}`}
        action={stage === 'ritual' ? <button className="quiet-button" onClick={reset}><RotateCcw size={15} />放弃并重新起卦</button> : undefined}
      />}
      <div className="divination-steps" aria-label="起卦步骤">
        <span className={stage === 'setup' ? 'active' : 'done'}>壹 · 问事</span><i />
        <span className={stage === 'ritual' ? 'active' : stage === 'result' ? 'done' : ''}>贰 · {method === 'coin' ? '六掷' : '十八变'}</span><i />
        <span className={stage === 'result' ? 'active' : ''}>叁 · 读辞</span>
      </div>

      {stage === 'setup' && <form className="divination-setup" onSubmit={start}>
        <section className="setup-main">
          <h2>选择起卦方法</h2>
          <div className="setup-methods">
            <button type="button" className={method === 'coin' ? 'active' : ''} onClick={() => selectMethod('coin')} aria-pressed={method === 'coin'}><CircleDot /><span><strong>铜钱摇卦</strong><small>三枚铜钱 · 六次投掷 · 约三分钟</small></span><em>简明</em></button>
            <button type="button" className={method === 'yarrow' ? 'active' : ''} onClick={() => selectMethod('yarrow')} aria-pressed={method === 'yarrow'}><span className="stalk-icon" aria-hidden="true">｜｜｜</span><span><strong>蓍草揲蓍</strong><small>四十九策 · 十八变 · 逐步确认</small></span><em>完整</em></button>
          </div>
          <label className="question-field">所问何事？<textarea value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="例如：我推进这个项目时，主要应注意什么？" rows={4} maxLength={300} /><small>{question.length} / 300 · 不建议填写身份证号、住址等敏感信息</small></label>
          <label className="time-field">时间范围（可选）<input value={timeframe} onChange={(e) => setTimeframe(e.target.value)} placeholder="例如：未来三个月" maxLength={40} /></label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" className="ritual-action">确认问题，开始{method === 'coin' ? '六掷' : '十八变'}<ArrowRight /></button>
          <Link to="/read" className="text-link manual-entry">已经在别处占完了？直接输入六爻数值<ArrowRight size={14} /></Link>
        </section>
        <aside className="setup-aside">
          <ShieldCheck size={28} />
          <h3>问事的三条建议</h3>
          <ol><li><strong>具体</strong><span>说明对象、阶段和需要留意的事，而非只问“会不会成功”。</span></li><li><strong>安定</strong><span>起卦过程中不反复修改问题，也不因结果不合期待而重起。</span></li><li><strong>可复盘</strong><span>把所得当作反思材料，记录现实行动，而不是把选择交给签语。</span></li></ol>
          <div className="setup-privacy">问题与六爻仅保留在当前页面。只有主动下载、复制或配置 AI 生成时，内容才会离开当前页面；AI 模式会直接发送给你填写的服务商。</div>
        </aside>
      </form>}

      {stage === 'ritual' && method === 'coin' && <CoinRitual onComplete={complete} />}
      {stage === 'ritual' && method === 'yarrow' && <YarrowRitual onComplete={complete} />}
      {stage === 'result' && reading && <ReadingResult reading={reading} question={fullQuestion} method={method} onReset={reset} />}
    </div>
  )
}
