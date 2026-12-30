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

test('the page of the open address loads with the app and shows with no placeholder first', async () => {
  vi.stubGlobal('location', { reload, pathname: '/p/s/triage' })
  const load = vi.fn(async () => () => <h1>Triage</h1>)
  const Page = lazyPage(load, '/p/:slug/triage')
  expect(load).toHaveBeenCalledTimes(1)
  await load.mock.results[0].value
  const waiting = vi.fn(() => null)
  const Waiting = waiting
  render(<Suspense fallback={<Waiting />}><Page /></Suspense>)
  expect(screen.getByRole('heading', { name: 'Triage' })).toBeInTheDocument() // in the first paint: React holds a page back 300 ms after a placeholder
  expect(waiting).not.toHaveBeenCalled()
  expect(load).toHaveBeenCalledTimes(1)
})

test('a page of another address waits until it is opened', async () => {
  vi.stubGlobal('location', { reload, pathname: '/p/s/triage' })
  const load = vi.fn(async () => () => <h1>Logs</h1>)
  const Page = lazyPage(load, '/p/:slug/logs')
  expect(load).not.toHaveBeenCalled()
  render(<Suspense><Page /></Suspense>)
  expect(await screen.findByRole('heading', { name: 'Logs' })).toBeInTheDocument()
})

test('a page still loading when it is shown is not asked for twice', async () => {
  vi.stubGlobal('location', { reload, pathname: '/' })
  let arrive: (page: ComponentType) => void = () => undefined
  const load = vi.fn(() => new Promise<ComponentType>((resolve) => (arrive = resolve)))
  const Page = lazyPage(load, '/')
  render(<Suspense fallback={<p>waiting</p>}><Page /></Suspense>)
  expect(screen.getByText('waiting')).toBeInTheDocument()
  arrive(() => <h1>Projects</h1>)
  expect(await screen.findByRole('heading', { name: 'Projects' })).toBeInTheDocument()
  expect(load).toHaveBeenCalledTimes(1)
})

test('a missing file of the open address reloads the app only once the page is shown', async () => {
  vi.stubGlobal('location', { reload, pathname: '/' })
  const Page = lazyPage(gone, '/')
  await new Promise((resolve) => setTimeout(resolve, 0))
  expect(reload).not.toHaveBeenCalled()
  render(<Suspense fallback={<p>waiting</p>}><Page slug="s" /></Suspense>)
  await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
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
