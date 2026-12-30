import { lazy, type ComponentType, type LazyExoticComponent } from 'react'
import { matchPath } from 'react-router'

const RELOADED_AT = 'lazy-page-reloaded-at'
const RETRY_AFTER_MS = 10_000

/** After an update the file of a page not opened yet is gone, and a reload brings the new build. Never twice in a row. */
function reloadForNewBuild(error: unknown): Promise<never> {
  if (Date.now() - Number(sessionStorage.getItem(RELOADED_AT)) < RETRY_AFTER_MS) throw error
  sessionStorage.setItem(RELOADED_AT, String(Date.now()))
  location.reload()
  return new Promise(() => {}) // what is on screen stays until the reload
}

/** A promise that has already answered, for `lazy`: with a real one it always shows the placeholder first. */
const answered = <T>(value: T) => ({ then: (done: (value: T) => void) => done(value) }) as unknown as Promise<T>

/**
 * A page whose code loads when it is first opened. Needs a Suspense above it.
 * At an address in `openAt` the code loads with the app instead, so the page is there when the data is. Without this the
 * empty placeholder shows for a moment, and React then holds the finished page back until 300 ms have passed.
 */
export function lazyPage<P extends object>(load: () => Promise<ComponentType<P>>, ...openAt: string[]): LazyExoticComponent<ComponentType<P>> {
  let loaded: ComponentType<P> | null = null
  const early = openAt.some((path) => matchPath(path, location.pathname)) ? load() : null
  early?.then((page) => { loaded = page }, () => {}) // a failure is dealt with when the page is shown
  return lazy(() => (loaded ? answered({ default: loaded }) : (early ?? load()).then((page) => ({ default: page }), reloadForNewBuild)))
}
