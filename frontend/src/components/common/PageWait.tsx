import type { JSX } from 'react'
import { NoticeBox } from './NoticeBox'

/** A page before its first read lands: only its title, where it will stand, since buttons or "nothing yet" could be
 *  wrong. With `error` that read failed. */
export function PageWait({ title, error }: { title: string; error?: string | false }): JSX.Element {
  return (
    <div aria-busy={!error} className="flex flex-col gap-3.5 p-5 max-[720px]:p-4">
      <h1 className="whitespace-nowrap text-page font-semibold">{title}</h1>
      {error && <NoticeBox tone="error">{error}</NoticeBox>}
    </div>
  )
}
