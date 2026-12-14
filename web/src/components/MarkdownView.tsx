import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Link } from 'react-router'

export default function MarkdownView({ children, className = '' }: { children: string; className?: string }) {
  return (
    <div className={`markdown-body ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a({ href = '', children }) {
            const hexMatch = href.match(/^(\d{2})_.*\.md$/)
            if (hexMatch) return <Link to={`/gua/${Number(hexMatch[1])}`}>{children}</Link>
            if (href.startsWith('#')) return <a href={href}>{children}</a>
            return <a href={href} target="_blank" rel="noreferrer">{children}<span className="external-mark">↗</span></a>
          },
          table({ children }) {
            return <div className="table-scroll"><table>{children}</table></div>
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}
