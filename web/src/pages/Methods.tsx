import { useState } from 'react'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { ArrowRight, Check, RotateCcw } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import MarkdownView from '../components/MarkdownView'
import SectionHeading from '../components/SectionHeading'
import StalkPile from '../components/StalkPile'
import { methodTexts } from '../lib/content'
import { valueInfo } from '../lib/divination'
import type { CoinToss } from '../lib/divination'
import { participatoryCoinToss } from '../lib/random'

function CoinLesson() {
  const [toss, setToss] = useState<CoinToss | null>(null)
  const [busy, setBusy] = useState(false)
  const practice = async (event: ReactMouseEvent<HTMLButtonElement>) => {
    setBusy(true)
    const result = await participatoryCoinToss(event, 0)
    setToss(result)
    setBusy(false)
  }
  return (
    <div className="lesson-lab">
      <p className="eyebrow">程序辅助学习 · 一掷</p>
      <h3>先看清 6、7、8、9 怎样出现</h3>
      <p>字记二，背记三。这里只练习一掷，不计入正式起卦。</p>
      <div className="practice-coins" aria-live="polite">
        {(toss?.coins || ['字', '背', '字']).map((coin, index) => <span key={index} className={toss ? 'is-set' : ''}>{coin}<small>{coin === '背' ? 3 : 2}</small></span>)}
      </div>
      {toss && <div className="lesson-result"><strong>{toss.value} · {valueInfo[toss.value].name}</strong><p>{valueInfo[toss.value].description}。正式起卦时，第一次结果放在最下面的初爻。</p></div>}
      <button className="secondary-button" onClick={practice} disabled={busy}>{busy ? '正在生成……' : toss ? '再练习一掷' : '试掷一次'}<ArrowRight size={16} /></button>
    </div>
  )
}

const lessonStages = [
  { title: '五十取一', instruction: '五十根中取出一根，虚一不用。本变实际运算四十九根。', button: '确认四十九根，开始分二' },
  { title: '分二', instruction: '示例随手分为左二十四、右二十五。两堆不必相等。', button: '确认分二，准备挂一' },
  { title: '挂一', instruction: '从右堆取出一根，右堆由二十五变为二十四。', button: '确认挂一，以四揲数' },
  { title: '揲四', instruction: '左二十四、右二十四都能被四整除。整除时余数记四，不记零。', button: '确认左余四、右余四' },
  { title: '归奇', instruction: '挂一的一根，加左余四、右余四，共取出九根；四十九减九，余四十。第一变校验通过。', button: '完成这一变' },
]

function YarrowLesson() {
  const [stage, setStage] = useState(0)
  const [done, setDone] = useState(false)
  const current = lessonStages[stage]
  const next = () => {
    if (stage === lessonStages.length - 1) setDone(true)
    else setStage((value) => value + 1)
  }
  const reset = () => { setStage(0); setDone(false) }
  return (
    <div className="lesson-lab yarrow-lesson">
      <p className="eyebrow">程序辅助学习 · 一变</p>
      <h3>{done ? '第一变完成：49 → 40' : current.title}</h3>
      <p>{done ? '第一变取出九根，符合“不五则九”。下一变从四十根开始，仍要分二、挂一、揲四、归奇。' : current.instruction}</p>
      <div className="lesson-stalks">
        {!done && stage === 0 && <><StalkPile count={49} label="运算之策" /><StalkPile count={1} label="虚一" accent /></>}
        {!done && stage === 1 && <><StalkPile count={24} label="左堆" /><StalkPile count={25} label="右堆" /></>}
        {!done && stage === 2 && <><StalkPile count={24} label="左堆" /><StalkPile count={24} label="右堆挂一后" /><StalkPile count={1} label="挂一" accent /></>}
        {!done && stage === 3 && <><StalkPile count={24} label="左 · 余四" grouped /><StalkPile count={24} label="右 · 余四" grouped /><StalkPile count={1} label="挂一" accent /></>}
        {(done || stage === 4) && <><StalkPile count={40} label="本变后剩余" grouped /><StalkPile count={9} label="挂扐之策" accent /></>}
      </div>
      <div className="lesson-progress"><span style={{ transform: `scaleX(${(done ? 5 : stage + 1) / 5})` }} /></div>
      {done ? <button className="secondary-button" onClick={reset}><RotateCcw size={16} />重新演练一变</button> : <button className="secondary-button" onClick={next}>{current.button}<Check size={16} /></button>}
    </div>
  )
}

export default function Methods() {
  const [params, setParams] = useSearchParams()
  const method = params.get('method') === 'yarrow' ? 'yarrow' : 'coin'
  const isCoin = method === 'coin'
  return (
    <div className="page-container methods-page">
      <SectionHeading eyebrow="筮法学习 · 两种路径" title="工具不同，经文相通" description="铜钱法简明，蓍草法保存了更完整的传统操作。两者成卦后都回到同一套卦爻辞；本站不把卦爻辞法与六爻纳甲法混用。" />
      <div className="method-switch" role="tablist" aria-label="选择筮法">
        <button role="tab" aria-selected={isCoin} className={isCoin ? 'active' : ''} onClick={() => setParams({ method: 'coin' })}><span>三钱 · 六掷</span><strong>铜钱摇卦</strong><small>适合入门与快速记录</small></button>
        <button role="tab" aria-selected={!isCoin} className={!isCoin ? 'active' : ''} onClick={() => setParams({ method: 'yarrow' })}><span>四营 · 十八变</span><strong>蓍草揲蓍</strong><small>逐步复原传统筮仪</small></button>
      </div>
      <section className="method-learning">
        <div className="method-learning-copy"><p className="eyebrow">先学，再起</p><h2>{isCoin ? '把一掷弄明白' : '把一变做完整'}</h2><p>{isCoin ? '通过一次不入卦的练习，看清三枚硬币如何相加，以及什么情况下成为动爻。' : '跟随资料中的同一组示例数字，确认分二、挂一、揲四、归奇如何衔接。'}</p><Link to={`/divination?method=${method}`} className="primary-button">学习后进入正式起卦<ArrowRight size={16} /></Link></div>
        {isCoin ? <CoinLesson /> : <YarrowLesson />}
      </section>
      <article className="method-article"><MarkdownView>{isCoin ? methodTexts.coin : methodTexts.yarrow}</MarkdownView></article>
    </div>
  )
}
