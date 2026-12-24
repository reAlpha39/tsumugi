import { CircleAlert, Info } from 'lucide-react'
import type { ReactNode } from 'react'

const TONES = {
  info: { role: 'note', Icon: Info, box: 'border-rule text-muted', icon: '' },
  error: { role: 'alert', Icon: CircleAlert, box: 'border-bad-line bg-bad-bg text-ink', icon: 'text-crimson' },
}

interface Props {
  tone?: keyof typeof TONES
  /** A button that answers the notice, such as Retry. */
  action?: ReactNode
  /** The notice sits on the page itself, not in a card, so it takes the card's fill to stand out. */
  onPage?: boolean
  className?: string
  children: ReactNode
}

/** A notice or an error that stays on the page. An error about one input stays under that input, without a box. */
export function NoticeBox({ tone = 'info', action, onPage = false, className = '', children }: Props) {
  const { role, Icon, box, icon } = TONES[tone]
  const fill = tone === 'error' ? '' : onPage ? 'bg-surface' : 'bg-paper'
  return (
    <div role={role} className={`flex items-center gap-3 rounded-control border px-3 py-2.5 text-body ${box} ${fill} ${className}`}>
      <div className="flex min-w-0 flex-1 gap-2">
        <Icon size={16} aria-hidden="true" className={`mt-0.5 shrink-0 ${icon}`} />
        <div className="min-w-0 flex-1 [overflow-wrap:anywhere]">{children}</div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}
