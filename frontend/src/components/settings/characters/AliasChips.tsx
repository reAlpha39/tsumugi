import { X } from 'lucide-react'
import type { ChangeEvent, JSX, KeyboardEvent } from 'react'
import { addAlias } from './characterDraft'

export interface AliasChipsProps {
  id?: string
  aliases: string[]
  input: string
  onAliases: (aliases: string[]) => void
  onInput: (input: string) => void
  disabled?: boolean
}

export function AliasChips({
  id,
  aliases,
  input,
  onAliases,
  onInput,
  disabled = false,
}: AliasChipsProps): JSX.Element {
  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value
    if (val.includes(',')) {
      const parts = val.split(',')
      const toCommit = parts.slice(0, -1)
      const remainder = parts[parts.length - 1]
      let currentAliases = aliases
      for (const part of toCommit) {
        currentAliases = addAlias(currentAliases, part)
      }
      onAliases(currentAliases)
      onInput(remainder)
    } else {
      onInput(val)
    }
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      if (input.trim() !== '') {
        onAliases(addAlias(aliases, input))
        onInput('')
      }
    }
  }

  const handleRemove = (index: number) => {
    onAliases(aliases.filter((_, i) => i !== index))
  }

  return (
    <div className="flex min-h-[34px] w-full flex-wrap items-center gap-1.5 rounded-control border border-rule bg-input px-2.5 py-1 text-body text-ink focus-within:border-indigo-solid">
      {aliases.map((alias, index) => (
        <span
          key={`${alias}-${index}`}
          className="inline-flex items-center gap-1 rounded-full border border-rule bg-paper px-2 py-0.5 text-meta text-ink"
        >
          <span>{alias}</span>
          <button
            type="button"
            disabled={disabled}
            aria-label={`Remove alias ${alias}`}
            onClick={() => handleRemove(index)}
            className="text-muted hover:text-ink disabled:opacity-50"
          >
            <X size={12} aria-hidden="true" />
          </button>
        </span>
      ))}
      <input
        id={id}
        aria-label="Aliases"
        type="text"
        value={input}
        disabled={disabled}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        className="min-w-[100px] flex-1 border-none bg-transparent p-0 text-body text-ink placeholder:text-muted focus:outline-none disabled:opacity-50"
      />
    </div>
  )
}
