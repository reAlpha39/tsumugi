import { useEffect } from 'react'

/** Names the browser tab: the page, then what it belongs to (the project, or the app outside a project). */
export function usePageTitle(page: string, owner = 'Tsumugi'): void {
  useEffect(() => {
    document.title = `${page} · ${owner}`
  }, [page, owner])
}
