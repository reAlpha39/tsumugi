import { ChevronLeft } from 'lucide-react'
import type { JSX, ReactNode } from 'react'

export interface ListDetailProps {
  list: ReactNode
  detail: ReactNode
  /** On a phone (up to 720px) one side shows at a time: the detail while this is true, else the list. */
  open: boolean
  onBack: () => void
}

/** A list card beside the detail of its selected row. */
export function ListDetail({ list, detail, open, onBack }: ListDetailProps): JSX.Element {
  return (
    <div className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] gap-3.5 xl:grid-cols-[380px_minmax(0,1fr)] max-[720px]:grid-cols-1">
      <div className={`flex min-h-0 min-w-0 flex-col *:flex-1 ${open ? 'max-[720px]:hidden' : ''}`}>{list}</div>
      <div className={`flex min-h-0 min-w-0 flex-col ${open ? '' : 'max-[720px]:hidden'}`}>
        <button type="button" aria-label="Back to list" onClick={onBack} className="hidden h-8 shrink-0 items-center gap-1 self-start pr-3 text-body text-indigo max-[720px]:inline-flex">
          <ChevronLeft size={16} aria-hidden="true" />List
        </button>
        <div className="flex min-h-0 flex-1 flex-col *:flex-1">{detail}</div>
      </div>
    </div>
  )
}
