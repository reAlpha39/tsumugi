import { useEffect, useRef } from 'react'

/** A ref for a box the detail card was opened on: when `focused` turns on, it scrolls to the centre once. */
export function useFocusBox<T extends HTMLElement>(focused: boolean) {
  const ref = useRef<T>(null)
  useEffect(() => {
    if (focused) ref.current?.scrollIntoView?.({ block: 'center' }) // jsdom has no scrollIntoView
  }, [focused])
  return ref
}
