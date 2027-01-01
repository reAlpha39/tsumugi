import type { LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  count?: number
  /** Set when the path alone cannot say whether the item is current. */
  isActive?: boolean
  pages?: NavItem[]
}

export function readFlag(key: string): boolean {
  try {
    return localStorage.getItem(key) === 'true'
  } catch {
    return false
  }
}

export function writeFlag(key: string, isOn: boolean): void {
  try {
    if (isOn) localStorage.setItem(key, 'true')
    else localStorage.removeItem(key)
  } catch {
    // the sidebar still changes; it just is not remembered
  }
}

export const sumOf = (pages: NavItem[]): number => pages.reduce((sum, { count }) => sum + (count ?? 0), 0)

/** What `aria-current` says on an item: 'page' when it is open itself, 'true' when one of its pages is open and not shown. */
export function currentMark(item: NavItem, arePagesShown: boolean): 'page' | 'true' | undefined {
  if (item.isActive) return 'page'
  return !arePagesShown && item.pages?.some((page) => page.isActive) ? 'true' : undefined
}
