import { useMemo, useState } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { ArrowUpRight, FileText, Search, X } from 'lucide-react'
import { Link } from 'react-router'
import { hexagrams, notes, treatises, words } from '../lib/content'

interface SearchItem {
  to: string
  title: string
  meta: string
  excerpt: string
}

const quickLinks: SearchItem[] = [
  { to: '/gua/1', title: '乾为天', meta: '第一卦', excerpt: '乾：元亨。利贞。' },
  { to: '/yizhuan/xici', title: '系辞', meta: '易传', excerpt: '一阴一阳之谓道；大衍之数五十，其用四十有九。' },
  { to: '/methods?method=coin', title: '铜钱摇卦', meta: '筮法', excerpt: '三枚铜钱，六次投掷，自下而上成卦。' },
  { to: '/methods?method=yarrow', title: '蓍草揲蓍', meta: '筮法', excerpt: '分二、挂一、揲四、归奇，十八变而成卦。' },
]

export default function SearchDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [query, setQuery] = useState('')
  const results = useMemo(() => {
    const q = query.trim().toLocaleLowerCase()
    if (!q) return quickLinks
    const found: SearchItem[] = []
    hexagrams.forEach((hex) => {
      const haystack = `${hex.name} ${hex.fullName} ${hex.judgment} ${hex.yao.map((yao) => yao.text).join(' ')}`.toLocaleLowerCase()
      if (haystack.includes(q)) found.push({
        to: `/gua/${hex.index}`, title: hex.fullName, meta: `第${hex.index}卦 · ${hex.upperNature}${hex.lowerNature}`,
        excerpt: hex.judgment,
      })
    })
    treatises.forEach((item) => {
      if (`${item.title} ${item.description} ${item.raw}`.toLocaleLowerCase().includes(q)) found.push({
        to: `/yizhuan/${item.id}`, title: item.title, meta: '易传', excerpt: item.description,
      })
    })
    words.forEach((word) => {
      const haystack = `${word.char} ${word.traditional} ${word.context} ${word.note} ${word.readings.map((r) => `${r.pinyin} ${r.meaning}`).join(' ')}`.toLocaleLowerCase()
      if (haystack.includes(q)) found.push({
        to: `/words?char=${encodeURIComponent(word.char)}`, title: `${word.char} · ${word.readings.map((r) => r.pinyin).join(' / ')}`,
        meta: `字词 · ${word.types.join('、')}`, excerpt: word.note || word.context,
      })
    })
    notes.forEach((note) => {
      if (`${note.id} ${note.quote} ${note.source} ${note.source_ref} ${note.note_translation}`.toLocaleLowerCase().includes(q)) found.push({
        to: `/notes?item=${note.id}`, title: note.quote, meta: `${note.id} · ${note.source}`,
        excerpt: note.quote_translation || note.note_translation.slice(0, 100),
      })
    })
    return found.slice(0, 18)
  }, [query])

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="search-dialog" onOpenAutoFocus={() => setQuery('')}>
          <Dialog.Title className="sr-only">全站检索</Dialog.Title>
          <Dialog.Description className="sr-only">输入卦名、经文、字词、拼音或注疏编号，选择结果前往对应页面。</Dialog.Description>
          <div className="search-input-row">
            <Search size={20} aria-hidden="true" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="查一卦、一句话、一个字或注疏编号……"
              aria-label="全站检索"
              autoFocus
            />
            <Dialog.Close className="icon-button" aria-label="关闭检索"><X size={19} /></Dialog.Close>
          </div>
          <div className="search-caption">{query ? `找到 ${results.length} 条可直接前往的结果` : '从此处开始'}</div>
          <div className="search-results">
            {results.map((item, index) => (
              <Link key={`${item.to}-${index}`} to={item.to} className="search-result" onClick={() => onOpenChange(false)}>
                <FileText size={18} aria-hidden="true" />
                <span><strong>{item.title}</strong><small>{item.meta}</small><em>{item.excerpt}</em></span>
                <ArrowUpRight size={17} aria-hidden="true" />
              </Link>
            ))}
            {results.length === 0 && (
              <div className="empty-state"><Search size={28} /><p>没有匹配内容。试试卦名、原文短句、拼音或 A0004 这样的注疏编号。</p></div>
            )}
          </div>
          <div className="search-footer"><kbd>ESC</kbd> 关闭 <span>检索范围：六十四卦、四篇易传、281 条字词、216 条注疏</span></div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
