import { screen, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { Toaster } from '../components/common/Toaster'

/** Render `ui` with the app's Toaster beside it, so action errors can be read. */
export function withToaster(ui: ReactNode): ReactNode {
  return (
    <>
      {ui}
      <Toaster />
    </>
  )
}

function region(): HTMLElement {
  return screen.getByRole('region', { name: 'Notifications' })
}

/** The newest toast shown. */
export function toast(): HTMLElement {
  const all = within(region()).getAllByRole('alert')
  return all[all.length - 1]
}

export async function findToast(): Promise<HTMLElement> {
  const found = await screen.findByRole('region', { name: 'Notifications' })
  const all = within(found).getAllByRole('alert')
  return all[all.length - 1]
}
