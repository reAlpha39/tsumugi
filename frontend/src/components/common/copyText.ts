export async function copyText(text: string): Promise<boolean> {
  if (
    typeof navigator !== 'undefined' &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === 'function'
  ) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // Missing permissions or insecure context rejection -> fall back to execCommand
    }
  }

  if (typeof document === 'undefined') {
    return false
  }

  const active = document.activeElement as HTMLElement | null
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.readOnly = true
  textarea.setAttribute('aria-hidden', 'true')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'

  try {
    document.body.appendChild(textarea)
    textarea.focus()
    textarea.select()
    if (typeof document.execCommand === 'function') {
      return document.execCommand('copy') === true
    }
    return false
  } catch {
    return false
  } finally {
    if (textarea.parentNode) {
      textarea.parentNode.removeChild(textarea)
    }
    if (active && typeof active.focus === 'function') {
      active.focus()
    }
  }
}
