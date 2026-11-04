/** Plain letters inside a text box or editable element are typed text, not hotkeys. */
export function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || target.closest('[contenteditable]:not([contenteditable="false"])') !== null || ['TEXTAREA', 'INPUT', 'SELECT'].includes(target.tagName))
  )
}
