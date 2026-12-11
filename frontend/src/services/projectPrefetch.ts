import { getProject } from './api'
import type { ProjectOut } from '../types'

let primed: { slug: string; read: Promise<ProjectOut> } | null = null

/**
 * On a project page, starts reading the project while the session check is still on the wire, so the shell does not
 * wait one more round trip after it. A `?token=` link reads nothing: its session cookie does not exist yet.
 */
export function primeProjectFromUrl(pathname: string, search: string): void {
  if (new URLSearchParams(search).has('token')) return
  const match = /^\/p\/([^/]+)/.exec(pathname)
  if (!match) return
  let slug: string
  try {
    slug = decodeURIComponent(match[1])
  } catch {
    return // a malformed address: the shell reports it as usual
  }
  const read = getProject(slug)
  read.catch(() => undefined) // a read nobody takes must not surface as an unhandled rejection
  primed = { slug, read }
}

/** The primed read for this project, once; later reads go to the server again. */
export function takePrimedProject(slug: string): Promise<ProjectOut> | undefined {
  if (primed?.slug !== slug) return undefined
  const { read } = primed
  primed = null
  return read
}
