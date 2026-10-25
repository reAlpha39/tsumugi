import type { JSX, ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

export type PillTone = 'neutral' | 'indigo' | 'moss' | 'ochre' | 'crimson'

export interface PillProps {
  tone?: PillTone
  icon?: LucideIcon
  className?: string
  children: ReactNode
}

const TONE_CLASSES: Record<PillTone, string> = {
  neutral: 'bg-paper text-muted',
  indigo: 'bg-indigo-tint text-indigo',
  moss: 'bg-moss-tint text-moss-ink',
  ochre: 'bg-ochre-tint text-ochre-ink',
  crimson: 'bg-crimson-tint text-crimson',
}

export function Pill({
  tone = 'neutral',
  icon: Icon,
  className = '',
  children,
}: PillProps): JSX.Element {
  return (
    <span
      className={[
        'inline-flex h-[22px] items-center gap-1.5 rounded-full px-2.5 text-meta font-medium whitespace-nowrap',
        TONE_CLASSES[tone],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {Icon && <Icon className="size-3.5" aria-hidden="true" />}
      {children}
    </span>
  )
}
