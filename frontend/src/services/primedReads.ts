/**
 * Reads started before the component that shows them mounts, so the two do not wait on each other. Each is handed over
 * once; whoever started one drops it when it is no longer wanted, so nothing stale is ever handed over.
 */
const reads = new Map<string, Promise<unknown>>()

export function primeRead<T>(key: string, start: () => Promise<T>): void {
  const read = start()
  read.catch(() => undefined) // a read nobody takes must not surface as an unhandled rejection
  reads.set(key, read)
}

export function takeRead<T>(key: string): Promise<T> | undefined {
  const read = reads.get(key) as Promise<T> | undefined
  reads.delete(key)
  return read
}

export function dropRead(key: string): void {
  reads.delete(key)
}

export const historyKey = (slug: string, lineId: number): string => `history:${slug}:${lineId}`
