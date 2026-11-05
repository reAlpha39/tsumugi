import { useEffect, useRef, useState, type RefObject } from 'react'
import { Search, X } from 'lucide-react'
import { getFiles } from '../../services/api'
import type { FileOut } from '../../types'
import type { LineFilters } from './useLinePages'
import { useSearchShortcut } from '../../hooks/useSearchShortcut'

const DEBOUNCE_MS = 300
const control = 'h-8 rounded-control border border-rule bg-input px-2 text-body placeholder:text-muted text-ink flex-1 basis-40 min-w-0'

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
  inputRef,
}: {
  label: string
  placeholder?: string
  value: string
  onCommit: (text: string) => void
  inputRef: RefObject<HTMLInputElement | null>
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
  return (
    <div className="relative flex min-w-0 flex-1 basis-40">
      <Search size={16} aria-hidden="true" className="pointer-events-none absolute left-2 top-1/2 -translate-y-1/2 text-muted" />
      <input ref={inputRef} type="search" aria-label={label} placeholder={placeholder} value={text} onChange={(e) => setText(e.target.value)} className={`${control} pl-7 pr-8 [&::-webkit-search-cancel-button]:appearance-none`} />
      {text ? <button type="button" aria-label="Clear search" onClick={() => { setText(''); inputRef.current?.focus() }} className="absolute right-2 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded text-muted hover:text-ink"><X size={16} aria-hidden="true" /></button> : <kbd aria-hidden="true" className="absolute right-2 top-1/2 inline-flex h-5 -translate-y-1/2 items-center justify-center rounded border border-rule bg-paper px-1.5 text-meta leading-none text-muted">/</kbd>}
    </div>
  )
}

interface FilterBarProps {
  slug: string
  filters: LineFilters
  onChange: (patch: Partial<LineFilters>) => void
}

/** File, status, QC and unified text search filters for the Scripts grid. */
export function FilterBar({ slug, filters, onChange }: FilterBarProps) {
  const searchRef = useRef<HTMLInputElement>(null)
  useSearchShortcut(searchRef)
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
      <DebouncedInput inputRef={searchRef} label="Search" placeholder="Search speaker, text or #id" value={filters.q ?? ''} onCommit={(q) => onChange({ q: q || undefined })} />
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
      {filesFailed && <span className="text-meta text-crimson">Could not load the file list.</span>}
    </div>
  )
}
