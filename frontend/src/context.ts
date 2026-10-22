import { createContext } from 'react'
import { useOutletContext } from 'react-router'

/** True when the browser is on the machine running the server; host-only actions are shown only then. */
export const IsHostContext = createContext<boolean>(false)

/** What ProjectShell hands its pages through the Outlet. */
export interface ShellContext {
  /** Read the project again, so the nav rail's counts follow a change the page just made. */
  refresh: () => void
}

const noRefresh = () => {}

/** `ShellContext.refresh`, or a no-op for a page rendered outside the shell. */
export function useShellRefresh(): () => void {
  return useOutletContext<ShellContext | undefined>()?.refresh ?? noRefresh
}
