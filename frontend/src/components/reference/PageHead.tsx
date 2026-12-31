import type { JSX, ReactNode } from 'react'

/** A page's title with what belongs beside it, and its actions at the right; below the title where there is no room. */
export function PageHead({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }): JSX.Element {
  return (
    <header className="flex flex-wrap items-start gap-x-4 gap-y-3">
      <div className="flex min-w-0 flex-1 basis-60 flex-wrap items-center gap-x-3 gap-y-1">
        <h1 className="whitespace-nowrap text-page font-semibold">{title}</h1>
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 max-[720px]:basis-full">{actions}</div>}
    </header>
  )
}
