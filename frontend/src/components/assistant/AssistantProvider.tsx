import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import {
  answerCard, clearChat, getChat, putAssistantMode, sendMessage, stopTurn,
} from '../../services/api'
import type { AssistantMessage, AssistantMode, ChatState, PageContext } from '../../types'
import { detailMessage } from '../common/errors'
import {
  ASSISTANT_POLL_MS, TURN_POLL_MS, AssistantContext, AssistantFocusContext, PAGE_LABELS, type AssistantApi, type AssistantFocus,
} from './assistantContext'
import { cursorOf, upsertMessages } from './chatModel'
import { showError } from '../common/toast'
import { REFERENCE_PAGES } from '../reference/referencePages'
import { referenceView } from '../reference/referenceUrl'

const OPEN_KEY = 'tsumugi.assistant.open'

function readOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) === 'true'
  } catch {
    return false
  }
}

function writeOpen(open: boolean) {
  try {
    localStorage.setItem(OPEN_KEY, String(open))
  } catch {
    // the panel still opens; it just is not remembered
  }
}

/** The name of the page after `/p/<slug>/` (the label the panel and the model's context line use), when the panel knows it. */
function pageOf(pathname: string, search: string): string | undefined {
  const segment = /^\/p\/[^/]+\/([^/]+)/.exec(pathname)?.[1]
  if (segment === 'reference') {
    const view = referenceView(new URLSearchParams(search)) // its pages share one path
    return REFERENCE_PAGES.find(({ key }) => key === view)?.label ?? PAGE_LABELS.reference
  }
  return segment && segment in PAGE_LABELS ? PAGE_LABELS[segment] : undefined
}

interface View {
  slug: string
  chat: ChatState | null
  messages: AssistantMessage[]
}

/**
 * The chat of one project: a full read, then deltas by cursor, folded in by id. It polls every 250 ms while a turn runs
 * (so a streamed answer grows) and every second while only a card runs (open or not), reads once on each navigation and on open, and drops an answer that is older than one already
 * applied, so a slow read cannot bring back a turn that ended or rows that were cleared.
 */
