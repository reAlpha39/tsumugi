import type { Page } from '@playwright/test'

export async function sweep(page: Page): Promise<string[]> {
  return page.evaluate(() => {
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
        if (!message || message.parentElement !== el || parseFloat(getComputedStyle(message).fontSize) > 9) {
          problems.push(`grid ${name(el)} width ${el.scrollWidth} > ${el.clientWidth}`)
        }
      }
      if (el.matches('button') && (el.scrollWidth > el.clientWidth + 2 || el.scrollHeight > el.clientHeight + 2)) {
        problems.push(`button overflow ${name(el)} scroll ${el.scrollWidth}x${el.scrollHeight} > client ${el.clientWidth}x${el.clientHeight}`)
      }
      if (!el.matches('button, a, [role=tab], h1, h2') || el.getBoundingClientRect().height > 80) continue
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
      const tops: number[] = []
      while (walker.nextNode()) {
        const node = walker.currentNode
        if (!node.textContent?.trim()) continue
        const range = document.createRange()
        range.selectNodeContents(node)
        for (const rect of range.getClientRects()) {
          if (rect.width && rect.height && !tops.some(top => Math.abs(top - rect.top) <= 6)) tops.push(rect.top)
        }
      }
      if (tops.length > 1) problems.push(`wrapped ${name(el)} lines ${tops.length}, tops ${tops.map(n => n.toFixed(1)).join(', ')}`)
    }
    return problems
  })
}
