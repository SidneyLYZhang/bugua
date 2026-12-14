import { ExternalLink } from 'lucide-react'
import type { NoteEntry } from '../lib/content'

export default function NoteBlock({ note, defaultOpen = false }: { note: NoteEntry; defaultOpen?: boolean }) {
  return (
    <details className="note-fold" open={defaultOpen}>
      <summary><span>{note.source}</span><small>{note.id} · {note.source_ref}</small></summary>
      <div className="note-fold-content">
        {note.quote_translation && <div className="quote-translation"><strong>原句直译</strong><p>{note.quote_translation}</p></div>}
        <div><strong>注疏原文</strong><p>{note.note}</p></div>
        {note.note_translation && <div className="note-vernacular"><strong>注疏白话</strong><p>{note.note_translation}</p></div>}
        {note.text_variant && <div className="text-variant"><strong>文本差异</strong><p>{note.text_variant}</p></div>}
        {note.source_url && <a href={note.source_url} target="_blank" rel="noreferrer" className="source-link">前往原始出处<ExternalLink size={14} /></a>}
      </div>
    </details>
  )
}
