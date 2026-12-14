import { Link, Route, Routes } from 'react-router'
import Layout from './components/Layout'
import About from './pages/About'
import Books from './pages/Books'
import Classics from './pages/Classics'
import Divination from './pages/Divination'
import HexagramDetail from './pages/HexagramDetail'
import History from './pages/History'
import Home from './pages/Home'
import ManualRead from './pages/ManualRead'
import Methods from './pages/Methods'
import Notes from './pages/Notes'
import TreatiseDetail from './pages/TreatiseDetail'
import Words from './pages/Words'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/classic" element={<Classics />} />
        <Route path="/gua/:index" element={<HexagramDetail />} />
        <Route path="/yizhuan/:id" element={<TreatiseDetail />} />
        <Route path="/words" element={<Words />} />
        <Route path="/notes" element={<Notes />} />
        <Route path="/methods" element={<Methods />} />
        <Route path="/divination" element={<Divination />} />
        <Route path="/read" element={<ManualRead />} />
        <Route path="/history" element={<History />} />
        <Route path="/books" element={<Books />} />
        <Route path="/about" element={<About />} />
        <Route path="*" element={<div className="page-container not-found"><p className="eyebrow">404 · 未济</p><h1>此处没有成卦</h1><p>这个地址不存在。回到总览，或从六十四卦重新开始。</p><Link to="/" className="primary-button">回到观易</Link><Link to="/classic" className="text-link">查看经典目录</Link></div>} />
      </Route>
    </Routes>
  )
}
