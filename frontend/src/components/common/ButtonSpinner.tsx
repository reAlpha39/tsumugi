import { LoaderCircle } from 'lucide-react'

/** Spins inside a button while its own request is out. */
export function ButtonSpinner({ on }: { on: boolean }) {
  return on ? <LoaderCircle data-testid="button-spinner" className="size-3.5 shrink-0 animate-spin" aria-hidden /> : null
}
