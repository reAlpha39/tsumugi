import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode, useState, type JSX } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../../services/api'
import { useTabData } from './useTabData'
import { findToast, mountToaster } from '../../test/toast'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})
beforeEach(() => vi.restoreAllMocks())

interface Harness {
  load: (slug: string) => Promise<string[]>
  call?: () => Promise<unknown>
  onChanged?: () => void
  then?: (result: unknown) => void
}

function Probe({ load, call, onChanged = () => {}, then }: Harness): JSX.Element {
  const [reloadKey, setReloadKey] = useState(0)
  const [item, setItem] = useState<string | null>('a')
  const t = useTabData<string[]>({ slug: 's', reloadKey, item, load, idsOf: (s) => s, onChanged })
  return (
    <div>
      <p data-testid="sources">{t.sources ? t.sources.join(',') : 'none'}</p>
      <p data-testid="busy">{String(t.busy)}</p>
      <p data-testid="rereading">{String(t.rereading)}</p>
      <p data-testid="arrived">{[...t.arrivedIds].join(',')}</p>
      <button onClick={() => setReloadKey((k) => k + 1)}>reload</button>
      <button onClick={() => setItem('b')}>move</button>
      <button onClick={() => void t.act('Written.', call ?? (() => Promise.resolve(1)), then)}>write</button>
    </div>
  )
}

const deferred = <T,>() => {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((r) => (resolve = r))
  return { promise, resolve }
}

test('a load slower than two reloads still lands', async () => {
  const [d1, d2, d3] = [deferred<string[]>(), deferred<string[]>(), deferred<string[]>()]
  const load = vi.fn().mockReturnValueOnce(d1.promise).mockReturnValueOnce(d2.promise).mockReturnValueOnce(d3.promise)
  render(<Probe load={load} />)
  await userEvent.click(screen.getByText('reload'))
  await userEvent.click(screen.getByText('reload'))
  await act(async () => d1.resolve(['one']))
  expect(screen.getByTestId('sources')).toHaveTextContent('one') // slower than two reloads, nothing newer yet
  await act(async () => d3.resolve(['three']))
  expect(screen.getByTestId('sources')).toHaveTextContent('three')
  await act(async () => d2.resolve(['two']))
  expect(screen.getByTestId('sources')).toHaveTextContent('three')
})

test('an older reply does not overwrite a newer one', async () => {
  const older = deferred<string[]>()
  const load = vi.fn().mockReturnValueOnce(older.promise).mockResolvedValueOnce(['new'])
  render(<Probe load={load} />)
  await userEvent.click(screen.getByText('reload'))
  await vi.waitFor(() => expect(screen.getByTestId('sources')).toHaveTextContent('new'))
  await act(async () => older.resolve(['stale']))
  expect(screen.getByTestId('sources')).toHaveTextContent('new')
})

test('a successful write holds busy until a load issued after it lands', async () => {
  const beforeWrite = deferred<string[]>()
  const afterWrite = deferred<string[]>()
  const onChanged = vi.fn()
  const load = vi.fn().mockResolvedValueOnce(['a']).mockReturnValueOnce(beforeWrite.promise).mockReturnValueOnce(afterWrite.promise).mockResolvedValue(['z'])
  render(<Probe load={load} onChanged={onChanged} />)
  await vi.waitFor(() => expect(screen.getByTestId('sources')).toHaveTextContent('a'))
  await userEvent.click(screen.getByText('reload')) // a load in flight before the write
  await userEvent.click(screen.getByText('write'))
  await vi.waitFor(() => expect(screen.getByTestId('rereading')).toHaveTextContent('true'))
  expect(onChanged).toHaveBeenCalled()
  await act(async () => beforeWrite.resolve(['early']))
  expect(screen.getByTestId('rereading')).toHaveTextContent('true') // issued before the write: does not end it
  await act(async () => afterWrite.resolve(['after']))
  expect(screen.getByTestId('rereading')).toHaveTextContent('false')
  expect(screen.getByTestId('busy')).toHaveTextContent('false')
})

