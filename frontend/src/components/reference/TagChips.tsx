import type { JSX } from 'react'
import { control } from '../settings/fieldStyles'

const chip = 'inline-flex items-center gap-1 rounded-pill border border-rule bg-paper px-2 py-0.5 font-mono text-meta text-ink [overflow-wrap:anywhere]'

export interface TagChipsProps {
  name: string // the trimmed Japanese name, the fixed first chip
  aliases: string[]
  input: string
  onInput: (text: string) => void
  onAdd: () => void
  onRemove: (tag: string) => void
}

/** The Japanese name as a fixed chip, each alias with a ×, and an input that adds on Enter. */
export function TagChips({ name, aliases, input, onInput, onAdd, onRemove }: TagChipsProps): JSX.Element {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap gap-1.5">
        {name && <span data-testid="tag-chip" lang="ja" className={chip}>{name}</span>}
        {aliases.map((tag) => (
          <span key={tag} data-testid="tag-chip" lang="ja" className={chip}>
            {tag}
            <button type="button" aria-label={`Remove ${tag}`} onClick={() => onRemove(tag)} className="text-muted hover:text-crimson">×</button>
          </span>
        ))}
      </div>
      <input
        aria-label="Add a speaker tag" placeholder="Add a tag" className={`${control} w-full`} value={input}
        onChange={(e) => onInput(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' || e.nativeEvent.isComposing) return
          e.preventDefault()
          onAdd()
        }}
      />
    </div>
  )
}
