import type { JSX } from 'react'
import { Link } from 'react-router'
import type { MissingRow } from '../../types'
import { NoticeBox } from '../common/NoticeBox'
import { SideCard } from '../common/SideCard'
import { WaitBars } from '../common/WaitBars'
import { referencePath } from './referenceUrl'

const LACK = { gender: 'gender', style: 'speaking style' }

const lackText = (lacks: MissingRow['lacks']) => {
  const text = lacks.map((lack) => LACK[lack]).join(', ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

// The name is the English one, else the one in the game.
const JAPANESE = /[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}]/u

function Rows({ slug, rows }: { slug: string; rows: MissingRow[] }): JSX.Element {
  return (
    <ul className="-mx-4 divide-y divide-rule">
      {rows.map(({ id, name, lacks }) => (
        <li key={id}>
          <Link
            to={referencePath(slug, 'characters', `c${id}`)}
            className="flex items-baseline justify-between gap-3 px-4 py-2 hover:bg-indigo-tint focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-indigo"
          >
            <span lang={JAPANESE.test(name) ? 'ja' : undefined} title={name} className="min-w-0 truncate">{name}</span>{' '}
            <span className="shrink-0 text-meta text-muted">{lackText(lacks)}</span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

/** The speakers without a gender or a speaking style. rows: null until they are read. */
export function MissingDetails({ slug, rows, hasCharacters, hasFailed }: {
  slug: string
  rows: MissingRow[] | null
  hasCharacters: boolean
  hasFailed: boolean
}): JSX.Element {
  const count = rows?.length ?? 0
  return (
    <SideCard
      title="Missing details"
      aside={count > 0 && <span className="text-meta text-muted">{count.toLocaleString('en-US')}</span>}
      heightClass="min-h-[150px] max-[1000px]:max-h-[320px]"
    >
      {hasFailed && <NoticeBox tone="error" className="my-2">Could not load.</NoticeBox>}
      {!rows && !hasFailed && <WaitBars rows={4} className="py-4" />}
      {rows && count === 0 && <p className="m-auto py-3 text-muted">{hasCharacters ? 'Nothing is missing' : 'No characters yet'}</p>}
      {rows && count > 0 && <Rows slug={slug} rows={rows} />}
    </SideCard>
  )
}
