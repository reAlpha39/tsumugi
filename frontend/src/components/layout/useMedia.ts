import { useCallback, useSyncExternalStore } from 'react'

/** Whether the window matches, followed live; `fallback` where there is no matchMedia (jsdom). */
export function useMedia(query: string, fallback: boolean): boolean {
  const subscribe = useCallback((onChange: () => void) => {
    const list = window.matchMedia?.(query)
    list?.addEventListener('change', onChange)
    return () => list?.removeEventListener('change', onChange)
  }, [query])
  return useSyncExternalStore(subscribe, () => window.matchMedia?.(query).matches ?? fallback)
}
