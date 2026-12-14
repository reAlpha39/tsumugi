import type { JSX, ReactNode } from 'react'
import { ScrollRegion } from '../common/ScrollRegion'

export function SectionPage({
  title,
  help,
  failed = false,
  scroll = true,
  children,
}: {
  title: string
  help?: ReactNode
  failed?: boolean
  scroll?: boolean
  children: ReactNode
}): JSX.Element {
  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5">
      <div>
        <h2 className="text-base font-semibold">{title}</h2>
        {help && <p className="text-muted">{help}</p>}
      </div>
      {failed ? (
        <p role="alert" className="text-crimson">
          Could not load the settings.
        </p>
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
