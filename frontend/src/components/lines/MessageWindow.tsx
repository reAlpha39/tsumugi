import type { Preview } from '../../types'

interface MessageWindowProps {
  speaker: string | null
  preview: Preview
}

/** The in-game textbox: the translation wrapped at the game's width, with a fit check underneath. */
export function MessageWindow({ speaker, preview }: MessageWindowProps) {
  const { lines, fits, chars_per_line, lines_per_box } = preview
  if (lines.length === 0) return <p className="text-body text-muted">Not translated yet</p>
  return (
    <div>
      <div className="w-fit max-w-full">
        {speaker && (
          <span className="inline-block rounded-t-window bg-indigo-solid px-3 text-meta font-medium text-white">
            {speaker}
          </span>
        )}
        <div className={`overflow-x-auto rounded-window ${speaker ? 'rounded-tl-none' : ''} bg-textbox px-4 py-3 font-mono text-body text-textbox-ink`}>
          {/* The rows are already wrapped at the game's width, so a narrow container scrolls the box instead of wrapping them again. */}
          <div data-testid="message-text" style={{ width: `${chars_per_line}ch` }}>
            {lines.map((text, i) => (
              <p key={i} className="min-h-5 whitespace-pre">
                {text}
              </p>
            ))}
          </div>
        </div>
      </div>
      <p className={`mt-1 text-meta ${fits ? 'text-muted' : 'text-crimson'}`}>
        {fits ? `Fits in ${lines.length} of ${lines_per_box} lines` : `Overflows: ${lines.length} of ${lines_per_box} lines`}
      </p>
    </div>
  )
}
