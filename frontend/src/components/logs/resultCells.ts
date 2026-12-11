import type { RunKind } from '../../types'

export interface ResultCell {
  label: string
  value: string
  tone?: 'crimson'
}

type Counts = Record<string, unknown>

function block(summary: Counts, key: string): Counts | null {
  const value = summary[key]
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? (value as Counts) : null
}

function count(counts: Counts, key: string): number {
  const value = counts[key]
  return typeof value === 'number' ? value : 0
}

function cells(counts: Counts, fields: [string, string][], crimson: string[] = []): ResultCell[] {
  return fields.filter(([key]) => typeof counts[key] === 'number').map(([key, label]) => {
    const n = count(counts, key)
    return crimson.includes(key) && n > 0
      ? { label, value: n.toLocaleString('en-US'), tone: 'crimson' }
      : { label, value: n.toLocaleString('en-US') }
  })
}

function reference(summary: Counts): ResultCell[] {
  if (typeof summary.asked !== 'number') return []
  const own = cells(summary, [['asked', 'Asked'], ['proposed', 'Proposed'], ['declined', 'Declined']])
  const judge = block(summary, 'judge')
  if (judge === null) return own
  return [...own, judgeCell(judge)]
}

/** The judge's tallies in one cell: the counts above zero, accepted always; crimson when a call failed. */
function judgeCell(judge: Counts): ResultCell {
  const parts = (['accepted', 'edited', 'flagged', 'failed'] as const)
    .filter((key) => key === 'accepted' || count(judge, key) > 0)
    .map((key) => `${count(judge, key).toLocaleString('en-US')} ${key}`)
  const cell: ResultCell = { label: 'Judge', value: parts.join(', ') }
  return count(judge, 'failed') > 0 ? { ...cell, tone: 'crimson' } : cell
}

function extract(summary: Counts): ResultCell[] {
  const imported = block(summary, 'import')
  if (imported === null) return []
  const unreadable = Array.isArray(imported.unreadable) ? imported.unreadable.length : 0
  return cells({ ...imported, unreadable }, [['new', 'New'], ['kept', 'Kept'], ['moved', 'Moved'], ['orphaned', 'Orphaned'], ['unreadable', 'Unreadable']], ['unreadable'])
}

/** The result counts a non-pipeline run shows on Logs, read from its job summary; [] when it kept none. */
export function resultCells(kind: RunKind, summary: Counts): ResultCell[] {
  switch (kind) {
    case 'prepare':
      return reference(summary)
    case 'audit': {
      const audit = block(summary, 'audit')
      return audit === null ? [] : cells(audit, [['checked', 'Checked'], ['accepted', 'Accepted'], ['judged', 'Settled by the Judge'], ['declined', 'Declined'], ['waiting', 'Left for you'], ['sent_back', 'Sent back']])
    }
    case 'names': {
      const names = block(summary, 'names')
      return names === null ? [] : cells(names, [['named', 'Named'], ['unnamed', 'Left unnamed']])
    }
    case 'extract':
      return extract(summary)
    default:
      return []
  }
}

/** The scripts an Extract run could not read, by name. */
export function unreadableOf(summary: Counts): string[] {
  const imported = block(summary, 'import')
  const list = imported?.unreadable
  return Array.isArray(list) ? list.filter((s): s is string => typeof s === 'string') : []
}
