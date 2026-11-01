import { useState } from 'react'
import { Card } from '../common/Card'
import { Pill } from '../common/Pill'
import type { OverviewFile } from '../../types'

export const FILES_SHOWN = 8

const COLUMNS = '@min-[640px]:grid-cols-[minmax(0,1fr)_5rem_6rem_3rem_7rem]'

/** A file's share done; a file with no lines gives 0, never NaN. */
const percentOf = (f: OverviewFile): number => (f.lines === 0 ? 0 : Math.round((f.done / f.lines) * 100))

function FileLine({ file }: { file: OverviewFile }) {
  const percent = percentOf(file)
  return (
    <li className={`grid grid-cols-1 items-center gap-x-3 gap-y-1 py-2 text-body ${COLUMNS}`}>
      <span className="min-w-0 truncate font-medium" title={file.path}>
        {file.path}
      </span>
      <div className="flex items-center gap-3 text-muted @min-[640px]:contents">
        <span className="@min-[640px]:text-right">{`${file.lines} lines`}</span>
        <div aria-hidden="true" className="h-1.5 w-24 shrink-0 overflow-hidden rounded-full bg-paper">
          <div className="h-full bg-moss" style={{ width: `${percent}%` }} />
        </div>
        <span className="text-ink @min-[640px]:text-right">{`${percent}%`}</span>
        {file.triage > 0 && <Pill tone="ochre" className="justify-self-start">{`${file.triage} in Triage`}</Pill>}
      </div>
    </li>
  )
}

/** The script files, triage files first (the backend sorts them); the first few show, the rest on request. */
export function FilesCard({ files }: { files: OverviewFile[] }) {
  const [expanded, setExpanded] = useState(false)
  const shown = expanded ? files : files.slice(0, FILES_SHOWN)
  return (
    <Card as="section" aria-labelledby="overview-files" className="px-5 py-4">
      <h3 id="overview-files" className="text-pane font-semibold">
        Files
      </h3>
      {files.length === 0 ? (
        <p className="mt-2 text-body text-muted">No script files yet.</p>
      ) : (
        <ul className="mt-2 divide-y divide-rule border-t border-rule">
          {shown.map((file) => (
            <FileLine key={file.id} file={file} />
          ))}
        </ul>
      )}
      {files.length > FILES_SHOWN && (
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((open) => !open)}
          className="mt-2 text-body font-medium text-indigo hover:underline"
        >
          {expanded ? 'Show fewer' : `Show all (${files.length})`}
        </button>
      )}
    </Card>
  )
}
