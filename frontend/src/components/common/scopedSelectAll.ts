// Ctrl+A (Cmd+A) outside a text box selects the whole page by default. Inside a read-only box (a region such
// as the rendered prompt or a log, or a card) it selects that box's text instead. Text boxes keep the browser's own.
const SCOPE = '[role="region"], [data-select-scope]'
const EDITABLE = 'input, textarea, select, [contenteditable]:not([contenteditable="false"])'

function scopeOf(doc: Document): Element | null {
  const active = doc.activeElement
  if (active && active !== doc.body && active !== doc.documentElement) return active.closest(SCOPE)
  const anchor = doc.getSelection()?.anchorNode ?? null
  const element = anchor instanceof Element ? anchor : (anchor?.parentElement ?? null)
  return element?.closest(SCOPE) ?? null
}

export function installScopedSelectAll(doc: Document): () => void {
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key.toLowerCase() !== 'a' || !(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey) return
    if (event.defaultPrevented) return
    if (event.target instanceof Element && event.target.closest(EDITABLE)) return
    const scope = scopeOf(doc)
    if (!scope) return
    event.preventDefault()
    doc.getSelection()?.selectAllChildren(scope)
  }
  doc.addEventListener('keydown', onKeyDown)
  return () => doc.removeEventListener('keydown', onKeyDown)
}
