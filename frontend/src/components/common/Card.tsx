import type { HTMLAttributes, JSX, ReactNode } from 'react'

export interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: 'div' | 'section' | 'aside'
  className?: string
  children: ReactNode
}

export function Card({
  as: Component = 'div',
  className = '',
  children,
  ...rest
}: CardProps): JSX.Element {
  return (
    <Component
      data-select-scope
      className={['rounded-card border border-rule bg-surface', className].filter(Boolean).join(' ')}
      {...rest}
    >
      {children}
    </Component>
  )
}
