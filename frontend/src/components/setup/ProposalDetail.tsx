import { useEffect, useRef, useState, type JSX, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Proposal, ProposalEdit } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { primaryButton, secondaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { isTyping } from '../common/isTyping'
import { Pill } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { CharacterFields } from './fields/CharacterFields'
import { GlossaryFields } from './fields/GlossaryFields'
import { StyleGuideFields } from './fields/StyleGuideFields'
import { LiveEntryPanels } from './LiveEntryPanels'
import { isEditedSince } from './live'
import { initialEdit } from './proposalEdit'

function highlightTerm(text: string, term: string): ReactNode {
  if (!term || !text.includes(term)) return text
  const parts = text.split(term)
  const elements: ReactNode[] = []
  parts.forEach((part, idx) => {
    if (idx > 0) {
      elements.push(
        <mark key={`mark-${idx}`} className="rounded bg-ochre-tint px-0.5 text-ochre-ink">
          {term}
        </mark>,
      )
    }
    if (part) {
      elements.push(part)
    }
  })
  return elements
}

// A flagged proposal waits for the owner like a pending one.
const isOpen = (item: Proposal) => item.status === 'pending' || item.status === 'flagged'

export interface ProposalDetailProps {
  slug: string
  item: Proposal
  busy: boolean
  error: string | null
  onAccept: (id: number, edit: ProposalEdit) => void | Promise<void>
  onReject: (id: number) => void | Promise<void>
  onRestore: (id: number) => void | Promise<void>
  onRollback: (id: number) => void | Promise<void>
}

export function ProposalDetail({
  slug,
  item,
  busy,
  error,
  onAccept,
  onReject,
  onRestore,
  onRollback,
}: ProposalDetailProps): JSX.Element {
  const [prevId, setPrevId] = useState(item.id)
  const [edit, setEdit] = useState<ProposalEdit>(() => initialEdit(item))

  if (item.id !== prevId) {
    setPrevId(item.id)
    setEdit(initialEdit(item))
  }

  const handlePatch = (patch: ProposalEdit) => {
    setEdit((prev) => ({ ...prev, ...patch }))
  }

  const latestRef = useRef({ item, edit, busy, onAccept, onReject })
  useEffect(() => {
    latestRef.current = { item, edit, busy, onAccept, onReject }
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const latest = latestRef.current
      if (latest.busy) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (isTyping(e.target)) return
      if (!isOpen(latest.item)) return

      const key = e.key.toLowerCase()
      if (key === 'a') {
        e.preventDefault()
        latest.onAccept(latest.item.id, latest.edit)
      } else if (key === 'r') {
        e.preventDefault()
        latest.onReject(latest.item.id)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const isSettled = !isOpen(item)
  const isEdited = isEditedSince(item)
  const glossaryLive = item.kind === 'glossary' ? item.payload.live : undefined

  let titleElement: JSX.Element
  let linesSubtitle: string | null = null
  let headerPill: JSX.Element | null = null

  if (item.kind === 'glossary') {
    titleElement = (
      <h3 className="truncate text-pane font-semibold" lang="ja">
        {item.key}
      </h3>
    )
    const lines = item.payload.evidence.term_lines
    linesSubtitle = `${lines} ${lines === 1 ? 'line' : 'lines'}`
    if (isEdited) {
      headerPill = <Pill tone="ochre">Edited in Glossary since accepted</Pill>
    } else if (item.payload.marker) {
      const markerLabel =
        item.payload.marker === 'drift'
          ? 'Drift'
          : item.payload.marker === 'stiff'
            ? 'Stiff'
            : item.payload.marker
      headerPill = <Pill tone="ochre">{markerLabel}</Pill>
    }
  } else if (item.kind === 'character') {
    titleElement = (
      <h3 className="truncate text-pane font-semibold" lang="ja">
        {item.key}
      </h3>
    )
    const lines = item.payload.line_count
    linesSubtitle = `${lines} ${lines === 1 ? 'line' : 'lines'}`
    if (item.payload.is_new) {
      headerPill = <Pill tone="ochre">New speaker</Pill>
    }
  } else {
    titleElement = (
      <h3 className="truncate text-pane font-semibold">
        Style guide
      </h3>
    )
  }

  return (
    <Card as="section" aria-label="Proposal detail" className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          {titleElement}
          {linesSubtitle && (
            <p className="truncate text-meta text-muted">
              {linesSubtitle}
            </p>
          )}
        </div>
        {headerPill}
      </div>

      <ScrollRegion label="Proposal body" className="flex flex-1 flex-col gap-6 px-5 py-4">
        {item.note && (
          <div className="rounded-control border border-rule bg-paper p-3 text-body">
            <h4 className="mb-1 text-meta font-medium text-muted">Why</h4>
            <p className="text-body text-ink">{item.note}</p>
          </div>
        )}

        {item.kind === 'glossary' && glossaryLive?.state === 'missing' && (
          <p className="text-body text-muted">No longer in the glossary.</p>
        )}
        {item.kind === 'glossary' && isEdited && glossaryLive && (
          <LiveEntryPanels slug={slug} proposed={{ ...item.payload, key: item.key }} live={glossaryLive} />
        )}
        {item.kind === 'glossary' && !isEdited && (
          <GlossaryFields
            item={item}
            edit={edit}
            readOnly={isSettled}
            onChange={handlePatch}
          />
        )}
        {item.kind === 'character' && (
          <CharacterFields
            item={item}
            edit={edit}
            readOnly={isSettled}
            onChange={handlePatch}
          />
        )}
        {item.kind === 'style_guide' && isEdited && (
          <p className="text-body text-ink">
            The style guide was edited since this was accepted.{' '}
            <Link className="text-indigo underline" to={`/p/${slug}/settings/style-guide`}>
              Open Style guide
            </Link>
          </p>
        )}
        {item.kind === 'style_guide' && (
          <StyleGuideFields
            item={item}
            edit={edit}
            readOnly={isSettled}
            onChange={handlePatch}
          />
        )}

        {item.samples.length > 0 && (
          <div className="flex flex-col gap-2">
            <h4 className="text-meta font-medium text-muted">Samples</h4>
            {item.samples.map((sample) => (
              <div
                key={sample.line_id}
                className="rounded-control border border-rule bg-paper p-3 text-body"
              >
                <div className="mb-1 text-meta text-muted">
                  {sample.file_path}, line {sample.ordinal}
                </div>
                <p lang="ja" className="text-body text-ink">
                  {item.kind === 'glossary'
                    ? highlightTerm(sample.source, item.key)
                    : sample.source}
                </p>
                {sample.translation && (
                  <p className="mt-1 text-meta text-muted">{sample.translation}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </ScrollRegion>

      {error && (
        <div className="border-t border-rule bg-surface px-5 py-2">
          <p role="alert" className="text-body text-crimson">
            {error}
          </p>
        </div>
      )}

      {isOpen(item) && (
        <div className="flex items-center justify-between gap-2 border-t border-rule bg-surface px-5 py-3">
          <div className="flex items-center gap-2">
            <BusyButton
              className={primaryButton}
              disabled={busy}
              onClick={() => onAccept(item.id, edit)}
            >
              Accept
            </BusyButton>
            <BusyButton
              className={secondaryButton}
              disabled={busy}
              onClick={() => onReject(item.id)}
            >
              Reject
            </BusyButton>
          </div>
          <span className="text-meta text-muted">A accepts, R rejects</span>
        </div>
      )}

      {item.status === 'rejected' && (
        <div className="flex items-center gap-2 border-t border-rule bg-surface px-5 py-3">
          <BusyButton
            className={secondaryButton}
            disabled={busy}
            onClick={() => onRestore(item.id)}
          >
            Restore
          </BusyButton>
        </div>
      )}

      {item.status === 'accepted' && (
        <div className="flex items-center gap-2 border-t border-rule bg-surface px-5 py-3">
          <BusyButton
            className={secondaryButton}
            disabled={busy || isEdited}
            aria-describedby={isEdited ? 'rollback-reason' : undefined}
            onClick={() => onRollback(item.id)}
          >
            Roll back
          </BusyButton>
          {isEdited && (
            <span id="rollback-reason" className="text-meta text-muted">
              Edited in {item.kind === 'glossary' ? 'Glossary' : 'Style guide'} since it was accepted. Change it there.
            </span>
          )}
        </div>
      )}
    </Card>
  )
}
