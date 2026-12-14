import { useState } from 'react'
import { DEFAULT_PAGE_SIZE, PAGE_SIZES } from './paging'

function stored(key: string): number {
  try {
    const size = Number(localStorage.getItem(key))
    return (PAGE_SIZES as readonly number[]).includes(size) ? size : DEFAULT_PAGE_SIZE
  } catch {
    return DEFAULT_PAGE_SIZE // storage refused: page at the default
  }
}

/** Rows per page of a list, remembered per browser under `storageKey`. */
export function usePageSize(storageKey: string): [number, (size: number) => void] {
  const [size, setSize] = useState(() => stored(storageKey))
  function choose(next: number) {
    setSize(next)
    try {
      localStorage.setItem(storageKey, String(next))
    } catch {
      // storage refused: the choice lasts until the page is left
    }
  }
  return [size, choose]
}
