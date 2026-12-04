import { useState, type ReactNode } from 'react'
import { Card } from '../common/Card'
import { primaryButton, secondaryButton } from '../common/buttons'
import { textarea } from '../settings/fieldStyles'
import type { PromptStage } from '../../types'
import { PROMPT_BOX_HEIGHT } from './layout'
import { current, isDirty, needsSaveWarning, type StageState } from './studioState'

export function TemplateCard({
  stage,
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
  // The save warning belongs to the stage it was raised on: it is not shown again after a switch to another stage.
  const [warningStage, setWarningStage] = useState<PromptStage | null>(null)
  const warning = warningStage === stage
  const setWarning = (on: boolean) => setWarningStage(on ? stage : null)
  const dirty = isDirty(state)
  return (
    <Card className="@container p-5">
      <div
        role="group"
        aria-label="Prompt part"
        className="mb-3 inline-flex overflow-hidden rounded-control border border-rule"
      >
        {(['system', 'user'] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={part === value}
            className={`px-3 py-1 text-meta ${
              part === value ? 'bg-indigo-tint font-semibold text-indigo' : 'text-muted hover:text-ink'
            }`}
            onClick={() => onPart(value)}
          >
            {value === 'system' ? 'System' : 'User'}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-1 @min-[900px]:grid-cols-2 gap-4">
        <div>
          <div className="mb-1 flex h-8 items-center">
            <label htmlFor="template-editor" className="text-meta font-semibold">
              {part === 'system' ? 'System prompt' : 'User template'}
            </label>
          </div>
          <textarea
            id="template-editor"
            className={`${textarea} ${PROMPT_BOX_HEIGHT} resize-none`}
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
                className="rounded bg-indigo-tint px-1.5 font-mono text-meta text-indigo"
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
        {dirty && (
          <span className="rounded-full bg-ochre-tint px-2 text-meta font-semibold text-ochre-ink">
            Unsaved edit
          </span>
        )}
        {error && (
          <span role="alert" className="text-crimson">
            {error}
          </span>
        )}
      </div>
    </Card>
  )
}
