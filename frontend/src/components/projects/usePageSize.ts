import { useState } from 'react'
import { DEFAULT_PAGE_SIZE, PAGE_SIZES } from './projectList'

const KEY = 'tsumugi.projects.pageSize'

function stored(): number {
  try {
    const size = Number(localStorage.getItem(KEY))
    return (PAGE_SIZES as readonly number[]).includes(size) ? size : DEFAULT_PAGE_SIZE
  } catch {
    return DEFAULT_PAGE_SIZE // storage refused: page at the default
  }
}

/** Rows per page of the projects list, remembered per browser. */
export function usePageSize(): [number, (size: number) => void] {
  const [size, setSize] = useState(stored)
  function choose(next: number) {
    setSize(next)
    try {
      localStorage.setItem(KEY, String(next))
    } catch {
      // storage refused: the choice lasts until the page is left
    }
  }
  return [size, choose]
}
