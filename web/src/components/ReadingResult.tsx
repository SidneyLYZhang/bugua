import { useState } from 'react'
import { ArrowRight, Check, Copy, Download, RotateCcw } from 'lucide-react'
import { Link } from 'react-router'
import AIInterpreter from './AIInterpreter'
import HexagramFigure from './HexagramFigure'
import NoteBlock from './NoteBlock'
import { readingAsText, valueInfo } from '../lib/divination'
import type { DivinationMethod, Reading } from '../lib/divination'
import { copyText } from '../lib/clipboard'

const positions = ['初爻', '二爻', '三爻', '四爻', '五爻', '上爻']

export default function ReadingResult({ reading, question, method, onReset }: {
  reading: Reading
  question: string
  method: DivinationMethod
  onReset: () => void
}) {
  const [copied, setCopied] = useState(false)
  const fullText = readingAsText(reading, question, method)
  const download = () => {
    const blob = new Blob([fullText], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `观易_${reading.original.fullName}_${new Date().toISOString().slice(0, 10)}.txt`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="reading-result">
      <header className="result-hero">
        <p className="eyebrow">占筮记录 · {method === 'coin' ? '铜钱摇卦' : '蓍草揲蓍'}</p>
        <h1>{reading.original.fullName}{reading.moving.length > 0 && <span>之{reading.changed.name}</span>}</h1>
        <p className="result-question">所问：{question}</p>
        <div className="result-actions"><button onClick={async () => { await copyText(fullText); setCopied(true) }} className="secondary-button">{copied ? <Check size={16} /> : <Copy size={16} />}{copied ? '已复制记录' : '复制完整记录'}</button><button onClick={download} className="secondary-button"><Download size={16} />下载文本</button><button onClick={onReset} className="quiet-button"><RotateCcw size={15} />重新起卦</button></div>
      </header>

      <section className="hex-comparison">
        <div><p className="eyebrow">本卦 · 第 {reading.original.index} 卦</p><HexagramFigure lines={reading.original.lines} values={reading.values} label={reading.original.fullName} /><h2>{reading.original.fullName}</h2><p>{reading.original.upper}上{reading.original.lower}下 · {reading.original.upperNature}{reading.original.lowerNature}</p><Link to={`/gua/${reading.original.index}`} className="text-link">读全卦<ArrowRight size={15} /></Link></div>
        <div className="comparison-values">{reading.values.map((value, index) => <div key={index} className={value === 6 || value === 9 ? 'is-moving' : ''}><span>{positions[index]}</span><strong>{value}</strong><small>{valueInfo[value as 6 | 7 | 8 | 9].name}</small></div>)}</div>
        <div><p className="eyebrow">{reading.moving.length ? `变卦 · 第 ${reading.changed.index} 卦` : '六爻皆静'}</p><HexagramFigure lines={reading.changedLines} label={reading.moving.length ? reading.changed.fullName : '不另立变卦'} /><h2>{reading.moving.length ? reading.changed.fullName : '静守本卦'}</h2><p>{reading.moving.length ? `${reading.changed.upper}上${reading.changed.lower}下 · 仅变动老阴、老阳` : '没有老阴或老阳，主读本卦卦辞'}</p>{reading.moving.length > 0 && <Link to={`/gua/${reading.changed.index}`} className="text-link">读变卦<ArrowRight size={15} /></Link>}</div>
      </section>

      <section className="reading-rule"><span>主读规则</span><p>{reading.rule}</p><small>采用朱熹《易学启蒙·考变占》的后世整理方案，并非所有时代、所有流派唯一通用的断法。</small></section>

      <section className="primary-readings">
        <div className="subsection-title"><p className="eyebrow">9876 自动寻辞</p><h2>本次应读文本</h2><p>先读标为“主读”的条目，再参看其余文本。不要把变卦直接等同于必然未来。</p></div>
        {reading.targets.map((target) => <article key={`${target.hex.index}-${target.section}`} className={target.primary ? 'is-primary' : ''}>
          <header><div><p className="eyebrow">{target.primary ? '主读' : '参读'} · {target.title}</p><h3>{target.text}</h3></div><Link to={`/gua/${target.hex.index}`} aria-label={`打开${target.hex.fullName}`}><ArrowRight /></Link></header>
          {target.xiang && <blockquote>小象：{target.xiang}</blockquote>}
          {target.note ? <NoteBlock note={target.note} defaultOpen={target.primary} /> : <p className="no-note">本条暂无对应注疏；可进入全卦查看彖传、象传与其他注疏。</p>}
        </article>)}
      </section>

      <section className="result-original-context">
        <div><p className="eyebrow">本卦卦辞</p><blockquote>{reading.original.judgment}</blockquote></div>
        <div><p className="eyebrow">本卦象传</p><blockquote>{reading.original.xiang}</blockquote></div>
      </section>

      <AIInterpreter reading={reading} question={question} method={method} />
      <div className="reading-disclaimer"><strong>使用边界</strong><p>这是一份传统文本研读记录，不是科学预测。请把原文、传统解释与自己的现实联想分开；医疗、法律、投资等重大决定，应结合事实、专业意见与风险评估。</p></div>
    </div>
  )
}
