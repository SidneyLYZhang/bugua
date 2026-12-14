import { useState } from 'react'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { ArrowRight, RotateCcw, Undo2 } from 'lucide-react'
import { valueInfo } from '../lib/divination'
import type { CoinToss } from '../lib/divination'
import { participatoryCoinToss } from '../lib/random'
import { LineGlyph } from './HexagramFigure'

const positions = ['初爻', '二爻', '三爻', '四爻', '五爻', '上爻']

export default function CoinRitual({ onComplete }: { onComplete: (values: number[]) => void }) {
  const [tosses, setTosses] = useState<CoinToss[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const toss = async (event: ReactMouseEvent<HTMLButtonElement>) => {
    if (busy || tosses.length >= 6) return
    setBusy(true)
    setError('')
    try {
      const result = await participatoryCoinToss(event, tosses.length)
      if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        await new Promise((resolve) => setTimeout(resolve, 360))
      }
      setTosses((items) => [...items, result])
    } catch {
      setError('本次随机数生成失败，请再试一次。')
    } finally {
      setBusy(false)
    }
  }
  const latest = tosses[tosses.length - 1]
  const values = tosses.map((item) => item.value)

  return (
    <div className="ritual-layout coin-ritual">
      <section className="ritual-stage">
        <div className="ritual-stage-head"><p className="eyebrow">铜钱摇卦 · 第 {Math.min(tosses.length + 1, 6)} 掷</p><span>{tosses.length} / 6</span></div>
        <div className={`coin-table ${busy ? 'is-tossing' : ''}`} aria-live="polite">
          {(busy ? ['字', '背', '字'] : latest?.coins || ['字', '背', '字']).map((coin, index) => (
            <div className={`coin coin-${index}`} key={index}><span>{coin}</span><small>{coin === '背' ? '背 · 三' : '字 · 二'}</small></div>
          ))}
        </div>
        {latest && !busy ? <div className="toss-explanation"><strong>{positions[tosses.length - 1]}得 {latest.value} · {valueInfo[latest.value].name}</strong><p>{latest.coins.join('、')}，相加为 {latest.value}。{valueInfo[latest.value].description}。</p></div> : <div className="toss-explanation"><strong>{tosses.length === 0 ? '从初爻开始' : '准备下一掷'}</strong><p>点击下面的按钮，以你的当次操作参与生成三枚铜钱的结果。</p></div>}
        {error && <p className="form-error" role="alert">{error}</p>}
        {tosses.length < 6 ? <button className="ritual-action" onClick={toss} disabled={busy}>{busy ? '铜钱落定中……' : `摇第${tosses.length + 1}次，记入${positions[tosses.length]}`}<ArrowRight /></button> : <button className="ritual-action" onClick={() => onComplete(values)}>确认六爻，排卦寻辞<ArrowRight /></button>}
        <p className="random-note">每一掷都结合当次点击的时间、指针信息与浏览器安全随机数。没有预置结果，也不能回改成指定卦。</p>
      </section>
      <aside className="ritual-record">
        <div className="record-head"><h3>六爻记录</h3><span>自下而上</span></div>
        <div className="partial-hex">
          {[5, 4, 3, 2, 1, 0].map((index) => {
            const item = tosses[index]
            return <div key={index} className={item ? 'is-done' : ''}><span>{positions[index]}</span>{item ? <><LineGlyph yang={item.value === 7 || item.value === 9} /><strong>{item.value}</strong><small>{valueInfo[item.value].moving ? '动' : '静'}</small></> : <><i className="empty-line" /><em>待掷</em></>}</div>
          })}
        </div>
        <ol className="toss-history">{tosses.map((item, index) => <li key={item.at}><span>{positions[index]}</span><strong>{item.coins.join(' · ')}</strong><em>= {item.value}</em></li>)}</ol>
        {tosses.length > 0 && <button className="quiet-button" onClick={() => setTosses((items) => items.slice(0, -1))} disabled={busy}><Undo2 size={15} />撤销上一掷</button>}
        <div className="record-rule"><RotateCcw size={17} /><p>第一掷永远是最下面的初爻，第六掷是最上面的上爻。撤销后可重新投掷当前爻。</p></div>
      </aside>
    </div>
  )
}
