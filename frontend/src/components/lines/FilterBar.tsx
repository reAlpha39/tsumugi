import { useEffect, useState } from 'react'
import { getFiles } from '../../services/api'
import type { FileOut } from '../../types'
import type { LineFilters } from './useLinePages'

const DEBOUNCE_MS = 300
const control = 'h-8 rounded-control border border-rule bg-input px-2 text-body placeholder:text-muted flex-1 basis-40 min-w-0'

const STATUSES = [
  ['untranslated', 'Untranslated'],
  ['drafted', 'Drafted'],
  ['accepted', 'Accepted'],
  ['reviewed', 'Edited'],
  ['approved', 'Approved'],
  ['orphaned', 'Orphaned'],
]
const QC = [
  ['clean', 'Clean'],
  ['warning', 'Warning'],
  ['error', 'Error'],
]

/** A text box that reports its text 300 ms after the last keystroke. */
function DebouncedInput({
  label,
  placeholder = label,
  value,
  onCommit,
}: {
  label: string
  placeholder?: string
  value: string
  onCommit: (text: string) => void
}) {
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    // The filter was changed from outside (a link opened a line): show it, and do not commit the old text again.
    setSeen(value)
    setText(value)
  }
  useEffect(() => {
    if (text === value) return
    const timer = setTimeout(() => onCommit(text), DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [text, value, onCommit])
  return <input type="search" aria-label={label} placeholder={placeholder} value={text} onChange={(e) => setText(e.target.value)} className={`${control}`} />
}

interface FilterBarProps {
  slug: string
  filters: LineFilters
  onChange: (patch: Partial<LineFilters>) => void
}

/** File, speaker, status, QC and text filters for the All lines grid. */
export function FilterBar({ slug, filters, onChange }: FilterBarProps) {
  const [files, setFiles] = useState<FileOut[]>([])
  const [filesFailed, setFilesFailed] = useState(false)

  useEffect(() => {
    let current = true
    getFiles(slug).then(
      (loaded) => current && setFiles(loaded),
      () => current && setFilesFailed(true),
    )
    return () => {
      current = false
    }
  }, [slug])

  return (
    <div className="flex flex-wrap items-center gap-2">
      <select
        aria-label="File"
        value={filters.file_id ?? ''}
        onChange={(e) => onChange({ file_id: e.target.value ? Number(e.target.value) : undefined })}
        className={`${control}`}
      >
        <option value="">All files</option>
        {files.map((file) => (
          <option key={file.id} value={file.id}>
            {file.relative_path}
          </option>
        ))}
      </select>
      <DebouncedInput label="Speaker" value={filters.speaker ?? ''} onCommit={(speaker) => onChange({ speaker: speaker || undefined })} />
      <select aria-label="Status" value={filters.status ?? ''} onChange={(e) => onChange({ status: e.target.value || undefined })} className={control}>
        <option value="">All statuses</option>
        {STATUSES.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <select aria-label="QC" value={filters.qc ?? ''} onChange={(e) => onChange({ qc: e.target.value || undefined })} className={control}>
        <option value="">All QC</option>
        {QC.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <DebouncedInput label="Search" placeholder="Search text or #id" value={filters.q ?? ''} onCommit={(q) => onChange({ q: q || undefined })} />
      {filesFailed && <span className="text-meta text-crimson">Could not load the file list.</span>}
    </div>
  )
}