test('a 409 shows the server detail and re-reads; a 404 re-reads and shows nothing', async () => {
  const load = vi.fn().mockResolvedValue(['a'])
  const call = vi.fn().mockRejectedValueOnce(new ApiError(409, { detail: 'Already settled' })).mockRejectedValueOnce(new ApiError(404, { detail: 'gone' }))
  render(<Probe load={load} call={call} />)
  await vi.waitFor(() => expect(load).toHaveBeenCalledTimes(1))
  await userEvent.click(screen.getByText('write'))
  expect(await findToast()).toHaveTextContent('Already settled')
  await vi.waitFor(() => expect(load).toHaveBeenCalledTimes(2))
  await userEvent.click(screen.getByText('write'))
  await vi.waitFor(() => expect(load).toHaveBeenCalledTimes(3))
  expect(screen.getAllByRole('alert')).toHaveLength(1) // the 404 adds no toast
})

test('a write error toast stays when item changes', async () => {
  const load = vi.fn().mockResolvedValue(['a'])
  const call = vi.fn().mockRejectedValue(new ApiError(500, { detail: 'Boom' }))
  render(<Probe load={load} call={call} />)
  await userEvent.click(screen.getByText('write'))
  expect(await findToast()).toHaveTextContent('Boom')
  await userEvent.click(screen.getByText('move'))
  expect(screen.getByText('Boom')).toBeInTheDocument()
})

test('ids new since the last load are marked arrived, then cleared after 1400 ms', async () => {
  const load = vi.fn().mockResolvedValueOnce(['a']).mockResolvedValue(['a', 'b'])
  render(<Probe load={load} />)
  await vi.waitFor(() => expect(screen.getByTestId('sources')).toHaveTextContent('a'))
  expect(screen.getByTestId('arrived')).toHaveTextContent('')
  vi.useFakeTimers({ shouldAdvanceTime: true })
  await act(async () => screen.getByText('reload').click())
  await vi.waitFor(() => expect(screen.getByTestId('arrived')).toHaveTextContent('b'))
  await act(async () => vi.advanceTimersByTime(1400))
  expect(screen.getByTestId('arrived')).toHaveTextContent('')
})

test('a write lands where it says when the item is unchanged', async () => {
  const then = vi.fn()
  render(<Probe load={vi.fn().mockResolvedValue(['a'])} then={then} />)
  await userEvent.click(screen.getByText('write'))
  expect(then).toHaveBeenCalledWith(1)
  expect(await findToast()).toHaveTextContent('Written.')
})

test('an item picked while a write runs wins: the write does not move the selection, and the tab still re-reads', async () => {
  const load = vi.fn().mockResolvedValue(['a'])
  const call = deferred<number>()
  const then = vi.fn()
  const onChanged = vi.fn()
  render(<Probe load={load} call={() => call.promise} then={then} onChanged={onChanged} />)
  await screen.findByText('a')
  await userEvent.click(screen.getByText('write'))
  await userEvent.click(screen.getByText('move'))
  const loads = load.mock.calls.length
  await act(async () => call.resolve(1))
  expect(then).not.toHaveBeenCalled()
  expect(onChanged).toHaveBeenCalledOnce()
  expect(load.mock.calls.length).toBeGreaterThan(loads)
})

test('a write that ends after its tab is gone does not say where to land, and the page still re-reads', async () => {
  const call = deferred<number>()
  const then = vi.fn()
  const onChanged = vi.fn()
  const { unmount } = render(<Probe load={vi.fn().mockResolvedValue(['a'])} call={() => call.promise} then={then} onChanged={onChanged} />)
  await userEvent.click(screen.getByText('write'))
  unmount()
  await act(async () => call.resolve(1))
  expect(onChanged).toHaveBeenCalledOnce()
  expect(then).not.toHaveBeenCalled()
})

test('a write lands where it says in StrictMode, which mounts every tab twice', async () => {
  const then = vi.fn()
  render(<StrictMode><Probe load={vi.fn().mockResolvedValue(['a'])} then={then} /></StrictMode>)
  await userEvent.click(screen.getByText('write'))
  expect(then).toHaveBeenCalledWith(1)
})

beforeEach(mountToaster)
