import { Streamdown, defaultRehypePlugins, type Components } from 'streamdown'
import './markdown.css'

const rehypePlugins = [defaultRehypePlugins.sanitize, defaultRehypePlugins.harden]

function webUrl(value: string | undefined) {
  if (!value) return undefined
  try {
    const url = new URL(value)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : undefined
  } catch {
    return undefined
  }
}

const components: Components = {
  a({ children, href }) {
    if (href?.startsWith('#')) return <a href={href}>{children}</a>
    const url = webUrl(href)
    return url ? (
      <a href={url} target="_blank" rel="noreferrer">
        {children}
      </a>
    ) : (
      <>{children}</>
    )
  },
  img({ alt, src }) {
    // 模型给出的图片按链接呈现，用户点击时再打开外部资源。
    const url = webUrl(src)
    return url ? (
      <a href={url} target="_blank" rel="noreferrer">
        {alt || '查看图片'}
      </a>
    ) : (
      <>{alt}</>
    )
  },
}

export function AssistantMarkdown({
  content,
  streaming = false,
  className = '',
}: {
  content: string
  streaming?: boolean
  className?: string
}) {
  return (
    <Streamdown
      className={`assistant-markdown ${className}`}
      mode={streaming ? 'streaming' : 'static'}
      isAnimating={streaming}
      controls={false}
      components={components}
      rehypePlugins={rehypePlugins}
      skipHtml
    >
      {content}
    </Streamdown>
  )
}
