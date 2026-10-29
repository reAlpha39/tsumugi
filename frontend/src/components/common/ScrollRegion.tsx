import type { JSX, ReactNode, Ref, UIEventHandler } from 'react'

export interface ScrollRegionProps {
  label: string
  className?: string
  children: ReactNode
  onScroll?: UIEventHandler<HTMLDivElement>
  innerRef?: Ref<HTMLDivElement>
  'aria-live'?: 'polite' | 'assertive'
}

export function ScrollRegion({
  label,
  className = '',
  children,
  onScroll,
  innerRef,
  'aria-live': ariaLive,
}: ScrollRegionProps): JSX.Element {
  return (
    <div
      role="region"
      aria-label={label}
      aria-live={ariaLive}
      tabIndex={0}
      ref={innerRef}
      onScroll={onScroll}
      className={['min-h-0 overflow-y-auto scroll-thin', className].filter(Boolean).join(' ')}
    >
      {children}
    </div>
  )
}
