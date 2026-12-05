import { useEffect, useRef, type JSX } from 'react'
import { guideBlocks } from './styleGuideText'

/** `[block, line]` of the last line equal (trimmed) to each highlighted rule. */
function marked(blocks: string[][], highlight: string[]): Set<string> {
  const found = new Set<string>()
  for (const rule of highlight) {
    const want = rule.trim()
    for (let b = blocks.length - 1; b >= 0; b--) {
      const l = blocks[b].findLastIndex((line) => line.trim() === want)
      if (l < 0) continue
      found.add(`${b}:${l}`)
      break
    }
  }
  return found
}

/** The guide as stored: one paragraph per block, line breaks kept. Highlighted rules arrive with a flash and a scroll. */
export function GuideText({ text, highlight }: { text: string; highlight: string[] }): JSX.Element {
  const root = useRef<HTMLDivElement>(null)
  const key = highlight.join('\n')
  useEffect(() => {
    if (!key) return
    const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    root.current?.querySelector('.ref-arrived')?.scrollIntoView?.({ block: 'center', behavior: reduced ? 'auto' : 'smooth' })
  }, [key, text])

  const blocks = guideBlocks(text)
  if (blocks.length === 0) return <p className="text-body text-muted">No style guide yet</p>
  const lines = blocks.map((block) => block.split('\n'))
  const hits = marked(lines, highlight)
  return (
    <div ref={root}>
      {lines.map((blockLines, b) => (
        <p key={b} className={`whitespace-pre-wrap text-body text-ink ${b > 0 ? 'mt-5' : ''}`}>
          {blockLines.map((line, l) => (
            <span key={l}>
              {l > 0 && '\n'}
              {hits.has(`${b}:${l}`) ? <span className="ref-arrived">{line}</span> : line}
            </span>
          ))}
        </p>
      ))}
    </div>
  )
}
