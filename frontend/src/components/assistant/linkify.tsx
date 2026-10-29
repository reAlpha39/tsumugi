import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'
import { LineLink } from '../common/LineLink'

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const ODD_ESCAPE = /\\|%2e|%5c/i // a backslash or an encoded dot is read as a path separator or dot-segment by browsers

/**
 * The model's text as nodes: `#<id>` (up to 15 digits, like the All lines search) links to the line, and a path
 * under this project, bare or as `[label](path)`, is a router link. Anything else stays text: no HTML,
 * and no link to another project or site (a foreign markdown link shows its label and its raw URL).
 */
export function linkify(text: string, slug: string): ReactNode[] {
  const prefix = `/p/${slug}/`
  const inside = (href: string) => {
    if (!href.startsWith(prefix) || ODD_ESCAPE.test(href)) return false
    const { pathname } = new URL(href, 'http://x') // what the browser would open, dot-segments resolved
    return pathname.startsWith(prefix) && pathname.length > prefix.length
  }
  const pattern = new RegExp(
    `\\[([^\\]]*)\\]\\(([^)\\s]*)\\)|#(\\d{1,15})(?!\\d)|(?<![\\w/:.])(${escape(prefix)}[^\\s<>()\\[\\]]*[^\\s<>()\\[\\].,;:!?])`,
    'g',
  )
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(pattern)) {
    const [whole, label, href, id, path] = match
    const bare = path !== undefined
    out.push(text.slice(last, match.index))
    if (id !== undefined) out.push(<LineLink key={match.index} slug={slug} id={Number(id)} />)
    else if (!inside(bare ? path : href)) out.push(bare ? path : `${label} (${href})`) // shown as text, never a link
    else {
      const to = bare ? path : href
      out.push(<Link key={match.index} to={to} className="text-indigo hover:underline">{bare ? path : label || to}</Link>)
    }
    last = match.index + whole.length
  }
  out.push(text.slice(last))
  return out.filter((node) => node !== '')
}

/** `linkify`, plus `**text**` as <strong> (the model's markdown habit). Only that pair; an unmatched `**` stays text. */
export function linkifyBold(text: string, slug: string): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(/\*\*([^*\n]+)\*\*/g)) {
    out.push(<Fragment key={`t${match.index}`}>{linkify(text.slice(last, match.index), slug)}</Fragment>)
    out.push(<strong key={`b${match.index}`}>{linkify(match[1], slug)}</strong>)
    last = match.index + match[0].length
  }
  out.push(<Fragment key="end">{linkify(text.slice(last), slug)}</Fragment>)
  return out
}
