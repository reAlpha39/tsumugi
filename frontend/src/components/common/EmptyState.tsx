import type { JSX, ReactNode } from 'react'

interface Props {
  title: string
  /** A figure under the title, when there is one worth knowing. */
  note?: string | false
  /** The buttons that lead on. */
  children?: ReactNode
}

/** What a page or a pane shows when it has nothing to list: centred in the room its content would take. */
export function EmptyState({ title, note, children }: Props): JSX.Element {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 px-4 py-10 text-center">
      <div className="flex flex-col gap-1">
        <h2 className="text-[20px] font-semibold leading-[1.3] text-ink">{title}</h2>
        {note && <p className="text-body text-muted">{note}</p>}
      </div>
      {children && <div className="flex flex-wrap justify-center gap-2">{children}</div>}
    </div>
  )
}
