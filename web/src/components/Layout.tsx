import { useEffect, useState } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { ArrowUp, BookOpen, Info, Menu, Search, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import SearchDialog from './SearchDialog'

const navigation = [
  { to: '/classic', label: '经典', en: 'CLASSIC' },
  { to: '/words', label: '字词', en: 'WORDS' },
  { to: '/notes', label: '注疏', en: 'NOTES' },
  { to: '/methods', label: '方法', en: 'METHOD' },
  { to: '/history', label: '历史', en: 'HISTORY' },
  { to: '/books', label: '书目', en: 'BOOKS' },
]

const routeNames: Record<string, string> = {
  '/': '总览', '/classic': '经典', '/words': '字词', '/notes': '注疏', '/methods': '方法',
  '/divination': '起卦', '/history': '历史', '/books': '书目', '/about': '关于',
}

export default function Layout() {
  const location = useLocation()
  const [searchOpen, setSearchOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [showTop, setShowTop] = useState(false)
  const basePath = location.pathname.startsWith('/gua/') ? '/classic'
    : location.pathname.startsWith('/yizhuan/') ? '/classic' : location.pathname

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' })
    const title = routeNames[basePath] || (location.pathname.startsWith('/gua/') ? '卦爻研读' : '观易')
    document.title = `${title}｜观易·周易学习与占筮`
  }, [location.pathname, basePath])

  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearchOpen(true)
      }
    }
    const scroll = () => setShowTop(window.scrollY > 640)
    window.addEventListener('keydown', keydown)
    window.addEventListener('scroll', scroll, { passive: true })
    return () => {
      window.removeEventListener('keydown', keydown)
      window.removeEventListener('scroll', scroll)
    }
  }, [])

  return (
    <div className="site-shell">
      <a className="skip-link" href="#main-content">跳至正文</a>
      <header className="topbar">
        <Link to="/" className="brand" aria-label="观易首页">
          <span className="brand-seal" aria-hidden="true">观<br />易</span>
          <span className="brand-type"><strong>观易</strong><small>周易学习与占筮</small></span>
        </Link>
        <nav className="desktop-nav" aria-label="主导航">
          {navigation.map((item) => (
            <NavLink key={item.to} to={item.to} className={basePath === item.to ? 'active' : ''}>{item.label}</NavLink>
          ))}
        </nav>
        <div className="topbar-actions">
          <button className="search-trigger" onClick={() => setSearchOpen(true)} aria-label="打开全站检索">
            <Search size={18} /><span>检索</span><kbd>Ctrl K</kbd>
          </button>
          <Link to="/divination" className="primary-button start-button">开始起卦</Link>
          <Dialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
            <Dialog.Trigger asChild><button className="icon-button menu-trigger" aria-label="打开导航"><Menu /></button></Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="dialog-overlay" />
              <Dialog.Content className="mobile-menu">
                <div className="mobile-menu-head">
                  <Dialog.Title>观易 · 导航</Dialog.Title>
                  <Dialog.Description className="sr-only">前往经典、字词、注疏、方法、历史、书目与起卦页面。</Dialog.Description>
                  <Dialog.Close className="icon-button" aria-label="关闭导航"><X /></Dialog.Close>
                </div>
                <nav aria-label="移动端导航">
                  <NavLink to="/" onClick={() => setMenuOpen(false)}>总览<small>HOME</small></NavLink>
                  {navigation.map((item) => <NavLink to={item.to} key={item.to} onClick={() => setMenuOpen(false)}>{item.label}<small>{item.en}</small></NavLink>)}
                  <NavLink to="/divination" onClick={() => setMenuOpen(false)}>起卦<small>DIVINATION</small></NavLink>
                  <NavLink to="/about" onClick={() => setMenuOpen(false)}>关于<small>ABOUT</small></NavLink>
                </nav>
                <button className="mobile-search" onClick={() => { setMenuOpen(false); setSearchOpen(true) }}><Search size={18} />检索全部文献</button>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        </div>
      </header>

      <aside className="edge-rail edge-left" aria-hidden="true"><span>{routeNames[basePath] || '卦爻研读'}</span><i /></aside>
      <aside className="edge-rail edge-right" aria-hidden="true"><span>GUAN YI · THE CLASSIC OF CHANGES</span><i /></aside>

      <main id="main-content" className="main-content"><Outlet /></main>

      <footer className="site-footer">
        <div className="footer-mark"><span className="brand-seal">观<br />易</span><p>观象玩辞，反观其身。<br />一处研读《周易》的安静所在。</p></div>
        <div className="footer-links">
          <div><strong>研读</strong><Link to="/classic">六十四卦与易传</Link><Link to="/words">字词音义</Link><Link to="/notes">传统注疏</Link></div>
          <div><strong>实践</strong><Link to="/methods">两种筮法</Link><Link to="/divination">参与式起卦</Link><Link to="/history">占卜历史</Link></div>
          <div><strong>站点</strong><Link to="/books">书目推荐</Link><Link to="/about">版权与隐私</Link><button onClick={() => setSearchOpen(true)}>全站检索</button></div>
        </div>
        <div className="footer-bottom"><span>观易 · 文献研读与自我反思工具</span><span><BookOpen size={14} /> 内容完整入库，可离线阅读 <Info size={14} /> 不作预测效力承诺</span></div>
      </footer>

      {showTop && <button className="back-to-top" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} aria-label="回到顶部"><ArrowUp /></button>}
      <SearchDialog open={searchOpen} onOpenChange={setSearchOpen} />
    </div>
  )
}
