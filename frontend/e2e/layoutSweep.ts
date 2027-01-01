import type { Page } from '@playwright/test'

export async function sweep(page: Page, deferred?: 'lines'): Promise<string[]> {
  return page.evaluate((deferred) => {
    const problems: string[] = []
    const root = document.documentElement
    if (root.scrollWidth > root.clientWidth + 2) {
      problems.push(`document width ${root.scrollWidth} > viewport ${root.clientWidth}`)
    }
    const name = (el: Element) => `${el.tagName.toLowerCase()} "${(el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 100)}"`
    for (const el of document.querySelectorAll<HTMLElement>('*')) {
      const style = getComputedStyle(el)
      if (['auto', 'scroll'].includes(style.overflowX) && el.scrollWidth > el.clientWidth + 2) {
        const message = el.querySelector<HTMLElement>('[data-testid="message-text"]')
        const messageBox = message?.parentElement === el
        const lineGrid = [...el.children].some(child => child.classList.contains('min-w-[890px]') || child.classList.contains('min-w-[770px]'))
        const intended = el.hasAttribute('data-layout-scroll') // a row meant to scroll sideways inside its card
        if (!intended && !(messageBox && parseFloat(getComputedStyle(message!).fontSize) === 9) && !(deferred === 'lines' && lineGrid)) {
          problems.push(`grid ${name(el)} width ${el.scrollWidth} > ${el.clientWidth}`)
        }
      }
      if (el.matches('button') && (el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 2)) {
        problems.push(`button overflow ${name(el)} scroll ${el.scrollWidth}x${el.scrollHeight} > client ${el.clientWidth}x${el.clientHeight}`)
      }
      if (!el.matches('button, a, [role=tab], h1, h2') || el.getBoundingClientRect().height > 80) continue
      // Japanese, English and reason of a decision wrap on purpose; the Reference test checks what must not.
      if (el.matches('[role=region][aria-label="Decision list"] a')) continue
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
      const tops: number[] = []
      while (walker.nextNode()) {
        const node = walker.currentNode
        if (!node.textContent?.trim()) continue
        const parent = node.parentElement
        if (parent && getComputedStyle(parent).clipPath === 'inset(50%)') continue
        const nodeTops: number[] = []
        const range = document.createRange()
        range.selectNodeContents(node)
        for (const rect of range.getClientRects()) {
          if (rect.width && rect.height && !nodeTops.some(top => Math.abs(top - rect.top) <= 6)) nodeTops.push(rect.top)
        }
        if (el.hasAttribute('data-layout-multiline')) {
          if (nodeTops.length > 1) tops.push(...nodeTops)
        } else {
          for (const top of nodeTops) if (!tops.some(existing => Math.abs(existing - top) <= 6)) tops.push(top)
        }
      }
      if (tops.length > 1) problems.push(`wrapped ${name(el)} lines ${tops.length}, tops ${tops.map(n => n.toFixed(1)).join(', ')}`)
    }
    return problems
  }, deferred)
}
