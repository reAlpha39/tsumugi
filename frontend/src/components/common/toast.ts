import { useSyncExternalStore } from 'react'

export type ToastTone = 'error' | 'warning' | 'success' | 'info'

export interface Toast {
  readonly id: number
  readonly tone: ToastTone
  readonly message: string
}

/** Most toasts shown at once; a newer one drops the oldest success or info, else the oldest. */
export const MAX_TOASTS = 3
/** How long a toast stays before it goes by itself. */
export const TOAST_MS = 5000

let toasts: readonly Toast[] = []
let nextId = 1
let held = false // the pointer or keyboard focus is on the stack: nothing times out
const timers = new Map<number, ReturnType<typeof setTimeout>>()
const listeners = new Set<() => void>()

function arm(id: number): void {
  timers.set(id, setTimeout(() => dismissToast(id), TOAST_MS))
}

function disarm(id: number): void {
  clearTimeout(timers.get(id))
  timers.delete(id)
}

function publish(next: readonly Toast[]): void {
  toasts.filter((t) => !next.includes(t)).forEach((t) => disarm(t.id))
  toasts = next
  if (next.length === 0) held = false // the stack is gone, so no leave event will come
  listeners.forEach((listener) => listener())
}

/** Answer a button for TOAST_MS, or until dismissed; the same message again replaces it and starts over. */
function show(tone: ToastTone, message: string): void {
  const id = nextId++
  const others = toasts.filter((t) => t.message !== message)
  const routine = others.find((t) => t.tone === 'success' || t.tone === 'info')
  const drop = others.length < MAX_TOASTS ? undefined : (routine ?? others[0])
  publish([...others.filter((t) => t !== drop), { id, tone, message }])
  if (!held) arm(id)
}

/** The action failed. */
export const showError = (message: string): void => show('error', message)
/** The action went through, but something in the result needs a look. */
export const showWarning = (message: string): void => show('warning', message)
/** The action is done. */
export const showSuccess = (message: string): void => show('success', message)
/** The action started something, or changed nothing. */
export const showInfo = (message: string): void => show('info', message)

export function dismissToast(id: number): void {
  if (!toasts.some((t) => t.id === id)) return
  publish(toasts.filter((t) => t.id !== id))
}

/** Pointer or focus on the stack: keep every toast until releaseToasts. */
export function holdToasts(): void {
  held = true
  toasts.forEach((t) => disarm(t.id))
}

/** Pointer and focus left: every toast gets its full TOAST_MS again. */
export function releaseToasts(): void {
  if (!held) return
  held = false
  toasts.forEach((t) => arm(t.id))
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
