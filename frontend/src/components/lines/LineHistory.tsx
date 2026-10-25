import { useEffect, useState, type JSX } from 'react'
import { getLineHistory } from '../../services/api'
import type { HistoryEntry } from '../../types'
import { MaskedText } from '../common/MaskedText'
import { relativeTime } from '../common/relativeTime'
import { stageOf } from '../run/stages'
import { diffWords } from './diffWords'

function formatAction(action: string): string {
  if (action === 'kept') return 'Kept as is'
  if (action === 'flagged') return 'Flagged'
  if (!action) return ''
  return action.charAt(0).toUpperCase() + action.slice(1)
}

function findNearestOlderText(entries: HistoryEntry[], index: number): string | null {
  for (let j = index + 1; j < entries.length; j++) {
    const text = entries[j].text
    if (text !== null) {
      return text === '' ? null : text
    }
  }
  return null
}

function renderEntryText(entry: HistoryEntry, olderText: string | null): JSX.Element {
  if (entry.text === null) {
    return <p className="text-body text-muted">{formatAction(entry.action)}</p>
  }

  if (entry.text === '' && !olderText) {
    return <p className="text-body text-muted">Translation cleared</p>
  }

  if (!olderText || olderText === entry.text) {
    return (
      <p className="text-body">
        <MaskedText text={entry.text} />
      </p>
    )
  }

  const parts = diffWords(olderText, entry.text)
  return (
    <p className="text-body">
      {parts.map((part, idx) => {
        if (part.kind === 'del') {
          return (
            <del key={idx} className="text-crimson">
              <MaskedText text={part.text} />
            </del>
          )
        }
        if (part.kind === 'ins') {
          return (
            <ins key={idx} className="text-moss underline underline-offset-2">
              <MaskedText text={part.text} />
            </ins>
          )
        }
        return <MaskedText key={idx} text={part.text} />
      })}
    </p>
  )
}

export function LineHistory({
  slug,
  lineId,
  refresh,
}: {
  slug: string
  lineId: number
  refresh?: unknown
}): JSX.Element | null {
  const [entries, setEntries] = useState<HistoryEntry[] | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)

  useEffect(() => {
    let current = true
    getLineHistory(slug, lineId).then(
      (data) => {
        if (!current) return
        setEntries(data.entries)
        setLoadFailed(false)
      },
      () => {
        if (!current) return
        setLoadFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [slug, lineId, refresh])

  if (loadFailed) {
    return <p className="text-body text-crimson">Could not load the history.</p>
  }

  if (entries === null) {
    return null
  }

  if (entries.length === 0) {
    return <p className="text-body text-muted">No history yet</p>
  }

  return (
    <ol aria-label="History" className="flex flex-col gap-3">
      {entries.map((entry, i) => {
        const olderText = findNearestOlderText(entries, i)
        const stage = stageOf(entry.stage)
        return (
          <li key={i} className={`border-l-2 pl-3 ${i === 0 ? 'border-indigo' : 'border-rule'}`}>
            <p className="text-meta text-muted">
              {`${stage.label}, ${entry.author}, ${relativeTime(entry.created_at)}`}
            </p>
            {entry.note && <p className="text-body">{entry.note}</p>}
            {renderEntryText(entry, olderText)}
          </li>
        )
      })}
    </ol>
  )
}
