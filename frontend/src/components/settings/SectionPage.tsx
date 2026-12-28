import type { JSX, ReactNode } from 'react'
import { NoticeBox } from '../common/NoticeBox'
import { ScrollRegion } from '../common/ScrollRegion'

export function SectionPage({
  title,
  help,
  actions,
  failed = false,
  scroll = true,
  children,
}: {
  title: string
  help?: ReactNode
  /** Buttons at the right end of the title's row. */
  actions?: ReactNode
  failed?: boolean
  scroll?: boolean
  children: ReactNode
}): JSX.Element {
  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {help && <p className="text-muted">{help}</p>}
        </div>
        {actions}
      </div>
      {failed ? (
        <NoticeBox tone="error">Could not load the settings.</NoticeBox>
      ) : scroll ? (
        <ScrollRegion label={title} className="relative flex flex-1 flex-col gap-3.5 pr-1">
          {children}
        </ScrollRegion>
      ) : (
        children
      )}
    </div>
  )
}
