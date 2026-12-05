import { useOutletContext } from 'react-router'
import type { ShellContext } from '../../context'

export interface SettingsContext extends ShellContext {
  setDirty: (dirty: boolean) => void
}

const noop = () => {}

const defaultContext: SettingsContext = {
  refresh: noop,
  setDirty: noop,
}

export function useSettings(): SettingsContext {
  const ctx = useOutletContext<SettingsContext | undefined>()
  return {
    refresh: ctx?.refresh ?? defaultContext.refresh,
    setDirty: ctx?.setDirty ?? defaultContext.setDirty,
  }
}
