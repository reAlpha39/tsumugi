import { render, screen, within } from '@testing-library/react'
import { Toaster } from '../components/common/Toaster'

/** Mount the app's Toaster beside whatever the test renders, so action errors can be read. */
export function mountToaster(): void {
  render(<Toaster />)
}

/** The newest toast shown. */
export function toast(): HTMLElement {
  const all = within(screen.getByRole('region', { name: 'Notifications' })).getAllByRole('alert')
  return all[all.length - 1]
}

export async function findToast(): Promise<HTMLElement> {
  const found = await screen.findByRole('region', { name: 'Notifications' })
  const all = within(found).getAllByRole('alert')
  return all[all.length - 1]
}
