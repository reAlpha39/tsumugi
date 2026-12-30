import { render, screen } from '@testing-library/react'
import { Component, Suspense, type ComponentType, type ReactNode } from 'react'
import { lazyPage } from './lazyPage'

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError = () => ({ failed: true })
  render() {
    return this.state.failed ? <p>crashed</p> : this.props.children
  }
}

function show(load: () => Promise<ComponentType<{ slug: string }>>) {
  const Page = lazyPage(load)
  render(<Boundary><Suspense fallback={<p>waiting</p>}><Page slug="s" /></Suspense></Boundary>)
}

const gone = () => Promise.reject(new TypeError('Failed to fetch dynamically imported module'))
const reload = vi.fn()

beforeEach(() => {
  reload.mockReset()
  sessionStorage.clear()
  vi.stubGlobal('location', { reload })
})

test('loads the page when it is first shown and hands it its props', async () => {
  const load = vi.fn(async () => ({ slug }: { slug: string }) => <h1>Page of {slug}</h1>)
  const Page = lazyPage(load)
  expect(load).not.toHaveBeenCalled()
  render(<Suspense><Page slug="s" /></Suspense>)
  expect(await screen.findByRole('heading', { name: 'Page of s' })).toBeInTheDocument()
  expect(reload).not.toHaveBeenCalled()
})

test('a page whose file is gone after an update reloads the app, with no error in between', async () => {
  show(gone)
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
  expect(screen.getByText('waiting')).toBeInTheDocument()
})

test('a reload that did not bring the page back is not tried again at once', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined) // React logs the error the boundary caught
  show(gone)
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
  show(gone)
  expect(await screen.findByText('crashed')).toBeInTheDocument()
  expect(reload).toHaveBeenCalledTimes(1)
})
