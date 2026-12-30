import { X } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { BusyButton } from '../common/BusyButton'
import { NoticeBox } from '../common/NoticeBox'
import { dangerButton, primaryButton, secondaryButton } from '../common/buttons'
import { ActionCard } from './ActionCard'
import { useAssistant } from './assistantContext'
import { MessageList } from './MessageList'
import { ModeSwitch } from './ModeSwitch'

const MAX_MESSAGE_CHARS = 4000

/** The page the person is on (already its label) and the ids it shows, as the model is told them. */
function contextText({ page, line_id, job_id, file_id, proposal_id }: ReturnType<typeof useAssistant>['context']): string | null {
  if (!page) return null
  const parts = [`Looking at ${page}`]
  if (line_id !== undefined) parts.push(`#${line_id}`)
  if (job_id !== undefined) parts.push(`run #${job_id}`)
  if (file_id !== undefined) parts.push(`file ${file_id}`)
  if (proposal_id !== undefined) parts.push(`proposal ${proposal_id}`)
  return parts.join(' · ')
}

/**
 * The assistant chat, floating at the bottom right over the page (it takes no layout space, so the page keeps its width).
 * It is a dialog but not a modal: the page stays usable, there is no focus trap, and Esc closes it only when focus is
 * inside (the pages keep their own Esc). On a phone it fills the screen under the top bar instead.
 */
export function AssistantPanel({ slug }: { slug: string }) {
  const { chat, messages, loadError, busy, open, setOpen, context, send, answer, stop, clear, setMode } = useAssistant()
  const [draft, setDraft] = useState('')
  const [confirming, setConfirming] = useState(false)
  const composer = useRef<HTMLTextAreaElement>(null)
  // The message box takes focus when the person opens the panel, not when it is open from the last visit.
  const openedByPerson = useRef(false)
  const wasOpen = useRef(open)
  const shown = open && !!chat?.runner.ok
  useEffect(() => {
    openedByPerson.current = open && (openedByPerson.current || !wasOpen.current)
    wasOpen.current = open
  }, [open])
  useEffect(() => {
    if (!shown || !openedByPerson.current) return
    openedByPerson.current = false
    composer.current?.focus()
  }, [shown])
  if (!shown) return null

  const running = chat.turn.running
  const chip = contextText(context)
  // The draft goes only once the server took the message; a refused one stays to edit or resend.
  const submit = async () => {
    const text = draft.trim()
    if (!text || running || busy) return
    if (await send(text)) setDraft((now) => (now.trim() === text ? '' : now))
  }
  const onComposerKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    void submit()
  }

  return (
    <div
      role="dialog"
      aria-label="Assistant"
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false)
      }}
      onClick={(event) => {
        // On a phone the panel covers the page a link in the chat opens.
        if ((event.target as Element).closest('a') && window.matchMedia?.('(max-width: 720px)').matches) setOpen(false)
      }}
      className="fixed bottom-4 right-4 z-40 flex h-[520px] max-h-[calc(100vh-2rem)] w-[380px] max-w-[calc(100vw-2rem)] flex-col rounded-card border border-rule bg-surface max-[720px]:inset-x-0 max-[720px]:top-12 max-[720px]:bottom-0 max-[720px]:h-auto max-[720px]:max-h-none max-[720px]:w-auto max-[720px]:max-w-none max-[720px]:rounded-none max-[720px]:border-0"
    >
      <div className="flex items-center gap-2 border-b border-rule px-4 py-3">
        <h2 className="flex-1 text-pane font-semibold">Assistant</h2>
        <ModeSwitch mode={chat.mode} onChange={(mode) => void setMode(mode)} disabled={busy} />
        <button type="button" className={secondaryButton} disabled={running || busy} onClick={() => setConfirming(true)}>Clear</button>
        <button type="button" aria-label="Close assistant" className="rounded-control p-1 text-muted hover:bg-paper" onClick={() => setOpen(false)}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      {chip && (
        <div className="border-b border-rule px-4 py-2">
          <span className="rounded-full bg-paper px-2 py-0.5 text-meta text-muted">{chip}</span>
        </div>
      )}
      {confirming && (
        <div className="flex flex-col gap-2 border-b border-rule px-4 py-3 text-body">
          <p>Clear this chat? Actions already done stay in the Activity log and History.</p>
          <div className="flex gap-2">
            <BusyButton
              className={dangerButton}
              disabled={running || busy}
              onClick={() => clear().then((cleared) => cleared && setConfirming(false))}
            >
              Clear
            </BusyButton>
            <button type="button" className={secondaryButton} onClick={() => setConfirming(false)}>Keep</button>
          </div>
        </div>
      )}
      <MessageList
        slug={slug}
        messages={messages}
        partial={running ? chat.turn.partial : null}
        working={running && !messages.some((m) => m.card?.state === 'running')}
        renderCard={(row) => (
          <ActionCard slug={slug} row={row} disabled={busy || running} onAnswer={(choice) => answer(row.id, choice)} />
        )}
      />
      <div className="flex flex-col gap-2 border-t border-rule p-3">
        {loadError && <NoticeBox tone="error">{loadError}</NoticeBox>}
        <textarea
          ref={composer}
          aria-label="Message"
          rows={3}
          maxLength={MAX_MESSAGE_CHARS}
          value={draft}
          disabled={running}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onComposerKey}
          placeholder="Ask about this project"
          className="w-full resize-none rounded-control border border-field bg-paper px-2 py-1.5 text-body text-ink disabled:opacity-50"
        />
        <div className="flex items-center gap-2">
          {chat.card && <p className="flex-1 text-meta text-muted">Sending declines the waiting card.</p>}
          <div className="ml-auto">
            {running ? (
              <BusyButton className={dangerButton} disabled={busy} onClick={() => stop()}>Stop</BusyButton>
            ) : (
              <BusyButton className={primaryButton} disabled={busy || !draft.trim()} onClick={() => submit()}>Send</BusyButton>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
