import { render, screen } from '@testing-library/react'
import { Toaster } from '../components/common/Toaster'
import type { ToastTone } from '../components/common/toast'

/** Mount the app's Toaster beside whatever the test renders, so what a button answers can be read. */
export function mountToaster(): void {
  render(<Toaster />)
}

const newest = (region: HTMLElement): HTMLElement => {
  const all = region.querySelectorAll<HTMLElement>('[role="alert"], [role="status"]')
  return all[all.length - 1]
}

/** The newest toast shown. */
export function toast(): HTMLElement {
  return newest(screen.getByRole('region', { name: 'Notifications' }))
}

export async function findToast(): Promise<HTMLElement> {
  return newest(await screen.findByRole('region', { name: 'Notifications' }))
}

/** The tone of the newest toast, as its icon says it. */
export function toastTone(): ToastTone {
  return toast().querySelector<HTMLElement>('[data-tone]')!.dataset.tone as ToastTone
}
