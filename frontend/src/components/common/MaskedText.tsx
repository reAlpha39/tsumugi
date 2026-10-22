const PLACEHOLDER = /(\[\[T\d+\]\])/

/** Masked source or translation text: each [[Tn]] placeholder is a mono chip, the rest stays in the sans font. */
export function MaskedText({ text }: { text: string }) {
  return text.split(PLACEHOLDER).map((part, i) =>
    i % 2 === 1 ? (
      <span key={i} className="mx-0.5 rounded-control border border-rule px-1 font-mono text-meta">
        {part}
      </span>
    ) : (
      part
    ),
  )
}
