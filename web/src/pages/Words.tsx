import { useMemo } from 'react'
import { BookOpen, ExternalLink, Search, Volume2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import SectionHeading from '../components/SectionHeading'
import { words } from '../lib/content'
import { normalizeSearch } from '../lib/search'

export default function Words() {
  const [params, setParams] = useSearchParams()
  const query = params.get('q') || ''
  const type = params.get('type') || '全部'
  const level = params.get('level') || '全部'
  const types = useMemo(() => ['全部', ...Array.from(new Set(words.flatMap((word) => word.types))).sort()], [])
  const filtered = useMemo(() => {
    const q = normalizeSearch(query)
    return words.filter((word) => {
      const haystack = normalizeSearch(`${word.char} ${word.traditional} ${word.context} ${word.note} ${word.readings.map((r) => `${r.pinyin} ${r.context} ${r.meaning}`).join(' ')}`)
      return (!q || haystack.includes(q)) && (type === '全部' || word.types.includes(type)) && (level === '全部' || word.level === level)
    })
  }, [query, type, level])
  const selected = filtered.find((word) => word.char === params.get('char')) || filtered[0]

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (!value || value === '全部') next.delete(key)
    else next.set(key, value)
    setParams(next)
  }

  return (
    <div className="page-container words-page">
      <SectionHeading eyebrow="字词音义 · 281 条" title="先辨字，再读辞" description="收多音、卦名、术语与易读错字。每条列出语境、释义和辨析；《说文》《康熙字典》材料按需展开。" />
      <div className="lexicon-toolbar">
        <label className="filter-search"><Search size={18} /><input value={query} onChange={(e) => update('q', e.target.value)} placeholder="查字、拼音、语境或释义" aria-label="检索字词" /></label>
        <div className="level-filter"><span>级别</span>{['全部', 'A', 'B', 'C'].map((item) => <button key={item} className={level === item ? 'active' : ''} onClick={() => update('level', item)}>{item}</button>)}</div>
      </div>
      <div className="filter-chips word-types">{types.map((item) => <button key={item} className={type === item ? 'active' : ''} onClick={() => update('type', item)}>{item}</button>)}</div>
      <p className="result-count">当前 {filtered.length} 条 · 拼音检索可省略声调</p>
      <div className="lexicon-layout">
        <div className="word-list" aria-label="字词结果">
          {filtered.map((word) => <button key={word.char} className={selected?.char === word.char ? 'active' : ''} onClick={() => update('char', word.char)}><strong>{word.char}</strong><span>{word.readings.map((reading) => reading.pinyin).join(' · ')}</span><small>{word.types.slice(0, 2).join('、')}</small></button>)}
          {filtered.length === 0 && <div className="empty-state"><Search size={26} /><p>没有匹配的字词。</p><button onClick={() => setParams({})}>清除全部筛选</button></div>}
        </div>
        {selected && (
          <article className="word-detail" key={selected.char}>
            <header><div className="word-character">{selected.char}</div><div><p className="eyebrow">{selected.traditional !== selected.char ? `繁体 · ${selected.traditional}` : '简繁同形'} · {selected.bucket}</p><h2>{selected.readings.map((reading) => reading.pinyin).join(' / ')}</h2><p>{selected.types.join(' · ')}</p></div></header>
            <section className="word-note"><Volume2 size={20} /><div><strong>读经辨析</strong><p>{selected.note}</p></div></section>
            <section><h3>分音释义</h3>{selected.readings.map((reading) => <div className="reading-row" key={`${reading.pinyin}-${reading.context}`}><strong>{reading.pinyin}</strong><div><p>{reading.meaning}</p><small>{reading.context}</small></div></div>)}</section>
            {selected.dict.modern && <section><h3>现代释义</h3><p>{selected.dict.modern}</p></section>}
            <details className="dictionary-fold"><summary>《说文解字》</summary><p>{selected.dict.shuowen || '本条未收《说文》材料。'}</p></details>
            <details className="dictionary-fold"><summary>《康熙字典》{selected.dict.truncated ? '（节录）' : ''}</summary><p>{selected.dict.kangxi || '本条未收《康熙字典》材料。'}</p></details>
            <footer>
              {/^\d{2}_/.test(selected.file) && <Link to={`/gua/${Number(selected.file.slice(0, 2))}`} className="text-link"><BookOpen size={15} />前往{selected.file.replace(/^\d+_|\.md/g, '')}卦</Link>}
              {selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer" className="source-link">汉典原页<ExternalLink size={14} /></a>}
            </footer>
          </article>
        )}
      </div>
    </div>
  )
}
