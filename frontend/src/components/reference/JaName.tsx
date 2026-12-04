import { Fragment, type JSX } from 'react'

/** A Japanese name that may break only after ・; the last resort is `overflow-wrap: anywhere` (tokens.css). */
export function JaName({ text }: { text: string }): JSX.Element {
  const parts = text.split(/(?<=・)/)
  return (
    <span lang="ja" className="ja-name">
      {parts.map((part, i) => (
        <Fragment key={i}>
          {i > 0 && <wbr />}
          {part}
        </Fragment>
      ))}
    </span>
  )
}
