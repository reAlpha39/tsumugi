import type { ReactElement } from 'react'
import { render, type RenderResult } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'

export function renderWithDataRouter(
  ui: ReactElement,
  entries: string | string[],
  initialIndex?: number,
): RenderResult & { router: ReturnType<typeof createMemoryRouter> } {
  const initialEntries = typeof entries === 'string' ? [entries] : entries
  const router = createMemoryRouter([{ path: '*', element: ui }], {
    initialEntries,
    initialIndex,
  })
  const result = render(<RouterProvider router={router} />)
  return { ...result, router }
}
