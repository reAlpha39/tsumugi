import { createContext } from 'react'
import { useOutletContext } from 'react-router'

/** True when the browser is on the machine running the server; host-only actions are shown only then. */
export const IsHostContext = createContext<boolean>(false)

/** True on the host, or on a LAN device while the host has turned on Allow host actions from the LAN. */
export const HostActionsContext = createContext<boolean>(false)

/** `Project.engine`: `kirikiri`, `bgi`, `yuris`, `artemis`, `siglus`, `advhd`, `hibiki`, `catsystem2`, `nscripter2`
 * or `tyranoscript`.
 * Kirikiri is the default, the only engine before BGI existed, so a component rendered outside the shell (a test, a
 * page without a project) keeps the copy it had. */
export const EngineContext = createContext<string>('kirikiri')

/** True for an engine whose raw scripts come from an extraction job that needs no host actions (BGI, Yu-ris, Artemis,
 * Siglus, AdvHD, Hibiki, CatSystem2, NScripter2 and TyranoScript), rather than the Kirikiri dump, bundled-tool chain
 * or agent. */
export function extractsByJob(engine: string): boolean {
  return engine === 'bgi' || engine === 'yuris' || engine === 'artemis' || engine === 'siglus' || engine === 'advhd' || importsDirectly(engine)
}

/** True for an engine whose job reads the scripts straight from the game folder and imports them (Hibiki, CatSystem2,
 * NScripter2, TyranoScript). */
export function importsDirectly(engine: string): boolean {
  return engine === 'hibiki' || engine === 'catsystem2' || engine === 'nscripter2' || engine === 'tyranoscript'
}

/** What ProjectShell hands its pages through the Outlet. */
export interface ShellContext {
  /** Read the project again, so the nav rail's counts follow a change the page just made. */
  refresh: () => void
}

/** How often a page re-reads the project while a pipeline run is active, so its counts follow the run. */
export const RUN_POLL_MS = 5_000

const noRefresh = () => {}

/** `ShellContext.refresh`, or a no-op for a page rendered outside the shell. */
export function useShellRefresh(): () => void {
  return useOutletContext<ShellContext | undefined>()?.refresh ?? noRefresh
}
