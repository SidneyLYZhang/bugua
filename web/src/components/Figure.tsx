import type { Picture } from '../lib/images.gen'

/**
 * 配图组件。CC BY-SA 的图必须署名，故这里统一渲染出处与许可，
 * 而不是让每个页面各自手写一行图注——漏署名的风险太高。
 */
export default function Figure({
  picture,
  variant = 'content',
  caption,
}: {
  picture: Picture
  variant?: 'content' | 'hero' | 'thumb'
  caption?: string
}) {
  const needsCredit = picture.license === 'CC BY-SA 4.0'
  return (
    <figure className={`picture picture-${variant}`}>
      <img
        src={`./${picture.src}`}
        alt={picture.alt}
        width={picture.width}
        height={picture.height}
        loading={variant === 'hero' ? 'eager' : 'lazy'}
        decoding="async"
      />
      <figcaption>
        <span>{caption || picture.alt}</span>
        <span className="picture-credit">
          {needsCredit ? `${picture.license} · ` : ''}
          {picture.author ? `${picture.author} · ` : ''}
          {picture.credit || '来源见版权页'}
          {picture.source ? (
            <>
              {' · '}
              <a href={picture.source} target="_blank" rel="noreferrer">Commons 原页</a>
            </>
          ) : null}
        </span>
      </figcaption>
    </figure>
  )
}
