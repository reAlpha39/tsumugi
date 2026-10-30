import { useId, type JSX } from 'react'
import type { StyleGuideProposal } from '../../../types'
import { FIELD_CLASS, type FieldsProps } from './GlossaryFields'

export function StyleGuideFields({
  item,
  edit,
  readOnly,
  onChange,
}: FieldsProps<StyleGuideProposal>): JSX.Element {
  const currentId = useId()
  const proposedId = useId()

  const text = edit.text ?? item.payload.text

  return (
    <div className="@container">
      <div className="grid grid-cols-1 gap-4 @min-[720px]:grid-cols-2">
        <div>
          <label htmlFor={currentId} className="mb-1 block text-meta text-muted">
            Current guide
          </label>
          <textarea
            id={currentId}
            rows={10}
            value={item.payload.based_on}
            readOnly
            className={FIELD_CLASS}
          />
        </div>
        <div>
          <label htmlFor={proposedId} className="mb-1 block text-meta text-muted">
            Proposed guide
          </label>
          <textarea
            id={proposedId}
            rows={10}
            value={text}
            onChange={(e) => onChange({ text: e.target.value })}
            readOnly={readOnly}
            className={FIELD_CLASS}
          />
        </div>
      </div>
    </div>
  )
}
