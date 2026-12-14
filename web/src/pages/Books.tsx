import { useState } from 'react'
import { ArrowRight, BookOpen } from 'lucide-react'
import { Link } from 'react-router'
import SectionHeading from '../components/SectionHeading'

interface Book {
  title: string
  author: string
  category: '入门' | '注疏' | '筮法' | '史学'
  reason: string
  notice: string
  related?: { label: string; to: string }
}

const books: Book[] = [
  { title: '周易译注', author: '黄寿祺、张善文', category: '入门', reason: '经文、注释与现代汉语译文相互对照，适合作为完整通读的第一本参考书。', notice: '先读卦爻辞，再看译文；不要让流畅的白话替代对关键字词的追问。', related: { label: '配合本站字词表', to: '/words' } },
  { title: '周易全解', author: '金景芳、吕绍纲', category: '入门', reason: '偏重义理阐释，行文系统，适合在通读经文之后建立整卦的理解框架。', notice: '义理说明是现代解释的一层，不宜直接等同于先秦占筮的原义。' },
  { title: '周易正义', author: '王弼、韩康伯注，孔颖达等疏', category: '注疏', reason: '本站注疏的主要底本。可见王弼的义理转向，也可看孔颖达如何逐句疏释并保存旧说。', notice: '疏体繁密，建议从本站已有白话对照片段入手，再回看原文。', related: { label: '检索 216 条注疏', to: '/notes' } },
  { title: '周易本义', author: '朱熹', category: '注疏', reason: '强调《易》本为卜筮之书，把卦爻辞重新放回占问语境，同时保留宋代理学的解释视野。', notice: '可与程颐《伊川易传》对读，观察“本义”与“义理”的不同重心。', related: { label: '读乾卦与文言', to: '/gua/1' } },
  { title: '伊川易传', author: '程颐', category: '注疏', reason: '以理释易的代表作。读“潜龙勿用”等爻辞时，重点落在人的处境、修养与进退。', notice: '适合追问经典如何指导修身，不适合作为占筮操作手册。' },
  { title: '易学启蒙', author: '朱熹', category: '筮法', reason: '《考变占》按动爻数量整理七条主读规则，是本站自动选择主读文本所采用的方案。', notice: '这七条是后世的系统化整理，不是先秦唯一无争议的实际断法。', related: { label: '查看揲蓍法全文', to: '/methods?method=yarrow' } },
  { title: '周易集注', author: '来知德', category: '注疏', reason: '以错、综等卦象关系解释经文，代表明代易学中别具一路的象数重构。', notice: '读之前先熟悉上下卦、阴阳爻与六十四卦次序，更容易跟上其图式。' },
  { title: '周易古经今注', author: '高亨', category: '注疏', reason: '重视古经文字训诂，适合用来检查望文生义或以后起观念覆盖古义的问题。', notice: '与现代译注本对读时，保留异说，不必强求每一句都只有一种答案。' },
  { title: '周易大传今注', author: '高亨', category: '注疏', reason: '将《彖》《象》《系辞》等易传作为相对独立的文献层次加以训释。', notice: '配合本站四篇易传阅读，注意经与传并非同一时期、同一性质的文本。', related: { label: '进入四篇易传', to: '/classic' } },
  { title: '经学历史', author: '皮锡瑞', category: '史学', reason: '从经学源流理解汉易、王弼注、孔颖达疏与清代考据之间的消长。', notice: '作者有自己的今文经学立场，宜将其看作学术史中的一种叙述。', related: { label: '读占卜历史小传', to: '/history' } },
]

export default function Books() {
  const [category, setCategory] = useState('全部')
  const filtered = category === '全部' ? books : books.filter((book) => book.category === category)
  return (
    <div className="page-container books-page">
      <SectionHeading eyebrow="书目导读 · 十种" title="从哪一本书继续" description="不列价格和版本变迁，只说明每本书在读经、注疏、筮法或学术史上的位置，以及读时最该留意的边界。" />
      <div className="book-intro"><BookOpen size={30} /><p><strong>建议次序</strong>先用现代译注通读一经，再选《周易正义》或《周易本义》深入；若关心起卦，读《易学启蒙》；若关心为何各家解释不同，再进入经学史。</p></div>
      <div className="filter-chips book-filters">{['全部', '入门', '注疏', '筮法', '史学'].map((item) => <button key={item} className={category === item ? 'active' : ''} onClick={() => setCategory(item)}>{item}</button>)}</div>
      <div className="book-list">
        {filtered.map((book, index) => <article key={book.title}>
          <span className="book-number">{String(index + 1).padStart(2, '0')}</span>
          <div className="book-title"><small>{book.category}</small><h2>《{book.title}》</h2><p>{book.author}</p></div>
          <div className="book-reason"><strong>为什么读</strong><p>{book.reason}</p></div>
          <div className="book-notice"><strong>读时留意</strong><p>{book.notice}</p>{book.related && <Link to={book.related.to} className="text-link">{book.related.label}<ArrowRight size={15} /></Link>}</div>
        </article>)}
      </div>
      <p className="book-footnote">版本选择可优先看整理者、底本与校勘说明；古籍有多个影印和点校本，此处不绑定某一仍在流通的版本。</p>
    </div>
  )
}
