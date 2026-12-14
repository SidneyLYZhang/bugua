import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
import './index.css'
import App from './App.tsx'

async function seedNavigationCache() {
  if (!('serviceWorker' in navigator) || !('caches' in window)) return
  try {
    const registration = await navigator.serviceWorker.ready
    if (!registration.active) return
    const url = `${window.location.pathname}${window.location.search}`
    const response = await fetch(url, { cache: 'no-cache' })
    if (!response.ok) return
    const cache = await caches.open('guanyi-pages')
    await cache.put(url, response)
  } catch {
    // 首次访问尚未联网时，保留现有页面；后续在线导航会正常补齐缓存。
  }
}

if (import.meta.env.PROD) void seedNavigationCache()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <HashRouter>
      <App />
    </HashRouter>
  </StrictMode>,
)
