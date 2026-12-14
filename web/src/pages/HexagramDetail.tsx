import { useState } from 'react'
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, Minus, Plus } from 'lucide-react'
import { Link, useParams } from 'react-router'
import HexagramFigure from '../components/HexagramFigure'
import MarkdownView from '../components/MarkdownView'
import NoteBlock from '../components/NoteBlock'
import { getHexagram, getNoteForSection, getNotesForFile, words } from '../lib/content'

export default function HexagramDetail() {
  const params = useParams()
  const index = Number(params.index)
  const hex = Number.isInteger(index) && index >= 1 && index <= 64 ? getHexagram(index) : undefined
  const [fontSize, setFontSize] = useState(1)
  const [view, setView] = useState<'structured' | 'raw'>('structured')
  const [showNotes, setShowNotes] = useState(true)

  if (!hex) return <div className="empty-state page-container"><h1>没有找到这一卦</h1><Link to="/classic">返回六十四卦</Link></div>
  const hexNotes = getNotesForFile(hex.file)
  const relatedWords = words.filter((word) => word.file === hex.file).slice(0, 8)
  const judgmentNote = getNoteForSection(hex.file, '卦辞')
  const wenyanNote = getNoteForSection(hex.file, '文言')

  return (
    <div className="hex-detail-page">
      <div className="reader-topline">
        <Link to="/classic" className="text-link"><ArrowLeft size={16} />返回六十四卦</Link>
        <div className="reader-controls" aria-label="阅读设置">
          <button onClick={() => setFontSize((size) => Math.max(0, size - 1))} disabled={fontSize === 0} aria-label="减小正文字号"><Minus size={16} /></button>
          <span>字级 {fontSize + 1}</span>
          <button onClick={() => setFontSize((size) => Math.min(2, size + 1))} disabled={fontSize === 2} aria-label="增大正文字号"><Plus size={16} /></button>
          <button className={showNotes ? 'active' : ''} onClick={() => setShowNotes((value) => !value)} aria-pressed={showNotes}>注疏对照</button>
        </div>
      </div>
      <div className="hex-reader-layout">
        <aside className="hex-sidebar">
          <p className="eyebrow">第 {String(hex.index).padStart(2, '0')} 卦</p>
          <div className="hex-sidebar-symbol" aria-hidden="true">{hex.symbol}</div>
          <h1>{hex.name}</h1>
          <p className="hex-fullname">{hex.fullName}</p>
          <HexagramFigure lines={hex.lines} label={`${hex.upper}上${hex.lower}下`} />
          <dl className="hex-meta">
            <div><dt>上卦 · 外卦</dt><dd>{hex.upper} · {hex.upperNature}</dd></div>
            <div><dt>下卦 · 内卦</dt><dd>{hex.lower} · {hex.lowerNature}</dd></div>
            <div><dt>本站注疏</dt><dd>{hexNotes.length} 条</dd></div>
          </dl>
          {relatedWords.length > 0 && <div className="related-words"><strong>本卦字词</strong><div>{relatedWords.map((word) => <Link key={word.char} to={`/words?char=${encodeURIComponent(word.char)}`}>{word.char}<small>{word.readings[0]?.pinyin}</small></Link>)}</div></div>}
        </aside>

        <article className={`classic-reader reader-size-${fontSize}`}>
          <div className="reader-view-tabs" role="tablist" aria-label="阅读方式">
            <button role="tab" aria-selected={view === 'structured'} className={view === 'structured' ? 'active' : ''} onClick={() => setView('structured')}>分节研读</button>
            <button role="tab" aria-selected={view === 'raw'} className={view === 'raw' ? 'active' : ''} onClick={() => setView('raw')}>整篇原文</button>
          </div>
          {view === 'raw' ? <MarkdownView>{hex.raw}</MarkdownView> : (
            <>
              <section className="reader-section judgment-section">
                <h2>卦辞</h2><p className="classic-primary">{hex.judgment}</p>
                {showNotes && judgmentNote && <NoteBlock note={judgmentNote} />}
              </section>
              <section className="reader-section"><h2>彖传</h2>{hex.tuan.split(/\n\n+/).map((p, i) => <p key={i}>{p}</p>)}</section>
              <section className="reader-section"><h2>象传</h2><p className="classic-emphasis">{hex.xiang}</p></section>
              <section className="reader-section yao-section">
                <h2>爻辞</h2>
                {hex.yao.map((yao) => {
                  const note = getNoteForSection(hex.file, `爻辞·${yao.name}`)
                  return <div className="yao-entry" key={yao.name}><h3>{yao.name}</h3><p className="classic-primary">{yao.text}</p><blockquote><strong>小象</strong>：{yao.xiang}</blockquote>{showNotes && note && <NoteBlock note={note} />}</div>
                })}
              </section>
              {hex.wenyan && <section className="reader-section"><h2>文言</h2>{hex.wenyan.split(/\n\n+/).map((p, i) => <p key={i}>{p}</p>)}{showNotes && wenyanNote && <NoteBlock note={wenyanNote} />}</section>}
            </>
          )}
          <nav className="reader-pagination" aria-label="前后卦">
            {hex.index > 1 ? <Link to={`/gua/${hex.index - 1}`}><ChevronLeft />上一卦<small>{getHexagram(hex.index - 1).fullName}</small></Link> : <span />}
            {hex.index < 64 ? <Link to={`/gua/${hex.index + 1}`}>下一卦<small>{getHexagram(hex.index + 1).fullName}</small><ChevronRight /></Link> : <Link to="/yizhuan/xici">继续读《系辞》<ArrowRight /></Link>}
          </nav>
        </article>
      </div>
    </div>
  )
}
