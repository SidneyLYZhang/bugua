import { ArrowRight, BookMarked, ChevronRight, CircleDot, History, Search, WholeWord } from 'lucide-react'
import { Link } from 'react-router'
import HexagramFigure from '../components/HexagramFigure'
import { hexagrams } from '../lib/content'
import { byId } from '../lib/images.gen'

// 宋刻本书影统一走 tools/build_images.py 的产物，不再另存一份 public/images。
const bookPicture = byId.get('02_周易_宋刻本书影')?.src ?? 'img/content/02_周易_宋刻本书影.webp'

export default function Home() {
  const now = new Date()
  const day = Math.floor((now.getTime() - new Date(now.getFullYear(), 0, 0).getTime()) / 86400000)
  const studyHex = hexagrams[day % 64]

  return (
    <div className="home-page">
      <section className="home-hero">
        <div className="hero-copy">
          <p className="eyebrow">THE CLASSIC OF CHANGES · 观易</p>
          <h1>读其辞，<br /><span>观其变。</span></h1>
          <p className="hero-intro">从六十四卦原文出发，对照传统注疏与字词音义；再以铜钱或蓍草，亲手走完一遍占筮的次序。</p>
          <div className="hero-actions">
            <Link className="primary-button" to="/gua/1">从乾卦读起<ArrowRight size={17} /></Link>
            <Link className="text-link" to="/methods">先认识两种筮法<ChevronRight size={16} /></Link>
          </div>
          <div className="hero-footnote"><span>全部文献随站点本地加载</span><span>起卦记录不经过服务器</span></div>
        </div>
        <div className="hero-artifact">
          <figure className="book-image-wrap">
            <img src={`./${bookPicture}`} alt="宋代《周易》刻本书影，页上可见乾卦卦画与经文" />
            <figcaption><span>宋刻《周易》书影</span><span>公有领域 · Wikimedia Commons</span></figcaption>
          </figure>
          <div className="hero-hex" aria-hidden="true"><HexagramFigure lines={[1, 1, 1, 1, 1, 1]} compact /><strong>乾</strong><span>元亨利贞</span></div>
          <span className="artifact-index">壹 / 六十四</span>
        </div>
      </section>

      <section className="home-stats" aria-label="站点内容统计">
        <div><strong>64</strong><span>卦全文</span></div>
        <div><strong>384</strong><span>爻辞</span></div>
        <div><strong>216</strong><span>条注疏</span></div>
        <div><strong>281</strong><span>条字词</span></div>
        <div><strong>18</strong><span>变成一卦</span></div>
      </section>

      <section className="home-path">
        <div className="path-heading">
          <p className="eyebrow">研读次序</p>
          <h2>一座可以反复回来的<br />周易书房</h2>
          <p>不把经文压缩成吉凶签语。先读文本，再看前人怎样解释，最后才把问题带回自己的处境。</p>
        </div>
        <div className="path-links">
          <Link to="/classic"><BookMarked /><span><strong>读经典</strong><small>六十四卦、系辞、说卦、序卦、杂卦</small></span><ArrowRight /></Link>
          <Link to="/words"><WholeWord /><span><strong>辨字词</strong><small>多音、通假、卦名，附《说文》《康熙字典》</small></span><ArrowRight /></Link>
          <Link to="/notes"><Search /><span><strong>对注疏</strong><small>王弼、韩康伯、孔颖达，原注与白话并置</small></span><ArrowRight /></Link>
          <Link to="/divination"><CircleDot /><span><strong>亲起卦</strong><small>每次操作由你确认，9876 自动寻卦寻辞</small></span><ArrowRight /></Link>
          <Link to="/history"><History /><span><strong>观历史</strong><small>从龟卜与蓍筮，到义理、图书与考据</small></span><ArrowRight /></Link>
        </div>
      </section>

      <section className="daily-study">
        <div className="daily-figure"><HexagramFigure lines={studyHex.lines} label={`${studyHex.upperNature}${studyHex.lowerNature} · ${studyHex.name}`} /></div>
        <div className="daily-copy">
          <p className="eyebrow">今日研读 · 第 {studyHex.index} 卦</p>
          <h2>{studyHex.fullName}</h2>
          <blockquote>{studyHex.judgment}</blockquote>
          <p>{studyHex.xiang}</p>
          <Link className="text-link" to={`/gua/${studyHex.index}`}>打开这一卦的经文与注疏<ArrowRight size={16} /></Link>
        </div>
        <div className="daily-aside"><span>不是每日运势</span><p>此处只按日期轮换一篇经典，作为每日阅读的入口，不作任何占断。</p></div>
      </section>

      <section className="home-principle">
        <p>“君子居则观其象而玩其辞，<br />动则观其变而玩其占。”</p>
        <div><strong>《系辞上》</strong><span>观易所做的是文献整理、程序演算与文本对照。传统占筮没有可靠的科学预测效力；重大决定仍应依据事实与专业意见。</span></div>
      </section>
    </div>
  )
}
