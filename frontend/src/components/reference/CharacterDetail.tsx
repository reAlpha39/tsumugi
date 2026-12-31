import { useRef, useState, type JSX } from 'react'
import type { CharacterOut, CharacterProposal, GlossaryOut } from '../../types'
import { Fact, FactsStrip, None, Pair, TagsFact } from './CharacterFacts'
import { CharacterNames } from './CharacterNames'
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
  itemDrops: number // bumped when ?item= goes away (browser Back): the name popup starts over, closed
  busy: boolean
  onAcceptStyle: (style?: string) => void
  /** `namesTyped` says whether a name is typed and not saved, asked when the answer lands. */
  onRejectStyle: (namesTyped: () => boolean) => void
  onRestoreStyle: () => void
  onEdit: () => void
  onDelete: () => void
  onDirtyChange: (dirty: boolean) => void
  entries: GlossaryOut[] // the glossary, for the character's name rows
  characters: CharacterOut[] // every character, for Belongs to
  onNamesChanged: () => void // a name row was written: the tab re-reads
  onNamesDialogChange?: (open: boolean) => void
}

const BTN = 'rounded-control border border-rule px-2.5 py-1 text-meta text-ink hover:bg-paper disabled:opacity-50'
const H3 = 'mb-1.5 text-meta text-muted'
const WRAP = '[overflow-wrap:anywhere]'

/** The Japanese name first, then each alias once: an alias equal to the name (trimmed) is the name. */
const uniqueTags = (c: CharacterOut): string[] => [...new Set(tagsOf(c).map((t) => t.trim()).filter(Boolean))]

function Facts({ c }: { c: CharacterOut }): JSX.Element {
  return (
    <FactsStrip>
      <Fact label="Family name">{c.family_en || <None />}</Fact>
      <Fact label="Given name">{c.given_en || <None />}</Fact>
      <Fact label="Name box">{nameBoxOf(c) || <None />}</Fact>
      <Fact label="Gender">{c.gender || <None />}</Fact>
      <TagsFact tags={uniqueTags(c)} />
      <Fact label="Lines">{linesLabel(c.lines)}</Fact>
      <Fact label="VNDB">
        {c.vndb_char_id ? <a href={`https://vndb.org/${c.vndb_char_id}`} target="_blank" rel="noreferrer" className="text-indigo hover:underline">{c.vndb_char_id}</a> : <None />}
      </Fact>
    </FactsStrip>
  )
}

const CLEAN = { style: false, names: false }

export function CharacterDetail(p: CharacterDetailProps): JSX.Element {
  const { character: c, style } = p
  // Edit would unmount the style edit or the name popup and drop its text. The tab hears one flag: either is unsaved.
  // The ref is the truth for the report, so a callback from an older render never clears the other part.
  const parts = useRef(CLEAN)
  const [dirty, setDirty] = useState(CLEAN)
  const report = (part: 'style' | 'names') => (value: boolean) => {
    parts.current = { ...parts.current, [part]: value }
    setDirty(parts.current)
    p.onDirtyChange(parts.current.style || parts.current.names)
  }
  const styleChange = style && (
    <StyleChange
      key={style.id}
      slug={p.slug}
      proposal={style}
      busy={p.busy}
      onAccept={p.onAcceptStyle}
      onReject={() => p.onRejectStyle(() => parts.current.names)}
      onRestore={p.onRestoreStyle}
      onDirtyChange={report('style')}
      focused={p.focusStyle}
    />
  )
  const english = c ? c.name_en : style?.payload.held.name_en
  return (
    <div>
      <div className="flex items-start justify-between gap-4">
        <dl className="flex min-w-0 flex-wrap gap-x-10 gap-y-2">
          <Pair label="Japanese"><JaName text={c ? c.name_jp : (style?.key ?? '')} /></Pair>
          <Pair label="English">{english || <None />}</Pair>
        </dl>
        {c && (
          <div className="flex shrink-0 gap-2">
            <button type="button" disabled={p.busy || dirty.style || dirty.names} onClick={p.onEdit} className={BTN}>Edit</button>
            <ConfirmDelete key={c.id} disabled={p.busy} onConfirm={p.onDelete} />
          </div>
        )}
      </div>
      {c ? (
        <>
          <Facts c={c} />
          <CharacterNames key={`names-${c.id}-${p.itemDrops}`} slug={p.slug} character={c} entries={p.entries} characters={p.characters} onChanged={p.onNamesChanged} onDirtyChange={report('names')} onDialogChange={p.onNamesDialogChange} />
          <section className="mt-7">
            <h3 className={H3}>Speaking style</h3>
            <p className={`text-body ${WRAP}`}>{c.personality_prompt || <None />}</p>
            {styleChange}
          </section>
          {c.notes && (
            <section className="mt-7">
              <h3 className={H3}>Notes</h3>
              <p className={`text-body ${WRAP}`}>{c.notes}</p>
            </section>
          )}
          <SampleLines key={`lines-${c.id}`} slug={p.slug} params={{ character_id: c.id }} />
        </>
      ) : (
        styleChange
      )}
    </div>
  )
}
