import { job } from '../test/factories'
import { getLines, openJobStream, request } from './api'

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

test('openJobStream closes once the job has finished', () => {
  const sources: FakeSource[] = []
  class FakeSource {
    url: string
    closed = false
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
  vi.stubGlobal('EventSource', FakeSource)
  const onJob = vi.fn()
  openJobStream('s', 9, 4, { onLog: () => {}, onJob })
  expect(sources[0].url).toBe('/api/projects/s/jobs/9/stream?after=4')
  sources[0].listeners.job({ data: JSON.stringify(job({ id: 9, status: 'running' })) })
  expect(sources[0].closed).toBe(false)
  sources[0].listeners.job({
    data: JSON.stringify(job({ id: 9, status: 'done', finished_at: '2026-10-22T00:00:05Z' })),
  })
  expect(onJob).toHaveBeenCalledTimes(2)
  expect(sources[0].closed).toBe(true)
})
