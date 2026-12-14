export default function StalkPile({ count, label, grouped = false, accent = false }: {
  count: number
  label: string
  grouped?: boolean
  accent?: boolean
}) {
  return (
    <div className={`stalk-pile ${grouped ? 'is-grouped' : ''} ${accent ? 'is-accent' : ''}`}>
      <div className="stalks" aria-hidden="true">{Array.from({ length: count }, (_, index) => <i key={index} />)}</div>
      <p><span>{label}</span><strong>{count}</strong></p>
    </div>
  )
}
