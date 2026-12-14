import { useMemo } from 'react'
import { ArrowRight, ExternalLink, Search } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import SectionHeading from '../components/SectionHeading'
import { notes, treatises } from '../lib/content'
import { normalizeSearch } from '../lib/search'

function sourcePath(file: string) {
  if (/^\d{2}_/.test(file)) return `/gua/${Number(file.slice(0, 2))}`
  const treatise = treatises.find((item) => item.file === file)
  return treatise ? `/yizhuan/${treatise.id}` : '/classic'
}

export default function Notes() {
  const [params, setParams] = useSearchParams()
  const query = params.get('q') || ''
  const source = params.get('source') || '全部'
  const filtered = useMemo(() => {
    const q = normalizeSearch(query)
    return notes.filter((note) => {
      const text = normalizeSearch(`${note.id} ${note.quote} ${note.source} ${note.source_ref} ${note.note} ${note.note_translation} ${note.quote_translation}`)
      return (!q || text.includes(q)) && (source === '全部' || note.source === source)
    })
  }, [query, source])
  const selected = filtered.find((note) => note.id === params.get('item')) || filtered[0]
  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (!value || value === '全部') next.delete(key); else next.set(key, value)
    setParams(next)
  }

  return (
    <div className="page-container notes-page">
      <SectionHeading eyebrow="传统注疏 · 216 条" title="看前人如何读易" description="王弼注、韩康伯注与孔颖达疏并置。每条包含原句、注疏原文、白话、原句直译及文本差异，可回到经传上下文。" />
      <div className="notes-toolbar">
        <label className="filter-search"><Search size={18} /><input value={query} onChange={(e) => update('q', e.target.value)} placeholder="查原句、白话、出处或 A0004" aria-label="检索注疏" /></label>
        <div className="filter-chips">{['全部', '王弼注', '韩康伯注', '孔颖达疏'].map((item) => <button key={item} className={source === item ? 'active' : ''} onClick={() => update('source', item)}>{item}</button>)}</div>
      </div>
      <p className="result-count">当前 {filtered.length} 条 · 六十四卦与四传统一索引</p>
      <div className="notes-layout">
        <div className="notes-list" aria-label="注疏检索结果">
          {filtered.map((note) => <button key={note.id} className={selected?.id === note.id ? 'active' : ''} onClick={() => update('item', note.id)}><span><strong>{note.quote}</strong><small>{note.file.replace('.md', '')} · {note.section}</small></span><em>{note.source}<br />{note.id}</em></button>)}
          {filtered.length === 0 && <div className="empty-state"><Search size={26} /><p>没有匹配的注疏。</p><button onClick={() => setParams({})}>清除全部筛选</button></div>}
        </div>
        {selected && <article className="note-detail" key={selected.id}>
          <header><p className="eyebrow">{selected.id} · {selected.section}</p><h2>{selected.quote}</h2><p>{selected.source}｜{selected.source_ref}</p></header>
          {selected.quote_translation && <section className="note-translation"><h3>原句直译</h3><p>{selected.quote_translation}</p></section>}
          <section><h3>注疏原文</h3><p>{selected.note}</p></section>
          {selected.note_translation && <section className="note-vernacular"><h3>注疏白话</h3><p>{selected.note_translation}</p></section>}
          {selected.text_variant && <section className="text-variant"><h3>文本差异</h3><p>{selected.text_variant}</p></section>}
          <div className="note-tags">{selected.tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
          <footer><Link to={sourcePath(selected.file)} className="primary-button">回到经传上下文<ArrowRight size={16} /></Link>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer" className="source-link">在线原始出处<ExternalLink size={14} /></a>}</footer>
        </article>}
      </div>
    </div>
  )
}
