import { Check, Minus } from 'lucide-react'
import { useId } from 'react'
import type { RunnerConfig, RunnerView } from '../../types'
import { BusyButton } from '../common/BusyButton'
import { secondaryButton } from '../common/buttons'
import { fieldLabel, input } from './fieldStyles'

/** The stored key shows only as this fixed mask, never as its characters. */
const KEY_MASK = '••••••••'

/** The part of a row the key field reads. The editor's `Row` carries more. */
export interface KeyRow {
  name: string
  type: RunnerConfig['type']
  base_url: string
  saved: RunnerView | null
  key: string
  replacing: boolean
  keyError: string | null
}

/** The stored key outlives the save: a rename keeps it, a changed endpoint or kind does not. */
function survives(row: Pick<KeyRow, 'type' | 'base_url' | 'saved'>): boolean {
  return Boolean(row.saved?.has_key && row.saved.type === row.type && row.saved.base_url === row.base_url)
}

/**
 * `locked` means the stored key survives the save: a rename keeps it, a changed endpoint or kind, a new card or Replace
 * open it. A typed key always opens the card, even when the endpoint is typed back to the saved one, so a key about to
 * be sent is never hidden behind a mask the owner cannot cancel.
 */
function keyState(row: Pick<KeyRow, 'type' | 'base_url' | 'saved' | 'replacing' | 'key'>): 'locked' | 'open' {
  if (row.key !== '') return 'open'
  return survives(row) && !row.replacing ? 'locked' : 'open'
}

/** The status beside the field. A key still stored while Replace is open stays "Key set"; leaving it empty keeps it. */
function keyStatus(row: KeyRow): string {
  if (survives(row) && row.key === '') return 'Key set'
  if (row.saved?.has_key) return row.key === '' ? 'Key will be removed on save' : 'Key will be replaced on save'
  return 'No key'
}

interface RunnerKeyFieldProps {
  row: KeyRow
  busy: boolean
  onKeyChange: (key: string) => void
  onReplace: () => void
  onClear: () => void | Promise<void>
}

/**
 * Write-only key entry for an API card. A stored key shows a fixed mask, read-only, with Replace and Clear; a typed key
 * is sent by Save runners, never on its own. The line above names the runner and the endpoint the key will bind to.
 */
export function RunnerKeyField({ row, busy, onKeyChange, onReplace, onClear }: RunnerKeyFieldProps) {
  const describedBy = useId()
  const locked = keyState(row) === 'locked'
  const name = row.name === '' ? 'this runner' : row.name
  const endpoint = row.base_url === '' ? 'the endpoint above' : row.base_url
  const status = keyStatus(row)
  const Icon = status === 'Key set' ? Check : Minus

  return (
    <div className="flex flex-col gap-1">
      <p id={describedBy} className={fieldLabel}>{`Key for ${name} at ${endpoint}, sent when you save.`}</p>
      <div className="flex items-center gap-2">
        <input
          type="password"
          autoComplete="new-password"
          aria-label={`API key for ${name}`}
          aria-describedby={describedBy}
          value={locked ? KEY_MASK : row.key}
          readOnly={locked}
          disabled={busy} // a key typed during a save would be dropped when the saved rows replace these
          onChange={(e) => onKeyChange(e.target.value)}
          className={`${input} max-w-xs`}
        />
        {locked && (
          <>
            <button type="button" className={secondaryButton} disabled={busy} aria-describedby={describedBy} onClick={onReplace}>
              Replace
            </button>
            <BusyButton className={secondaryButton} disabled={busy} aria-describedby={describedBy} onClick={onClear}>
              Clear
            </BusyButton>
          </>
        )}
        <span className="flex items-center gap-1">
          <Icon size={14} aria-hidden="true" className={status === 'Key set' ? 'text-moss' : 'text-muted'} />
          {status}
        </span>
      </div>
      {row.keyError && (
        <p role="alert" className="text-crimson">
          {row.keyError}
        </p>
      )}
    </div>
  )
}
