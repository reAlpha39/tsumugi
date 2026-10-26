import { useId, type JSX } from 'react'
import type { CharacterProposal } from '../../../types'
import { FIELD_CLASS, type FieldsProps } from './GlossaryFields'

export function CharacterFields({
  item,
  edit,
  readOnly,
  onChange,
}: FieldsProps<CharacterProposal>): JSX.Element {
  const nameId = useId()
  const styleId = useId()

  const name = edit.name ?? item.payload.name
  const style = edit.style ?? item.payload.style

  return (
    <div className="flex flex-col gap-4">
      {!item.payload.is_new ? (
        <div className="rounded-control border border-rule bg-paper p-3 text-body">
          <h4 className="mb-1 text-meta font-medium text-muted">Held</h4>
          <div className="flex flex-col gap-1 text-body">
            <div>
              <span className="text-meta text-muted">English name: </span>
              <span className="text-ink">{item.payload.held.name_en || 'No English name yet'}</span>
            </div>
            <div>
              <span className="text-meta text-muted">Gender: </span>
              <span className="text-ink">{item.payload.held.gender || 'unspecified'}</span>
            </div>
            {item.payload.held.notes && (
              <div>
                <span className="text-meta text-muted">Notes: </span>
                <span className="text-ink">{item.payload.held.notes}</span>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div>
          <label htmlFor={nameId} className="mb-1 block text-meta text-muted">
            English name
          </label>
          <input
            id={nameId}
            type="text"
            value={name}
            onChange={(e) => onChange({ name: e.target.value })}
            readOnly={readOnly}
            className={FIELD_CLASS}
          />
        </div>
      )}

      <div>
        <div className="mb-1 flex items-baseline justify-between gap-2">
          <label htmlFor={styleId} className="text-meta text-muted">
            Speaking style
          </label>
          <span className="text-meta text-muted">
            The draft prompt uses the first 300 characters.
          </span>
        </div>
        <textarea
          id={styleId}
          rows={3}
          value={style}
          onChange={(e) => onChange({ style: e.target.value })}
          readOnly={readOnly}
          className={FIELD_CLASS}
        />
      </div>
    </div>
  )
}
