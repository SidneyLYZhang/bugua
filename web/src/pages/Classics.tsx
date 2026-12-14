import { useMemo, useState } from 'react'
import { ArrowRight, Search } from 'lucide-react'
import { Link } from 'react-router'
import SectionHeading from '../components/SectionHeading'
import { hexagrams, treatises, trigramInfo } from '../lib/content'
import { byId } from '../lib/images.gen'

const bookPicture = byId.get('02_周易_宋刻本书影')?.src ?? 'img/content/02_周易_宋刻本书影.webp'

export default function Classics() {
  const [query, setQuery] = useState('')
  const [trigram, setTrigram] = useState('全部')
  const filtered = useMemo(() => hexagrams.filter((hex) => {
    const matchesQuery = `${hex.index} ${hex.name} ${hex.fullName} ${hex.judgment}`.includes(query.trim())
    const matchesTrigram = trigram === '全部' || hex.upper === trigram || hex.lower === trigram
    return matchesQuery && matchesTrigram
  }), [query, trigram])

  return (
    <div className="page-container classics-page">
      <SectionHeading
        eyebrow="经传全文 · 68 篇"
        title="六十四卦与易传"
        description="按通行卦序读经。每一卦保留卦辞、彖传、象传、爻辞；乾、坤另收文言。点入卦页可展开对应注疏与白话。"
        action={<Link to="/yizhuan/xici" className="text-link">直接读《系辞》<ArrowRight size={16} /></Link>}
      />
      <div className="classic-feature">
        <figure><img src={`./${bookPicture}`} alt="宋代《周易》刻本书影" /></figure>
        <div><span>文本底本</span><h2>从书页到可读、<br />可检、可对照的经文</h2><p>以项目整理语料为准，保留文本差异说明。图中宋刻《周易》藏于台北“国家图书馆”，图像属公有领域。</p></div>
      </div>
      <div className="filter-bar">
        <label className="filter-search"><Search size={18} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="输入卦名、序号或卦辞" aria-label="检索六十四卦" /></label>
        <div className="filter-chips" aria-label="按上下卦筛选">
          {['全部', ...trigramInfo.map((item) => item.name)].map((name) => <button key={name} className={trigram === name ? 'active' : ''} onClick={() => setTrigram(name)}>{name}</button>)}
        </div>
      </div>
      <p className="result-count">显示 {filtered.length} 卦{trigram !== '全部' ? ` · 含${trigram}卦` : ''}</p>
      <div className="hex-index-grid">
        {filtered.map((hex) => (
          <Link to={`/gua/${hex.index}`} key={hex.index} className="hex-index-item">
            <span className="hex-index-number">{String(hex.index).padStart(2, '0')}</span>
            <span className="hex-index-symbol" aria-hidden="true">{hex.symbol}</span>
            <span className="hex-index-name"><strong>{hex.name}</strong><small>{hex.fullName}</small></span>
            <span className="hex-index-trigram">{hex.upper}上{hex.lower}下</span>
          </Link>
        ))}
      </div>
      {filtered.length === 0 && <div className="empty-state"><Search size={28} /><p>未找到匹配卦名。可试试“乾”“泰”或“元亨”。</p><button onClick={() => { setQuery(''); setTrigram('全部') }}>清除筛选</button></div>}

      <section className="treatise-section">
        <div className="subsection-title"><p className="eyebrow">十翼选读</p><h2>四篇易传</h2><p>《系辞》分上下篇，与《说卦》《序卦》《杂卦》共同收入。</p></div>
        <div className="treatise-list">
          {treatises.map((item) => <Link to={`/yizhuan/${item.id}`} key={item.id}><strong>《{item.title}》</strong><p>{item.description}</p><ArrowRight /></Link>)}
        </div>
      </section>
    </div>
  )
}
