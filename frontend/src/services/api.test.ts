import { job } from '../test/factories'
import { getLines, listJobs, openJobStream, request } from './api'

test('listJobs fetches /api/projects/:slug/jobs with query params, keeping zero', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await listJobs('s', { limit: 500, offset: 0 })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/jobs?limit=500&offset=0')
})

test('listJobs fetches without query string when params are omitted', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await listJobs('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/jobs')
})

test('getLines leaves out empty and undefined params', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await getLines('s', { offset: 0, status: 'approved', speaker: '', qc: undefined, q: '' })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines?offset=0&status=approved')
})

test('request throws ApiError with status and body', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ detail: 'host only' }, { status: 403 })))
  await expect(request('POST', '/api/x')).rejects.toMatchObject({
    status: 403,
    body: { detail: 'host only' },
    detail: 'host only',
  })
})

const sources: FakeSource[] = []
class FakeSource {
  static CLOSED = 2
  url: string
  closed = false
  readyState = 0 // CONNECTING
  listeners: Record<string, (e: { data: string }) => void> = {}
  constructor(url: string) {
    this.url = url
    sources.push(this)
  }
  addEventListener(kind: string, fn: (e: { data: string }) => void) {
    this.listeners[kind] = fn
  }
  close() {
    this.closed = true
  }
}

beforeEach(() => {
  sources.length = 0
})

test('openJobStream closes once the job has finished', () => {
  vi.stubGlobal('EventSource', FakeSource)
  const onJob = vi.fn()
  openJobStream('s', 9, 4, { onLog: () => {}, onJob, onError: () => {} })
  expect(sources[0].url).toBe('/api/projects/s/jobs/9/stream?after=4')
  sources[0].listeners.job({ data: JSON.stringify(job({ id: 9, status: 'running' })) })
  expect(sources[0].closed).toBe(false)
  sources[0].listeners.job({
    data: JSON.stringify(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:00:05Z' })),
  })
  expect(onJob).toHaveBeenCalledTimes(2)
  expect(sources[0].closed).toBe(true)
})

test('a stream the browser gave up on reads the job once more', async () => {
  vi.stubGlobal('EventSource', FakeSource)
  const fetchMock = vi.fn().mockResolvedValue(Response.json(job({ id: 9, status: 'failed' })))
  vi.stubGlobal('fetch', fetchMock)
  const onJob = vi.fn()
  openJobStream('s', 9, 4, { onLog: () => {}, onJob, onError: () => {} })
  sources[0].listeners.error({ data: '' }) // a dropped connection the browser retries
  expect(fetchMock).not.toHaveBeenCalled()
  sources[0].readyState = FakeSource.CLOSED // the server refused the reconnect
  sources[0].listeners.error({ data: '' })
  await vi.waitFor(() => expect(onJob).toHaveBeenCalledWith(expect.objectContaining({ status: 'failed' })))
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/jobs/9')
})

test('a refused stream whose job cannot be read reports why', async () => {
  vi.stubGlobal('EventSource', FakeSource)
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ detail: 'login required' }, { status: 401 })))
  const onError = vi.fn()
  openJobStream('s', 9, 4, { onLog: () => {}, onJob: () => {}, onError })
  sources[0].readyState = FakeSource.CLOSED
  sources[0].listeners.error({ data: '' })
  await vi.waitFor(() => expect(onError).toHaveBeenCalledWith(expect.objectContaining({ status: 401 })))
})
