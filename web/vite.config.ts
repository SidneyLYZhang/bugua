import path from 'node:path'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

const rootDir = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  base: './',
  plugins: [
    react(),
    VitePWA({
      strategies: 'generateSW',
      registerType: 'autoUpdate',
      injectRegister: 'auto',
      includeAssets: ['icons/icon-192.png', 'icons/icon-512.png'],
      manifest: {
        name: '观易·周易学习与占筮',
        short_name: '观易',
        description: '周易原文、注疏、字词与两种参与式占筮工具。',
        theme_color: '#151122',
        background_color: '#f4eee2',
        display: 'standalone',
        lang: 'zh-CN',
        start_url: './',
        icons: [
          { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any maskable' },
          { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' },
        ],
      },
      workbox: {
        // 三份数据的 chunk 合计约 860 KB（gzip 后 226 KB），若进 precache，
        // 手机首次访问就要把字词库与注疏库全下完，直接拖垮首屏。
        // 故排除出预缓存，改用下方 runtimeCaching 在该路由首次访问时缓存。
        globPatterns: ['**/*.{js,css,webp,png,json}'],
        // 配图合计 2.85 MiB，同样不能进预缓存：改由下方 runtimeCaching 在
        // 图片真正被浏览到、进入视口时才缓存。
        globIgnores: ['**/data-*.js', '**/img/**'],
        navigateFallback: null,
        maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        cleanupOutdatedCaches: true,
        clientsClaim: true,
        skipWaiting: true,
        runtimeCaching: [{
          urlPattern: /\/assets\/data-[^/]+\.js$/,
          handler: 'CacheFirst',
          options: {
            cacheName: 'guanyi-datasets',
            expiration: { maxEntries: 8, maxAgeSeconds: 60 * 60 * 24 * 90 },
          },
        }, {
          urlPattern: /\/img\/.+\.(webp|svg|png)$/,
          handler: 'CacheFirst',
          options: {
            cacheName: 'guanyi-pictures',
            expiration: { maxEntries: 64, maxAgeSeconds: 60 * 60 * 24 * 180 },
          },
        }, {
          urlPattern: ({ request }) => request.mode === 'navigate',
          handler: 'NetworkFirst',
          options: {
            cacheName: 'guanyi-pages',
            networkTimeoutSeconds: 3,
            expiration: { maxEntries: 8, maxAgeSeconds: 60 * 60 * 24 * 30 },
          },
        }],
      },
    }),
  ],
  server: { port: 3000 },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/data/hexagrams.json')) return 'data-hexagrams'
          if (id.includes('/data/notes.json')) return 'data-notes'
          if (id.includes('/data/words.json')) return 'data-words'
          if (id.includes('/src/content/')) return 'classic-content'
          if (/node_modules\/(?:react-markdown|remark-gfm|remark-parse|micromark|mdast-util|unified|unist-util|vfile)/.test(id)) return 'markdown-engine'
        },
      },
    },
  },
  resolve: {
    alias: {
      '@data': path.resolve(rootDir, '../data'),
      '@': path.resolve(rootDir, './src'),
    },
  },
})
