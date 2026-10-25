import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useBlocker } from 'react-router'
import { renderWithDataRouter } from './dataRouter'

function Guard({ shouldBlock = true }: { shouldBlock?: boolean }) {
  const blocker = useBlocker(shouldBlock)
  if (blocker.state === 'blocked') {
    return (
      <button type="button" onClick={() => blocker.proceed?.()}>
        Go
      </button>
    )
  }
  return <div>stay</div>
}

function TestRoutes({ shouldBlock = true }: { shouldBlock?: boolean }) {
  return (
    <Routes>
      <Route path="/a" element={<Guard shouldBlock={shouldBlock} />} />
      <Route path="/b" element={<div>arrived</div>} />
    </Routes>
  )
}

test('a blocker holds a navigation until it proceeds', async () => {
  const user = userEvent.setup()
  const { router } = renderWithDataRouter(<TestRoutes />, '/a')
  expect(screen.getByText('stay')).toBeInTheDocument()

  await act(async () => {
    await router.navigate('/b')
  })

  expect(screen.getByRole('button', { name: 'Go' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/a')

  await user.click(screen.getByRole('button', { name: 'Go' }))
  expect(screen.getByText('arrived')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/b')
})

test('navigates immediately when blocker is not active', async () => {
  const { router } = renderWithDataRouter(<TestRoutes shouldBlock={false} />, '/a')
  expect(screen.getByText('stay')).toBeInTheDocument()

  await act(async () => {
    await router.navigate('/b')
  })

  expect(screen.getByText('arrived')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/b')
})

test('a blocker holds backward navigation (initialIndex)', async () => {
  const user = userEvent.setup()
  const { router } = renderWithDataRouter(<TestRoutes />, ['/b', '/a'], 1)
  expect(screen.getByText('stay')).toBeInTheDocument()

  await act(async () => {
    await router.navigate(-1)
  })

  expect(screen.getByRole('button', { name: 'Go' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/a')

  await user.click(screen.getByRole('button', { name: 'Go' }))
  expect(screen.getByText('arrived')).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/b')
})
