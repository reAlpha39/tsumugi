import { Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useSearchShortcut } from '../../hooks/useSearchShortcut'

const COMMIT_DELAY_MS = 300

interface ProjectSearchProps {
  value: string
  onCommit: (q: string) => void
  className?: string
}

/** The page header's search over every scene: text, speaker or #id. Typing commits after a pause; Esc clears. */
export function ProjectSearch({ value, onCommit, className = '' }: ProjectSearchProps) {
  const input = useRef<HTMLInputElement>(null)
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    if (value !== text.trim()) setText(value) // our own trimmed commit coming back keeps a trailing space being typed
  }
  useSearchShortcut(input)
  const commit = useRef(onCommit)
  useEffect(() => { commit.current = onCommit })

  useEffect(() => {
    if (text.trim() === value) return
    const timer = setTimeout(() => commit.current(text.trim()), COMMIT_DELAY_MS)
    return () => clearTimeout(timer)
  }, [text, value])

  return (
    <div className={`relative ${className}`}>
      <Search aria-hidden="true" size={16} className="absolute left-2.5 top-2 text-muted" />
      <input
        ref={input}
        type="search"
        aria-label="Search all scenes"
        placeholder="Search all scenes: text, speaker or #id"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== 'Escape') return
          e.preventDefault() // Esc here clears the search and does nothing else
          e.stopPropagation()
          setText('')
          if (value) onCommit('')
        }}
        className="h-8 w-full rounded-control border border-rule bg-input pl-8 pr-8 text-body hover:border-indigo-line focus-visible:border-indigo focus-visible:outline-none [&::-webkit-search-cancel-button]:hidden"
      />
      {!text && (
        <span aria-hidden="true" className="pointer-events-none absolute right-2 top-1.5 rounded-[4px] border border-rule px-1.5 text-meta text-muted">/</span>
      )}
    </div>
  )
}
