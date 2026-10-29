import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { LineLink } from '../common/LineLink'

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const TRAVERSAL = /(^|\/)\.\.(\/|$|\?|#)/

/**
 * The model's text as nodes: `#<id>` (up to 15 digits, like the All lines search) links to the line, and a path
 * under this project, bare or as `[label](path)`, is a router link. Anything else stays text: no HTML, no bold,
 * and no link to another project or site (a foreign markdown link shows its label and its raw URL).
 */
export function linkify(text: string, slug: string): ReactNode[] {
  const prefix = `/p/${slug}/`
  const inside = (href: string) => href.startsWith(prefix) && href.length > prefix.length && !TRAVERSAL.test(href)
  const pattern = new RegExp(
    `\\[([^\\]]*)\\]\\(([^)\\s]*)\\)|#(\\d{1,15})(?!\\d)|(?<![\\w/:.])(${escape(prefix)}[^\\s<>()\\[\\]]*[^\\s<>()\\[\\].,;:!?])`,
    'g',
  )
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(pattern)) {
    const [whole, label, href, id, path] = match
    const bare = path !== undefined
    if (!bare && id === undefined && !inside(href)) {
      // leave a foreign markdown link as `label (url)` text
      out.push(text.slice(last, match.index), `${label} (${href})`)
    } else {
      out.push(text.slice(last, match.index))
      if (id !== undefined) out.push(<LineLink key={match.index} slug={slug} id={Number(id)} />)
      else {
        const to = bare ? path : href
        out.push(<Link key={match.index} to={to} className="text-indigo hover:underline">{bare ? path : label || to}</Link>)
      }
    }
    last = match.index + whole.length
  }
  out.push(text.slice(last))
  return out.filter((node) => node !== '')
}