export function AssistantProvider({ slug, children }: { slug: string; children: ReactNode }) {
  const { pathname, search } = useLocation()
  const [view, setView] = useState<View>({ slug, chat: null, messages: [] })
  const viewRef = useRef(view)
  const [open, setOpenState] = useState(readOpen)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [pending, setPending] = useState(0)
  const [focus, setFocusState] = useState<AssistantFocus>({})
  const [changes, setChanges] = useState(0)
  // `gen` changes on a Clear or a new project: everything issued before it is dropped. A read takes its number when
  // it is issued, an action when its answer arrives (that answer is newer than any read the server served before it).
  const ledger = useRef({ slug, gen: 0, issued: 0, applied: 0 })

  const show = useCallback((next: View) => {
    viewRef.current = next
    setView(next)
  }, [])

  const accept = (gen: number, n: number) => {
    const l = ledger.current
    if (gen !== l.gen || n <= l.applied) return false
    l.applied = n
    return true
  }

  const load = useCallback(
    (after: number) => {
      const l = ledger.current
      const { gen } = l
      const n = ++l.issued
      getChat(slug, after).then(
        (res) => {
          if (accept(gen, n)) fold(after, res, after === 0)
        },
        (err: unknown) => {
          if (gen === ledger.current.gen && n > ledger.current.applied) setLoadError(detailMessage(err, 'Could not load the assistant.'))
        },
      )
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- fold and accept only touch refs and stable setters
    [slug],
  )

  // An answer holds the chat after `after`. Its last id below that cursor (or none) means the chat was cleared elsewhere
  // and this is a partial: read it whole instead. This is the only reset check: an answer that is older than a read already
  // applied (its last id is below the cursor held now) is still a plain upsert, never a reset. A read from 0 is the whole chat and replaces the held rows; an action answer only ever upserts.
  const fold = (after: number, res: ChatState, whole: boolean) => {
    if (after > 0 && (res.last_id === null || res.last_id < after)) {
      load(0)
      return
    }
    const held = new Set(viewRef.current.messages.map((m) => m.id))
    // A whole read is the chat as it stands (first load, a reset): nothing in it is news for the page behind.
    if (!whole && res.messages.some((m) => m.writes && m.ok !== false && !held.has(m.id))) setChanges((n) => n + 1)
    show({ slug, chat: res, messages: whole ? res.messages : upsertMessages(viewRef.current.messages, res.messages) })
    setLoadError(null)
  }

  const read = useCallback(() => load(cursorOf(viewRef.current.messages)), [load])

  // A new project starts empty; a new page reads what happened meanwhile. The first run is the first read (cursor 0).
  useEffect(() => {
    const l = ledger.current
    if (l.slug !== slug) {
      l.slug = slug
      l.gen++
      show({ slug, chat: null, messages: [] })
      setLoadError(null)
    }
    read()
  }, [slug, pathname, read, show])

  const shown = view.slug === slug ? view : { slug, chat: null, messages: [] as AssistantMessage[] }
  const turnRunning = !!shown.chat?.turn.running
  const running = turnRunning || shown.messages.some((m) => m.card?.state === 'running')
  useEffect(() => {
    if (!running) return
    const timer = setInterval(read, turnRunning ? TURN_POLL_MS : ASSISTANT_POLL_MS)
    return () => clearInterval(timer)
  }, [running, turnRunning, read])

  const setOpen = useCallback(
    (next: boolean) => {
      setOpenState(next)
      writeOpen(next)
      if (next) read()
    },
    [read],
  )

  const setFocus = useCallback((next: AssistantFocus) => {
    const given = Object.entries(next).filter(([, id]) => id !== undefined)
    setFocusState(Object.fromEntries(given))
  }, [])
  const page = pageOf(pathname, search)
  const context = useMemo<PageContext>(() => ({ page, ...focus }), [page, focus])

  // One action at a time shows `busy`; its failure shows as a toast (a 409 carries the server's sentence) and returns `false`.
  const act = useCallback(async (call: (gen: number, after: number) => Promise<void>) => {
    setPending((n) => n + 1)
    try {
      await call(ledger.current.gen, cursorOf(viewRef.current.messages))
      return true
    } catch (err) {
      showError(detailMessage(err, 'That did not work.'))
      read() // a refusal often means the chat moved on elsewhere (a card answered, a turn running): show what is there now
      return false
    } finally {
      setPending((n) => n - 1)
    }
  }, [read])

  // The answer of a send, an answer or a stop is the chat after the cursor it was sent with. One whose last id is below
  // the rows held now was served before a read that already landed: it would put a card back to an older state (and
  // the server never resends a settled card), so it is dropped for a read from the cursor held.
  const apply = (gen: number, after: number, res: ChatState) => {
    if (!accept(gen, ++ledger.current.issued)) return
    if (res.last_id !== null && res.last_id < cursorOf(viewRef.current.messages)) read()
    else fold(after, res, false)
  }

  const api = useMemo<AssistantApi>(
    () => ({
      chat: shown.chat,
      messages: shown.messages,
      loadError,
      busy: pending > 0,
      open,
      setOpen,
      context,
      send: (text) => act(async (gen, after) => apply(gen, after, await sendMessage(slug, text, context, after))),
      answer: async (cardId, answer) => {
        await act(async (gen, after) => apply(gen, after, await answerCard(slug, cardId, answer, after)))
      },
      stop: async () => {
        await act(async (gen, after) => apply(gen, after, await stopTurn(slug, after)))
      },
      setMode: async (mode: AssistantMode) => {
        await act(async (gen) => {
          const { mode: saved } = await putAssistantMode(slug, mode)
          const held = viewRef.current
          if (gen === ledger.current.gen && held.chat) show({ ...held, chat: { ...held.chat, mode: saved } })
        })
      },
      clear: () =>
        act(async () => {
          await clearChat(slug)
          ledger.current.gen++
          show({ slug, chat: viewRef.current.chat, messages: [] })
          load(0)
        }),
      reload: read,
      changes,
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- apply only touches refs and stable setters
    [shown.chat, shown.messages, loadError, pending, open, setOpen, context, slug, act, read, load, show, changes],
  )

  return (
    <AssistantContext.Provider value={api}>
      <AssistantFocusContext.Provider value={setFocus}>{children}</AssistantFocusContext.Provider>
    </AssistantContext.Provider>
  )
}
