import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Keyboard, RotateCcw, ShieldCheck } from 'lucide-react'
import ReadingResult from '../components/ReadingResult'
import SectionHeading from '../components/SectionHeading'
import { buildReading } from '../lib/divination'
import type { DivinationMethod, Reading } from '../lib/divination'

/**
 * 手动解卦：给「线下已经占完、只想来查」的人。
 *
 * 这条路径的存在还有一个结构性理由：CLI 的 `bugua read` 与 skills 的
 * bugua-reading 都以六位爻值为入口，网页若只有参与式起卦，三端的输入契约
 * 就对不上。见 doc/design/site-ia.md §3「/zhan/read」。
 */

const VALUE_INFO: Record<number, string> = {
  6: '老阴·动',
  7: '少阳·静',
  8: '少阴·静',
  9: '老阳·动',
}

function parseValues(raw: string): { values: number[] } | { error: string } {
  const cleaned = raw.replace(/[\s,，、\-·.。]/g, '')
  if (!cleaned) return { error: '请输入六个数字。' }
  if (!/^[6789]+$/.test(cleaned)) return { error: '只能使用 6、7、8、9 四个数字：6 老阴、7 少阳、8 少阴、9 老阳。' }
  if (cleaned.length !== 6) return { error: `需要恰好六个数字，当前 ${cleaned.length} 个。` }
  return { values: [...cleaned].map(Number) }
}

export default function ManualRead() {
  const [raw, setRaw] = useState('')
  const [question, setQuestion] = useState('')
  const [fromTop, setFromTop] = useState(false)
  const [method, setMethod] = useState<DivinationMethod>('coin')
  const [error, setError] = useState('')
  const [reading, setReading] = useState<Reading | null>(null)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const parsed = parseValues(raw)
    if ('error' in parsed) {
      setError(parsed.error)
      return
    }
    const values = fromTop ? [...parsed.values].reverse() : parsed.values
    try {
      setReading(buildReading(values))
      setError('')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '排卦失败。')
    }
  }

  const reset = () => {
    setReading(null)
    setError('')
  }

  if (reading) {
    return (
      <div className="page-container divination-page">
        <button className="quiet-button back-link" onClick={reset}><RotateCcw size={15} />换一组爻值</button>
        <ReadingResult reading={reading} question={question.trim()} method={method} onReset={reset} />
      </div>
    )
  }

  return (
    <div className="page-container manual-read-page">
      <SectionHeading
        eyebrow="手动解卦 · 三端同一套规则"
        title="已经有六爻数值，直接读辞"
        description="适用于你在线下用铜钱或蓍草完成起卦、只想查对应经文的情况。与命令行 bugua read、技能 bugua-reading 用的是同一套取爻规则。"
      />
      <form className="divination-setup" onSubmit={submit}>
        <section className="setup-main">
          <h2>六个爻值</h2>
          <label className="question-field">
            自初爻至上爻
            <input
              value={raw}
              onChange={(event) => setRaw(event.target.value)}
              placeholder="例如 789786"
              inputMode="numeric"
              autoComplete="off"
              aria-describedby="value-hint"
            />
            <small id="value-hint">6 老阴（动）、7 少阳、8 少阴、9 老阳（动）。可用空格或逗号分隔。</small>
          </label>
          <label className="checkbox-field">
            <input type="checkbox" checked={fromTop} onChange={(event) => setFromTop(event.target.checked)} />
            <span>我记录的是从上爻往下读的（勾选后自动反转）</span>
          </label>
          <label className="question-field">
            所问何事（可选，会随解读一起使用）
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="例如：我推进这个项目时，主要应注意什么？" rows={3} maxLength={300} />
          </label>
          <label className="time-field">
            这卦怎么起的（仅作记录）
            <select value={method} onChange={(event) => setMethod(event.target.value as DivinationMethod)}>
              <option value="coin">铜钱法 / 三枚硬币</option>
              <option value="yarrow">揲蓍法 / 四十九策</option>
            </select>
          </label>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button type="submit" className="ritual-action">按七条规则取辞<ArrowRight /></button>
        </section>
        <aside className="setup-aside">
          <Keyboard size={28} />
          <h3>输入约定</h3>
          <ol>
            <li><strong>顺序</strong><span>默认第一个数是初爻（最下面那一爻）。与命令行一致。</span></li>
            <li><strong>校验</strong><span>程序会先检查长度与取值范围，并显示本卦与变卦的推导结果，供你核对。</span></li>
            <li><strong>规则</strong><span>动爻 0–6 条各对应一种读法，采朱熹《易学启蒙》七条，非唯一古法。</span></li>
          </ol>
          <div className="setup-privacy"><ShieldCheck size={16} /> 六爻与问题只留在当前页面，不上传服务器；只有当你在结果页发起 AI 解读时才会发往你指定的服务商。</div>
        </aside>
      </form>
      <p className="value-legend">
        {Object.entries(VALUE_INFO).map(([value, label]) => <span key={value}><strong>{value}</strong> {label}</span>)}
      </p>
    </div>
  )
}
