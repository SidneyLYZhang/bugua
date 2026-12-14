import { useState } from 'react'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { ArrowRight, Check, Layers3 } from 'lucide-react'
import { calculateYarrowChange, valueInfo } from '../lib/divination'
import type { YarrowChange } from '../lib/divination'
import { participatorySplit } from '../lib/random'
import { LineGlyph } from './HexagramFigure'
import StalkPile from './StalkPile'

const positions = ['初爻', '二爻', '三爻', '四爻', '五爻', '上爻']
const phaseNames = ['分二', '挂一', '揲四', '归奇'] as const
type Phase = 'split' | 'hang' | 'count' | 'return' | 'lineDone' | 'complete'

export default function YarrowRitual({ onComplete }: { onComplete: (values: number[]) => void }) {
  const [lineIndex, setLineIndex] = useState(0)
  const [changeIndex, setChangeIndex] = useState(0)
  const [currentCount, setCurrentCount] = useState(49)
  const [phase, setPhase] = useState<Phase>('split')
  const [draft, setDraft] = useState<YarrowChange | null>(null)
  const [changes, setChanges] = useState<YarrowChange[]>([])
  const [values, setValues] = useState<number[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const split = async (event: ReactMouseEvent<HTMLButtonElement>) => {
    setBusy(true)
    setError('')
    try {
      const left = await participatorySplit(event, currentCount, lineIndex, changeIndex)
      const next = calculateYarrowChange(currentCount, left, lineIndex, changeIndex)
      setDraft(next)
      setPhase('hang')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '分二失败，请重试。')
    } finally {
      setBusy(false)
    }
  }

  const finishChange = () => {
    if (!draft) return
    const nextChanges = [...changes, draft]
    setChanges(nextChanges)
    if (changeIndex < 2) {
      setCurrentCount(draft.remaining)
      setChangeIndex((index) => index + 1)
      setDraft(null)
      setPhase('split')
      return
    }
    const value = draft.remaining / 4
    if (![6, 7, 8, 9].includes(value)) {
      setError('三变后的余策未通过校验，请重新检查。')
      return
    }
    setValues((items) => [...items, value])
    setPhase(lineIndex === 5 ? 'complete' : 'lineDone')
  }

  const nextLine = () => {
    setLineIndex((index) => index + 1)
    setChangeIndex(0)
    setCurrentCount(49)
    setDraft(null)
    setPhase('split')
  }

  const currentValue = values[lineIndex]
  const completedChanges = changes.length
  const instruction = phase === 'split' ? `将${currentCount}根随手分为左右两堆。你的当次点击会参与决定分堆位置。`
    : phase === 'hang' && draft ? `左${draft.left}、右${draft.right}。从右堆取出一根，作为本变的挂一。`
    : phase === 'count' && draft ? `挂一后，左${draft.leftAfterHang}、右${draft.rightAfterHang}。分别以四根为一组数过。`
    : phase === 'return' && draft ? `左余${draft.leftRemainder}、右余${draft.rightRemainder}，加挂一一根，本变取出${draft.removed}根，剩${draft.remaining}根。`
    : '三变已定一爻。核对数值后，将四十九根复位，开始下一爻。'

  return (
    <div className="ritual-layout yarrow-ritual">
      <section className="ritual-stage">
        <div className="ritual-stage-head"><p className="eyebrow">蓍草揲蓍 · {phase === 'complete' ? '六爻已成' : `${positions[lineIndex]} · 第${changeIndex + 1}变`}</p><span>{completedChanges} / 18 变</span></div>
        <div className="yarrow-progress" aria-label={`十八变进度，已完成${completedChanges}变`}><span style={{ transform: `scaleX(${completedChanges / 18})` }} /></div>
        {phase !== 'lineDone' && phase !== 'complete' && <>
          <div className="four-phases">{phaseNames.map((name, index) => <span key={name} className={phase === (['split', 'hang', 'count', 'return'][index] as Phase) ? 'active' : ''}>{name}</span>)}</div>
          <div className="yarrow-instruction"><h3>{phase === 'split' ? '分而为二' : phase === 'hang' ? '挂一以象三' : phase === 'count' ? '揲之以四' : '归奇于扐'}</h3><p>{instruction}</p></div>
          <div className="stalk-workbench">
            {phase === 'split' && <><StalkPile count={currentCount} label="本变起始" /><StalkPile count={1} label="虚一不用" accent /></>}
            {phase === 'hang' && draft && <><StalkPile count={draft.left} label="左堆" /><StalkPile count={draft.right} label="右堆 · 将挂一" /></>}
            {phase === 'count' && draft && <><StalkPile count={draft.leftAfterHang} label="左堆 · 揲四" grouped /><StalkPile count={draft.rightAfterHang} label="右堆 · 揲四" grouped /><StalkPile count={1} label="挂一" accent /></>}
            {phase === 'return' && draft && <><StalkPile count={draft.remaining} label="过揲之策 · 入下一变" grouped /><StalkPile count={draft.removed} label={`挂扐 · ${draft.leftRemainder}+${draft.rightRemainder}+1`} accent /></>}
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="yarrow-actions">
            {phase === 'split' && <button className="ritual-action" onClick={split} disabled={busy}>{busy ? '正在分二……' : `随手分二 · 当前${currentCount}根`}<ArrowRight /></button>}
            {phase === 'hang' && <button className="ritual-action" onClick={() => setPhase('count')}>确认从右堆挂一<ArrowRight /></button>}
            {phase === 'count' && <button className="ritual-action" onClick={() => setPhase('return')}>确认两堆已以四揲数<ArrowRight /></button>}
            {phase === 'return' && <button className="ritual-action" onClick={finishChange}>归奇，完成第{changeIndex + 1}变<Check /></button>}
          </div>
        </>}
        {phase === 'lineDone' && <div className="line-complete" aria-live="polite"><p className="eyebrow">三变完成 · {positions[lineIndex]}</p><div><LineGlyph yang={currentValue === 7 || currentValue === 9} /><strong>{currentValue}</strong></div><h3>{valueInfo[currentValue as 6 | 7 | 8 | 9].name}</h3><p>余策 {draft?.remaining} ÷ 4 = {currentValue}。{valueInfo[currentValue as 6 | 7 | 8 | 9].description}。</p><button className="ritual-action" onClick={nextLine}>记下此爻，复位四十九根<ArrowRight /></button></div>}
        {phase === 'complete' && <div className="line-complete" aria-live="polite"><p className="eyebrow">十八变完成</p><div><LineGlyph yang={currentValue === 7 || currentValue === 9} /><strong>{currentValue}</strong></div><h3>上爻 · {valueInfo[currentValue as 6 | 7 | 8 | 9].name}</h3><p>六爻数值已经齐备：{values.join('、')}（从初爻到上爻）。</p><button className="ritual-action" onClick={() => onComplete(values)}>确认成卦，排卦寻辞<ArrowRight /></button></div>}
        <p className="random-note">每变均需你确认分二、挂一、揲四、归奇；每一爻结束后复位四十九根。整除时余四，不余零。</p>
      </section>
      <aside className="ritual-record">
        <div className="record-head"><h3>十八变记录</h3><span>第 {lineIndex + 1} / 6 爻</span></div>
        <div className="yarrow-values">{positions.map((position, index) => <div key={position} className={values[index] ? 'is-done' : index === lineIndex && phase !== 'complete' ? 'is-current' : ''}><span>{position}</span><strong>{values[index] || '—'}</strong><small>{values[index] ? valueInfo[values[index] as 6 | 7 | 8 | 9].name : index === lineIndex ? '进行中' : '未成'}</small></div>)}</div>
        {changes.length > 0 && <details className="change-log"><summary>核对每一变的数目（{changes.length}）</summary><div className="table-scroll"><table><thead><tr><th>爻 / 变</th><th>起始</th><th>分二</th><th>余数</th><th>取出</th><th>剩余</th></tr></thead><tbody>{changes.map((change) => <tr key={`${change.lineIndex}-${change.changeIndex}`}><td>{change.lineIndex + 1} / {change.changeIndex + 1}</td><td>{change.start}</td><td>{change.left}＋{change.right}</td><td>{change.leftRemainder}＋{change.rightRemainder}＋1</td><td>{change.removed}</td><td>{change.remaining}</td></tr>)}</tbody></table></div></details>}
        <div className="record-rule"><Layers3 size={17} /><p>初变取出数只能是五或九；后两变只能是四或八。三变后余策除以四，即得六、七、八、九。</p></div>
      </aside>
    </div>
  )
}
