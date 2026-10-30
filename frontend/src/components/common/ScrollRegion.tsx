import type { CSSProperties, JSX, ReactNode, Ref, UIEventHandler } from 'react'

export interface ScrollRegionProps {
  label: string
  className?: string
  children: ReactNode
  onScroll?: UIEventHandler<HTMLDivElement>
  innerRef?: Ref<HTMLDivElement>
  style?: CSSProperties
  'aria-live'?: 'polite' | 'assertive'
}

export function ScrollRegion({
  label,
  className = '',
  children,
  onScroll,
  innerRef,
  style,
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
      style={style}
      className={['min-h-0 overflow-y-auto scroll-thin', className].filter(Boolean).join(' ')}
    >
      {children}
    </div>
  )
}
