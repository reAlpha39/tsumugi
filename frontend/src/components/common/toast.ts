import { useSyncExternalStore } from 'react'

export interface Toast {
  readonly id: number
  readonly message: string
}

/** Most toasts shown at once; a newer one drops the oldest. */
export const MAX_TOASTS = 3
/** How long a toast stays before it goes by itself. */
export const TOAST_MS = 5000

let toasts: readonly Toast[] = []
let nextId = 1
const listeners = new Set<() => void>()

function publish(next: readonly Toast[]): void {
  toasts = next
  listeners.forEach((listener) => listener())
}

/** Show an action's failure for TOAST_MS, or until dismissed; the same message again replaces it and starts over. */
export function showError(message: string): void {
  const id = nextId++
  const others = toasts.filter((t) => t.message !== message)
  publish([...others, { id, message }].slice(-MAX_TOASTS))
  setTimeout(() => dismissToast(id), TOAST_MS)
}

export function dismissToast(id: number): void {
  if (!toasts.some((t) => t.id === id)) return
  publish(toasts.filter((t) => t.id !== id))
}

export function clearToasts(): void {
  publish([])
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useToasts(): readonly Toast[] {
  return useSyncExternalStore(subscribe, () => toasts)
}
