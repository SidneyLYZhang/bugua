import type { ReactNode } from 'react'

export default function SectionHeading({ eyebrow, title, description, action }: {
  eyebrow: string
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <header className="section-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        {description && <p className="section-intro">{description}</p>}
      </div>
      {action && <div className="section-action">{action}</div>}
    </header>
  )
}
