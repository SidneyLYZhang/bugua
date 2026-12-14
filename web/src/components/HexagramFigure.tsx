import { valueInfo } from '../lib/divination'

export function LineGlyph({ yang, broken = false }: { yang: boolean; broken?: boolean }) {
  const isBroken = broken || !yang
  return (
    <span className={`line-glyph ${isBroken ? 'is-broken' : ''}`} aria-hidden="true">
      <i /><i />
    </span>
  )
}

interface HexagramFigureProps {
  lines: number[]
  values?: number[]
  label?: string
  compact?: boolean
  changedLines?: number[]
}

export default function HexagramFigure({ lines, values, label, compact = false, changedLines }: HexagramFigureProps) {
  return (
    <figure className={`hex-figure ${compact ? 'is-compact' : ''}`} aria-label={label || '六爻卦象，自上而下展示'}>
      <div className="hex-lines">
        {[5, 4, 3, 2, 1, 0].map((index) => {
          const value = values?.[index] as 6 | 7 | 8 | 9 | undefined
          const moving = value === 6 || value === 9
          return (
            <div className={`hex-line-row ${moving ? 'is-moving' : ''}`} key={index}>
              <LineGlyph yang={lines[index] === 1} />
              {value && <span className="hex-value">{value}{moving ? ' · 动' : ''}</span>}
              {changedLines && moving && (
                <>
                  <span className="change-arrow" aria-hidden="true">→</span>
                  <LineGlyph yang={changedLines[index] === 1} />
                </>
              )}
            </div>
          )
        })}
      </div>
      {label && <figcaption>{label}</figcaption>}
      {values && (
        <span className="sr-only">从初爻到上爻：{values.map((value) => `${value}，${valueInfo[value as 6 | 7 | 8 | 9].name}`).join('；')}</span>
      )}
    </figure>
  )
}
