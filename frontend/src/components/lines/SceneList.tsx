import { useEffect, useRef, useState } from 'react'
import { Search } from 'lucide-react'
import type { FileOut } from '../../types'
import { Card } from '../common/Card'
import { sceneProgress } from './scriptsModel'
import { NoticeBox } from '../common/NoticeBox'

interface SceneListProps {
  files: FileOut[] | null
  failed: boolean
  selectedId: number | null
  matches: Record<string, number> | null
  narrowId: number | null
  onSelect(id: number): void
  onNarrow(id: number | null): void
}

export function SceneList({ files, failed, selectedId, matches, narrowId, onSelect, onNarrow }: SceneListProps) {
  const [find, setFind] = useState('')
  const matching = (files ?? []).filter(file => matches === null || (matches[String(file.id)] ?? 0) > 0)
  const shown = matching.filter(file => file.relative_path.toLowerCase().includes(find.toLowerCase()))
    .sort((a, b) => a.relative_path.localeCompare(b.relative_path))
  // A scene picked elsewhere (a log link, a reload) is brought into view in the list once, when it changes.
  const selectedButton = useRef<HTMLButtonElement | null>(null)
  const shownSelected = matches === null ? selectedId : narrowId
  const loaded = files !== null
  useEffect(() => {
    selectedButton.current?.scrollIntoView?.({ block: 'nearest' })
  }, [shownSelected, loaded])
  const totalMatches = matches === null ? 0 : Object.values(matches).reduce((sum, count) => sum + count, 0)

  return (
    <Card as="aside" aria-label="Scenes" className="flex min-h-0 flex-col overflow-hidden">
      <header className="border-b border-rule px-5 py-[18px] max-[720px]:px-4">
        <div className="relative">
          <Search aria-hidden="true" size={16} className="absolute left-2 top-2 text-muted" />
          <input aria-label="Find a scene" placeholder="Find a scene" value={find} onChange={event => setFind(event.target.value)} className="h-8 w-full rounded-control border border-field bg-input pl-7 pr-2 text-body hover:border-muted" />
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-auto py-[6px]">
        {failed ? <div className="px-5 py-2"><NoticeBox tone="error">Could not load the scenes.</NoticeBox></div> : files === null ? <p className="shown-late px-5 py-2 text-body text-muted">Loading scenes…</p> : <>
          {matches !== null && <button type="button" aria-pressed={narrowId === null} onClick={() => onNarrow(null)} className={`flex w-full justify-between border-b border-rule px-5 py-2.5 max-[720px]:px-4 text-left text-body ${narrowId === null ? 'bg-indigo-tint font-medium text-indigo' : ''}`}><span>All matching scenes</span><span>{totalMatches}</span></button>}
          {shown.map(file => {
            const progress = sceneProgress(file)
            const count = matches?.[String(file.id)] ?? 0
            const selected = matches === null ? selectedId === file.id : narrowId === file.id
            return <button type="button" data-layout-multiline key={file.id} ref={selected ? selectedButton : undefined} aria-pressed={selected} onClick={() => matches === null ? onSelect(file.id) : onNarrow(selected ? null : file.id)} className={`grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-1 border-l-[3px] pl-[17px] pr-5 py-[11px] max-[720px]:pl-[13px] max-[720px]:pr-4 text-left text-body hover:bg-indigo-tint ${selected ? 'border-l-indigo-solid bg-indigo-tint' : 'border-l-transparent'}`}>
              <span className="truncate" title={file.relative_path}>{file.relative_path}</span>
              {matches !== null ? <span className="font-semibold text-indigo">{count}</span> : file.triage > 0 ? <span className="font-semibold text-ochre-ink" title={`${file.triage} in Triage`}>{file.triage}</span> : <span />}
              <span aria-hidden="true" className="col-span-2 flex h-[3px] overflow-hidden rounded-sm bg-rule"><span className="bg-moss" style={{ width: `${file.lines ? progress.accepted / file.lines * 100 : 0}%` }} /><span className="bg-indigo-line" style={{ width: `${file.lines ? progress.drafted / file.lines * 100 : 0}%` }} /></span>
              <span className="col-span-2 text-meta text-muted">{matches === null ? progress.text : `${count} ${count === 1 ? 'match' : 'matches'}`}</span>
            </button>
          })}
        </>}
      </div>
      {files !== null && !failed && <footer className="flex justify-between gap-2 border-t border-rule px-5 py-3 max-[720px]:px-4 text-meta text-muted"><span>{matches === null ? shown.length : matching.length} of {files.length} {files.length === 1 ? 'scene' : 'scenes'}{matches !== null ? (matching.length === 1 ? ' matches' : ' match') : ''}</span></footer>}
    </Card>
  )
}
