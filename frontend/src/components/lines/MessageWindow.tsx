import type { Preview } from '../../types'

export type MessageWindowSize = 'pane' | 'wide'

interface MessageWindowProps {
  speaker: string | null
  preview: Preview
  size?: MessageWindowSize
  /** False when the caller writes its own fit line. */
  showFit?: boolean
}

/** The in-game textbox: the translation wrapped at the game's width, with a fit check underneath. */
export function MessageWindow({ speaker, preview, size = 'pane', showFit = true }: MessageWindowProps) {
  const { lines, fits, chars_per_line, lines_per_box } = preview
  if (lines.length === 0) return <p className="text-body text-muted">Not translated yet</p>

  const longestRow = Math.max(0, ...lines.map((row) => [...row].length))
  const caption = fits
    ? `Fits in ${lines.length} of ${lines_per_box} lines, longest row ${longestRow} of ${chars_per_line}`
    : `Overflows: ${lines.length} of ${lines_per_box} lines, longest row ${longestRow} of ${chars_per_line}`

  return (
    <div>
      <div className="@container w-full">
        {speaker && (
          <span className="inline-block rounded-t-control bg-indigo-solid px-2.5 text-meta font-medium text-white">
            {speaker}
          </span>
        )}
        <div
          className={`overflow-x-auto rounded-window ${speaker ? 'rounded-tl-none' : ''} border border-textbox-line bg-textbox px-3 py-2.5 font-mono leading-[18px] text-textbox-ink`}
          // Reserve the box's horizontal padding and borders before sizing the text.
          style={{ fontSize: `max(9px, min(${size === 'wide' ? 12 : 11}px, calc((100cqi - 26px) / (${Math.max(chars_per_line, longestRow)} * 0.6))))` }}
        >
          {/* The rows are already wrapped at the game's width, so a narrow container scrolls the box instead of wrapping them again. */}
          <div data-testid="message-text" style={{ width: `${chars_per_line}ch` }}>
            {lines.map((text, i) => (
              <p key={i} className="min-h-[18px] whitespace-pre">
                {text}
              </p>
            ))}
          </div>
        </div>
      </div>
      {showFit && (
        <p className={`mt-1 text-meta ${fits ? 'text-muted' : 'text-crimson'}`}>
          {caption}
        </p>
      )}
    </div>
  )
}
