import { lazy, type ComponentType, type LazyExoticComponent } from 'react'

const RELOADED_AT = 'lazy-page-reloaded-at'
const RETRY_AFTER_MS = 10_000

/** After an update the file of a page not opened yet is gone, and a reload brings the new build. Never twice in a row. */
function reloadForNewBuild(error: unknown): Promise<never> {
  if (Date.now() - Number(sessionStorage.getItem(RELOADED_AT)) < RETRY_AFTER_MS) throw error
  sessionStorage.setItem(RELOADED_AT, String(Date.now()))
  location.reload()
  return new Promise(() => {}) // what is on screen stays until the reload
}

/** A page whose code loads when it is first opened. Needs a Suspense above it. */
export function lazyPage<P extends object>(load: () => Promise<ComponentType<P>>): LazyExoticComponent<ComponentType<P>> {
  return lazy(() => load().then((page) => ({ default: page }), reloadForNewBuild))
}
