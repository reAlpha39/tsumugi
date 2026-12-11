import { getProject } from './api'
import { dropRead, primeRead, takeRead } from './primedReads'
import type { ProjectOut } from '../types'

const projectKey = (slug: string) => `project:${slug}`
let primedSlug: string | null = null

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
  primeRead(projectKey(slug), () => getProject(slug))
  primedSlug = slug
}

/** The primed read for this project, once; later reads go to the server again. */
export function takePrimedProject(slug: string): Promise<ProjectOut> | undefined {
  return takeRead<ProjectOut>(projectKey(slug))
}

/** Drops a primed read the shell never took (an address that opened no project page), so it is never handed over late. */
export function dropPrimedProject(): void {
  if (primedSlug !== null) dropRead(projectKey(primedSlug))
  primedSlug = null
}
