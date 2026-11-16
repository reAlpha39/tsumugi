import { useLayoutEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'

function readId(value: string | null): number | null {
  if (!value || !/^\d+$/.test(value)) return null
  const id = Number(value)
  return Number.isSafeInteger(id) && id > 0 ? id : null
}

export function useScriptsUrl() {
  const [params, setParams] = useSearchParams()
  // The latest params, so two updates in one event both land (the second would otherwise start from stale params).
  const current = useRef(params)
  useLayoutEffect(() => { current.current = params }, [params])

  function update(key: string, value: string, clearLine = false) {
    const next = new URLSearchParams(current.current)
    if (value) next.set(key, value)
    else next.delete(key)
    if (clearLine) next.delete('line')
    current.current = next
    setParams(next, { replace: key === 'q' })
  }

  return {
    fileId: readId(params.get('file')),
    q: params.get('q') ?? '',
    lineId: readId(params.get('line')),
    setFile: (id: number | null) => update('file', id === null ? '' : String(id)),
    setQuery: (q: string) => update('q', q, true),
    setLine: (id: number | null) => update('line', id === null ? '' : String(id)),
  }
}
