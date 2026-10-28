import { useState, type ReactNode } from 'react'
import { Card } from '../common/Card'
import { primaryButton, secondaryButton } from '../common/buttons'
import { textarea } from '../settings/fieldStyles'
import type { PromptStage } from '../../types'
import { current, isDirty, needsSaveWarning, type StageState } from './studioState'

export function TemplateCard({
  state,
  part,
  onPart,
  onEdit,
  onSave,
  onDiscard,
  onReset,
  error,
  variables,
  children,
}: {
  stage: PromptStage
  state: StageState
  part: 'system' | 'user'
  onPart: (part: 'system' | 'user') => void
  onEdit: (text: string) => void
  onSave: () => void
  onDiscard: () => void
  onReset: () => void
  error: string | null
  variables: string[]
  children: ReactNode
}) {
  const [warning, setWarning] = useState(false)
  const dirty = isDirty(state)
  return (
    <Card className="p-5">
      <div className="mb-3 flex gap-1" aria-label="Prompt part">
        {(['system', 'user'] as const).map((value) => (
          <button
            key={value}
            type="button"
            className={secondaryButton}
            aria-pressed={part === value}
            onClick={() => onPart(value)}
          >
            {value === 'system' ? 'System' : 'User'}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <textarea
            aria-label={part === 'system' ? 'System prompt' : 'User template'}
            className={textarea}
            rows={14}
            value={current(state)[part]}
            onChange={(e) => {
              setWarning(false)
              onEdit(e.target.value)
            }}
          />
          <div className="mt-2 flex flex-wrap gap-2">
            {variables.map((variable) => (
              <span
                key={variable}
                className="rounded-control border border-rule px-2 font-mono text-meta"
              >
                {'{{' + variable + '}}'}
              </span>
            ))}
          </div>
        </div>
        <div>{children}</div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {warning ? (
          <>
            <span>Some answers to this edit could not be read. Save anyway?</span>
            <button
              type="button"
              className={primaryButton}
              onClick={() => {
                setWarning(false)
                onSave()
              }}
            >
              Save anyway
            </button>
            <button type="button" className={secondaryButton} onClick={() => setWarning(false)}>
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              className={primaryButton}
              disabled={!dirty}
              onClick={() => {
                if (needsSaveWarning(state)) setWarning(true)
                else onSave()
              }}
            >
              Save
            </button>
            <button type="button" className={secondaryButton} disabled={!dirty} onClick={onDiscard}>
              Discard
            </button>
            <button type="button" className={secondaryButton} onClick={onReset}>
              Reset to default
            </button>
          </>
        )}
        {dirty && <span className="rounded-full border border-rule px-2 text-meta">Unsaved edit</span>}
        {error && <span role="alert">{error}</span>}
      </div>
    </Card>
  )
}
