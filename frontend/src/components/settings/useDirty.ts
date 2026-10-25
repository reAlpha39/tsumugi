import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'

export function useReportDirty(dirty: boolean, onDirtyChange?: (dirty: boolean) => void): void {
  const cbRef = useRef(onDirtyChange)

  useLayoutEffect(() => {
    cbRef.current = onDirtyChange
  })

  useLayoutEffect(() => {
    cbRef.current?.(dirty)
  }, [dirty])

  useEffect(() => {
    return () => {
      cbRef.current?.(false)
    }
  }, [])
}

export function useBaseline<T>(draft: T): { dirty: boolean; markSaved: (saved: T) => void } {
  const [baseline, setBaseline] = useState(() => JSON.stringify(draft))
  const current = JSON.stringify(draft)
  const dirty = current !== baseline

  const markSaved = useCallback((saved: T) => {
    setBaseline(JSON.stringify(saved))
  }, [])

  return { dirty, markSaved }
}
