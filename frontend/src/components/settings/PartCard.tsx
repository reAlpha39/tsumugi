import { useId, type JSX, type ReactNode } from 'react'
import { Card } from '../common/Card'

export function PartCard({
  id,
  title,
  children,
}: {
  id?: string
  title: string
  children: ReactNode
}): JSX.Element {
  const generatedId = useId()
  const headingId = id ? `${id}-heading` : generatedId

  return (
    <Card as="section" id={id} aria-labelledby={headingId} className="px-5 py-4">
      <h3 id={headingId} className="mb-2 text-pane font-semibold">
        {title}
      </h3>
      {children}
    </Card>
  )
}
