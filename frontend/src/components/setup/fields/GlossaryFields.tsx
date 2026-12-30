import { useId, type JSX } from 'react'
import type { GlossaryCategory, GlossaryKind, GlossaryProposal, ProposalEdit } from '../../../types'

export interface FieldsProps<P> {
  item: P
  edit: ProposalEdit
  readOnly: boolean
  onChange: (patch: ProposalEdit) => void
}

const CATEGORIES: GlossaryCategory[] = ['location', 'item', 'concept', 'other']

export const FIELD_CLASS =
  'w-full rounded-control border border-field bg-input px-3 py-1.5 text-body [&:is(input,textarea):read-only]:opacity-50 disabled:opacity-50'

export function GlossaryFields({
  item,
  edit,
  readOnly,
  onChange,
}: FieldsProps<GlossaryProposal>): JSX.Element {
  const englishId = useId()
  const categoryId = useId()
  const noteId = useId()
  const kindId = useId()

  const english = edit.english ?? item.payload.english
  const category = edit.category ?? item.payload.category
  const entryNote = edit.entry_note ?? item.payload.entry_note
  const kind = edit.kind ?? item.payload.kind ?? 'fixed'  // a proposal from before kinds has none

  return (
    <>
      {item.status !== 'accepted' && (
        <p className="text-meta text-muted">
          {item.payload.english} in {item.payload.evidence.form_lines} of {item.payload.evidence.term_lines} lines
        </p>
      )}

      <div className="flex flex-col gap-3">
        <div>
          <label htmlFor={englishId} className="mb-1 block text-meta text-muted">
            English
          </label>
          <input
            id={englishId}
            type="text"
            value={english}
            onChange={(e) => onChange({ english: e.target.value })}
            readOnly={readOnly}
            className={FIELD_CLASS}
          />
        </div>
        <div>
          <label htmlFor={categoryId} className="mb-1 block text-meta text-muted">
            Category
          </label>
          <select
            id={categoryId}
            value={category}
            onChange={(e) => onChange({ category: e.target.value as GlossaryCategory })}
            disabled={readOnly}
            className={FIELD_CLASS}
          >
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={kindId} className="mb-1 block text-meta text-muted">
            Glossary kind
          </label>
          <select
            id={kindId}
            value={kind}
            onChange={(e) => onChange({ kind: e.target.value as GlossaryKind })}
            disabled={readOnly}
            className={FIELD_CLASS}
          >
            <option value="fixed">Fixed</option>
            <option value="flexible">Flexible</option>
          </select>
        </div>
        <div>
          <label htmlFor={noteId} className="mb-1 block text-meta text-muted">
            Note
          </label>
          <textarea
            id={noteId}
            rows={2}
            value={entryNote}
            onChange={(e) => onChange({ entry_note: e.target.value })}
            readOnly={readOnly}
            className={FIELD_CLASS}
          />
        </div>
      </div>
    </>
  )
}
