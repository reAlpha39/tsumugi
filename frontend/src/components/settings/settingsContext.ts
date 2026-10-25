import { useOutletContext } from 'react-router'
import type { ShellContext } from '../../context'
import type { CountKey } from './sections'

export interface SettingsContext extends ShellContext {
  setDirty: (dirty: boolean) => void
  setCount: (key: CountKey, count: number) => void
}

const noop = () => {}

const defaultContext: SettingsContext = {
  refresh: noop,
  setDirty: noop,
  setCount: noop,
}

export function useSettings(): SettingsContext {
  const ctx = useOutletContext<SettingsContext | undefined>()
  return {
    refresh: ctx?.refresh ?? defaultContext.refresh,
    setDirty: ctx?.setDirty ?? defaultContext.setDirty,
    setCount: ctx?.setCount ?? defaultContext.setCount,
  }
}
