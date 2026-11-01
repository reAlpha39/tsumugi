import { createContext, useContext, useEffect, useRef } from 'react'
import type { AssistantMessage, AssistantMode, ChatState, PageContext } from '../../types'

/** How often the provider reads the chat while a card is running. */
export const ASSISTANT_POLL_MS = 1000
/** How often it reads while a turn runs, so the answer shows as it streams (`turn.partial`). */
export const TURN_POLL_MS = 250

/** The page names after `/p/<slug>/`, as the panel and the model's context line say them. Keyed by the path segment. */
export const PAGE_LABELS: Record<string, string> = {
  overview: 'Overview',
  pipeline: 'Pipeline',
  triage: 'Triage',
  'spot-check': 'Spot-check',
  reference: 'Reference',
  lines: 'Scripts',
  patch: 'Patch',
  logs: 'Logs',
  settings: 'Settings',
}

/** The assistant of the current project: its chat, the page the person is on, and what they can do with it. */
export interface AssistantApi {
  chat: ChatState | null
  messages: AssistantMessage[]
  loadError: string | null
  actionError: string | null
  /** True while a send, an answer, a stop, a mode change or a clear is out. */
  busy: boolean
  open: boolean
  setOpen(open: boolean): void
  context: PageContext
  /** Resolves true when the server took the message, false when it was refused (the reason is `actionError`). */
  send(text: string): Promise<boolean>
  answer(cardId: number, answer: 'run' | 'cancel'): Promise<void>
  stop(): Promise<void>
  clear(): Promise<boolean>
  setMode(mode: AssistantMode): Promise<void>
  reload(): void
  /** Goes up by one each time new rows show the assistant changed project data. */
  changes: number
}

const none = async () => {}
const never = async () => false

/** What a component outside the provider (a page in its own test) sees: an empty, closed assistant. */
const OUTSIDE: AssistantApi = {
  chat: null, messages: [], loadError: null, actionError: null, busy: false, open: false, setOpen: () => {}, context: {},
  send: never, answer: none, stop: none, clear: never, setMode: none, reload: () => {}, changes: 0,
}

export const AssistantContext = createContext<AssistantApi>(OUTSIDE)

export type AssistantFocus = Omit<PageContext, 'page'>

/** Where a page's ids go; the provider sets it, outside it nothing is kept. */
export const AssistantFocusContext = createContext<(focus: AssistantFocus) => void>(() => {})

export const useAssistant = (): AssistantApi => useContext(AssistantContext)

/** Tells the assistant which line, file, run or proposal the page shows. The ids are plain numbers, so the effect compares by value. */
export function useAssistantFocus({ line_id, file_id, job_id, proposal_id }: AssistantFocus): void {
  const setFocus = useContext(AssistantFocusContext)
  useEffect(() => {
    setFocus({ line_id, file_id, job_id, proposal_id })
    return () => setFocus({})
  }, [setFocus, line_id, file_id, job_id, proposal_id])
}

/** Calls `onChange` each time the assistant changes project data, so a page reads what it shows again. Not on mount. */
export function useAssistantChanges(onChange: () => void): void {
  const { changes } = useAssistant()
  const latest = useRef(onChange)
  const seen = useRef(changes)
  useEffect(() => {
    latest.current = onChange
  })
  useEffect(() => {
    if (changes === seen.current) return
    seen.current = changes
    latest.current()
  }, [changes])
}
