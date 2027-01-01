import type { CSSProperties, JSX, ReactNode, Ref, UIEventHandler } from 'react'

export interface ScrollRegionProps {
  label: string
  className?: string
  children: ReactNode
  onScroll?: UIEventHandler<HTMLDivElement>
  innerRef?: Ref<HTMLDivElement>
  style?: CSSProperties
  'aria-live'?: 'polite' | 'assertive'
  'data-layout-scroll'?: boolean // it is meant to scroll sideways; the layout sweep of the browser tests reads this
}

export function ScrollRegion({
  label,
  className = '',
  children,
  onScroll,
  innerRef,
  style,
  'aria-live': ariaLive,
  'data-layout-scroll': layoutScroll,
}: ScrollRegionProps): JSX.Element {
  return (
    <div
      role="region"
      aria-label={label}
      aria-live={ariaLive}
      data-layout-scroll={layoutScroll || undefined}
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
