import { useState } from 'react'
import { ExternalLink } from 'lucide-react'
import Figure from '../components/Figure'
import MarkdownView from '../components/MarkdownView'
import SectionHeading from '../components/SectionHeading'
import { historyContent } from '../lib/content'
import { byChapter, byId } from '../lib/images.gen'

const bone = byId.get('01_牛肩胛骨卜辞_宾组')
const bonePicture = bone?.src ?? 'img/content/01_牛肩胛骨卜辞_宾组.webp'
const boneAlt = bone?.alt || '刻有商代卜辞的牛肩胛骨'
const boneCredit = bone ? `${bone.license} · ${bone.credit}` : '来源见版权页'

const chapters = historyContent.historyText.split(/(?=^## )/m).map((raw, index) => {
  const heading = raw.match(/^##\s+(.+)$/m)?.[1] || '导言'
  return { id: `history-${index}`, raw, heading }
})

const CHAPTER_NUMBERS: Record<string, number> = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7 }

/** 「第一章　龟与蓍，起点」→ 1；「导言」→ 0（对应封面图那一组）。 */
function chapterNumber(heading: string): number {
  const matched = heading.match(/^第([一二三四五六七])章/)
  if (!matched) return 0
  return CHAPTER_NUMBERS[matched[1]] ?? 0
}

type HistoryTab = 'history' | 'timeline' | 'sources'

export default function History() {
  const [tab, setTab] = useState<HistoryTab>('history')
  return (
    <div className="page-container history-page">
      <SectionHeading eyebrow="中国占卜历史小传 · 七章" title="从龟与蓍，到图书与考据" description="不问灵验，只看古人留下了什么文本、如何实践、怎样理解。完整收入小传、年表、术语对照与逐条征引台账。" />
      <figure className="history-hero-image"><img src={`./${bonePicture}`} alt={boneAlt} width={1185} height={1240} /><figcaption><span>商代刻辞卜骨 · 宾组，武丁时期</span><span>{boneCredit}</span></figcaption></figure>
      <div className="history-tabs" role="tablist" aria-label="历史资料">
        <button role="tab" aria-selected={tab === 'history'} className={tab === 'history' ? 'active' : ''} onClick={() => setTab('history')}>历史小传</button>
        <button role="tab" aria-selected={tab === 'timeline'} className={tab === 'timeline' ? 'active' : ''} onClick={() => setTab('timeline')}>年表与术语</button>
        <button role="tab" aria-selected={tab === 'sources'} className={tab === 'sources' ? 'active' : ''} onClick={() => setTab('sources')}>征引文献台账</button>
      </div>
      {tab === 'history' && <div className="history-layout">
        <aside className="chapter-nav"><strong>篇章</strong>{chapters.map((chapter) => <button key={chapter.id} onClick={() => document.getElementById(chapter.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>{chapter.heading}</button>)}<a href="https://commons.wikimedia.org/wiki/File:Shang_Inscribed_Ox_Scapula_(for_divination).jpg" target="_blank" rel="noreferrer">卜骨图像出处<ExternalLink size={13} /></a></aside>
        <article className="history-reader">{chapters.map((chapter) => {
          const pictures = byChapter[chapterNumber(chapter.heading)] || []
          // 每章最多配两图，避免正文被插图打碎。
          const shown = pictures.slice(0, 2)
          return (
            <section id={chapter.id} key={chapter.id}>
              <MarkdownView>{chapter.raw}</MarkdownView>
              {shown.length > 0 && (
                <div className="chapter-pictures">
                  {shown.map((picture) => <Figure key={picture.id} picture={picture} />)}
                </div>
              )}
            </section>
          )
        })}</article>
      </div>}
      {tab === 'timeline' && <MarkdownView className="history-document">{historyContent.timelineText}</MarkdownView>}
      {tab === 'sources' && <MarkdownView className="history-document sources-document">{historyContent.sourcesText}</MarkdownView>}
    </div>
  )
}
