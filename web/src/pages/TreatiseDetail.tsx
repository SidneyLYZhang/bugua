import { useState } from 'react'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { Link, useParams } from 'react-router'
import MarkdownView from '../components/MarkdownView'
import NoteBlock from '../components/NoteBlock'
import { getNotesForFile, treatises } from '../lib/content'

export default function TreatiseDetail() {
  const { id } = useParams()
  const treatise = treatises.find((item) => item.id === id)
  const [tab, setTab] = useState<'text' | 'notes'>('text')
  if (!treatise) return <div className="empty-state page-container"><h1>没有找到这篇易传</h1><Link to="/classic">返回经典目录</Link></div>
  const notes = getNotesForFile(treatise.file)
  const currentIndex = treatises.findIndex((item) => item.id === id)
  const next = treatises[currentIndex + 1]

  return (
    <div className="page-container treatise-page">
      <Link to="/classic" className="text-link"><ArrowLeft size={16} />返回经典目录</Link>
      <header className="treatise-header"><p className="eyebrow">易传 · 十翼</p><h1>{treatise.title}</h1><p>{treatise.description}</p></header>
      <div className="reader-view-tabs" role="tablist" aria-label="易传阅读方式">
        <button role="tab" aria-selected={tab === 'text'} className={tab === 'text' ? 'active' : ''} onClick={() => setTab('text')}>原文</button>
        <button role="tab" aria-selected={tab === 'notes'} className={tab === 'notes' ? 'active' : ''} onClick={() => setTab('notes')}>对应注疏（{notes.length}）</button>
      </div>
      {tab === 'text' ? <MarkdownView className="treatise-reader">{treatise.raw}</MarkdownView> : (
        <div className="treatise-notes">{notes.map((note) => <section key={note.id}><p className="note-context">{note.section} · {note.quote}</p><NoteBlock note={note} defaultOpen /></section>)}</div>
      )}
      <div className="reader-pagination"><Link to="/classic"><ArrowLeft />经典目录</Link>{next ? <Link to={`/yizhuan/${next.id}`}>下一篇<small>{next.title}</small><ArrowRight /></Link> : <Link to="/methods">继续了解筮法<ArrowRight /></Link>}</div>
    </div>
  )
}
