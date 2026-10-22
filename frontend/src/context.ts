import { createContext } from 'react'

/** True when the browser is on the machine running the server; host-only actions are shown only then. */
export const IsHostContext = createContext<boolean>(false)
