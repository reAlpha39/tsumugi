import type { JSX, ReactNode } from 'react'
import type { CharacterOut, CharacterProposal } from '../../types'
import { ConfirmDelete } from './ConfirmDelete'
import { JaName } from './JaName'
import { linesLabel, nameBoxOf, tagsOf } from './characterRows'
import { SampleLines } from './SampleLines'
import { StyleChange } from './StyleChange'

export interface CharacterDetailProps {
  slug: string
  character: CharacterOut | null // null: a style proposal whose character is gone
  style: CharacterProposal | null // the style proposal this view shows, if any
  focusStyle: boolean
  busy: boolean
  error: string | null
  onAcceptStyle: (style?: string) => void
  onRejectStyle: () => void
  onRestoreStyle: () => void
  onEdit: () => void
  onDelete: () => void
  onDirtyChange: (dirty: boolean) => void
}

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'
const H3 = 'mb-1.5 text-meta text-muted'
const WRAP = '[overflow-wrap:anywhere]'
const none = <span className="text-muted">none</span>

function Pair({ label, children }: { label: string; children: ReactNode }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={`text-[20px] font-semibold leading-[1.3] text-ink ${WRAP}`}>{children}</dd>
    </div>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-meta text-muted">{label}</dt>
      <dd className={`text-body ${WRAP}`}>{children}</dd>
    </div>
  )
}

/** The Japanese name first, then each alias once: an alias equal to the name (trimmed) is the name. */
const uniqueTags = (c: CharacterOut): string[] => [...new Set(tagsOf(c).map((t) => t.trim()).filter(Boolean))]

function Facts({ c }: { c: CharacterOut }): JSX.Element {
  return (
    <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 border-y border-rule py-2">
      <Fact label="Family name">{c.family_en || none}</Fact>
      <Fact label="Given name">{c.given_en || none}</Fact>
      <Fact label="Name box">{nameBoxOf(c) || none}</Fact>
      <Fact label="Gender">{c.gender || none}</Fact>
      <Fact label="Speaker tags">
        <span className="flex flex-wrap gap-1.5">
          {uniqueTags(c).map((tag) => (
            <span key={tag} data-testid="tag-chip" lang="ja" className="rounded-pill border border-rule bg-paper px-2 py-0.5 font-mono text-meta">{tag}</span>
          ))}
        </span>
      </Fact>
      <Fact label="Lines">{linesLabel(c.lines)}</Fact>
      <Fact label="VNDB">
        {c.vndb_char_id ? <a href={`https://vndb.org/${c.vndb_char_id}`} target="_blank" rel="noreferrer" className="text-indigo hover:underline">{c.vndb_char_id}</a> : none}
      </Fact>
    </dl>
  )
}

export function CharacterDetail(p: CharacterDetailProps): JSX.Element {
  const { character: c, style } = p
  const styleChange = style && (
    <StyleChange
      key={style.id}
      slug={p.slug}
      proposal={style}
      busy={p.busy}
      onAccept={p.onAcceptStyle}
      onReject={p.onRejectStyle}
      onRestore={p.onRestoreStyle}
      onDirtyChange={p.onDirtyChange}
      focused={p.focusStyle}
    />
  )
  const english = c ? c.name_en : style?.payload.held.name_en
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <dl className="flex min-w-0 flex-wrap gap-x-10 gap-y-2">
          <Pair label="Japanese"><JaName text={c ? c.name_jp : (style?.key ?? '')} /></Pair>
          <Pair label="English">{english || none}</Pair>
        </dl>
        {c && (
          <div className="flex shrink-0 gap-2">
            <button type="button" disabled={p.busy} onClick={p.onEdit} className={BTN}>Edit</button>
            <ConfirmDelete key={c.id} disabled={p.busy} onConfirm={p.onDelete} />
          </div>
        )}
      </div>
      {p.error && <p role="alert" className="mt-3 text-body text-crimson">{p.error}</p>}
      {c ? (
        <>
          <Facts c={c} />
          <section className="mt-7">
            <h3 className={H3}>Speaking style</h3>
            <p className={`text-body ${WRAP}`}>{c.personality_prompt || none}</p>
            {styleChange}
          </section>
          {c.notes && (
            <section className="mt-7">
              <h3 className={H3}>Notes</h3>
              <p className={`text-body ${WRAP}`}>{c.notes}</p>
            </section>
          )}
          <SampleLines key={c.id} slug={p.slug} params={{ character_id: c.id }} />
        </>
      ) : (
        styleChange
      )}
    </div>
  )
}
