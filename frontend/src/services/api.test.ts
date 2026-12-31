import { characterProposal, job, proposal, proposalsOut, spotCheck, spotItem, styleGuideProposal } from '../test/factories'
import {
  answerQuota,
  acceptAllProposals,
  acceptProposal,
  answerCard,
  clearChat,
  getChat,
  applyQcRecheck,
  dismissQcIssue,
  fixPunctuation,
  getLines,
  getRunRoutes,
  getStyleGuideHistory,
  restoreStyleGuideVersion,
  getOverview,
  getPrompts, savePrompt, renderPrompt, randomLines, startTry, getTry, stopTry,
  getProposals,
  addGlossaryForm,
  keepGlossaryForm,
  updateGlossaryForm,
  removeGlossaryForm,
  getPendingForms,
  getTermNotes,
  getSpotCheck,
  judgeLine,
  listJobs,
  openJobStream,
  previewQcRecheck,
  rejectProposal,
  rejectRemaining,
  request,
  restoreProposal,
  runPipeline,
  startPrepare,
  startSpotSample,
  suggestRoutes,
} from './api'

test('answerQuota posts the selected choice to the job quota route', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 12 }))
  vi.stubGlobal('fetch', fetchMock)
  await answerQuota('s', 12, 'fallback')
  expect(fetchMock).toHaveBeenCalledWith('/api/projects/s/jobs/12/quota', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ choice: 'fallback' }),
  }))
})

test('glossary form functions use the glossary routes and methods', async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({})))
  vi.stubGlobal('fetch', fetchMock)
  await addGlossaryForm('s', 2, { text: 'the great me', when_note: 'boasting' })
  await keepGlossaryForm('s', 4, { when_note: 'grand context' })
  await updateGlossaryForm('s', 4, { when_note: 'updated' })
  await removeGlossaryForm('s', 4)
  await getPendingForms('s')
  await getTermNotes('s', 2)
  expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method, init.body])).toEqual([
    ['/api/projects/s/glossary/2/forms', 'POST', JSON.stringify({ text: 'the great me', when_note: 'boasting' })],
    ['/api/projects/s/glossary/forms/4/keep', 'POST', JSON.stringify({ when_note: 'grand context' })],
    ['/api/projects/s/glossary/forms/4', 'PATCH', JSON.stringify({ when_note: 'updated' })],
    ['/api/projects/s/glossary/forms/4', 'DELETE', undefined],
    ['/api/projects/s/glossary/pending-forms', 'GET', undefined],
    ['/api/projects/s/glossary/2/notes', 'GET', undefined],
  ])
})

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

test('getOverview reads the overview route', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({}))
  vi.stubGlobal('fetch', fetchMock)
  await getOverview('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/overview')
  expect(fetchMock.mock.calls[0][1].method).toBe('GET')
})

test('suggestRoutes only reads the suggestion', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ routes: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await expect(suggestRoutes('s', false)).resolves.toEqual({ routes: [] })
  expect(fetchMock).toHaveBeenCalledExactlyOnceWith('/api/projects/s/routes/suggest?h_scenes=false', expect.objectContaining({ method: 'GET' }))
})

test('getRunRoutes reads the routes and counts of the run popup', async () => {
  const answer = { routes: [], route_review: true, scripts: [] }
  const fetchMock = vi.fn().mockResolvedValue(Response.json(answer))
  vi.stubGlobal('fetch', fetchMock)
  await expect(getRunRoutes('s')).resolves.toEqual(answer)
  expect(fetchMock).toHaveBeenCalledExactlyOnceWith('/api/projects/s/pipeline/routes', expect.objectContaining({ method: 'GET' }))
})

test('getLines leaves out empty and undefined params', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await getLines('s', { offset: 0, status: 'approved', speaker: '', qc: undefined, q: '' })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines?offset=0&status=approved')
})

test('getLines encodes a # in q, so a line id search is not cut off as a URL fragment', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await getLines('s', { offset: 0, q: '#3366', status: 'approved' })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines?offset=0&q=%233366&status=approved')
})

test('getLines sends comma-joined ids encoded', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ total: 0, items: [] }))
  vi.stubGlobal('fetch', fetchMock)
  await getLines('s', { ids: '3,5' })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines?ids=3%2C5')
})

test('style guide history is read and a version restored by POST', async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({ style_guide: '', cut: 10500, items: [] })))
  vi.stubGlobal('fetch', fetchMock)
  await getStyleGuideHistory('s')
  await restoreStyleGuideVersion('s', 7)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/style-guide/history')
  expect(fetchMock.mock.calls[0][1].method).toBe('GET')
  expect(fetchMock.mock.calls[1][0]).toBe('/api/projects/s/style-guide/versions/7/restore')
  expect(fetchMock.mock.calls[1][1].method).toBe('POST')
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

test('getSpotCheck fetches /api/projects/:slug/spot-check', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ pool: 0, sample: null }))
  vi.stubGlobal('fetch', fetchMock)
  await getSpotCheck('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/spot-check')
  expect(fetchMock.mock.calls[0][1]?.method ?? 'GET').toBe('GET')
})

test('startSpotSample posts to /api/projects/:slug/spot-check/sample', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ pool: 0, sample: null }))
  vi.stubGlobal('fetch', fetchMock)
  await startSpotSample('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/spot-check/sample')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
})

test('judgeLine posts verdict and reason to /api/projects/:slug/spot-check/lines/:id/verdict', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ verdict: 'back', reason: 'wrong name', line: {} }))
  vi.stubGlobal('fetch', fetchMock)
  await judgeLine('s', 4, 'back', 'wrong name')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/spot-check/lines/4/verdict')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({ verdict: 'back', reason: 'wrong name' })
})

test('spotItem and spotCheck factories build items and compute counts', () => {
  const item1 = spotItem(1)
  expect(item1.verdict).toBeNull()
  expect(item1.reason).toBeNull()
  expect(item1.line.id).toBe(1)
  expect(item1.line.status).toBe('accepted')
  expect(item1.line.translation).toBe('Hi')

  const item2 = spotItem(2, 'good')
  expect(item2.verdict).toBe('good')

  const item3 = spotItem(3, 'back', { reason: 'bad translation' })
  expect(item3.verdict).toBe('back')
  expect(item3.reason).toBe('bad translation')

  const check = spotCheck([item1, item2, item3])
  expect(check.pool).toBe(3)
  expect(check.sample).not.toBeNull()
  expect(check.sample?.counts).toEqual({ to_check: 1, good: 1, back: 1 })
  expect(check.sample?.items).toHaveLength(3)

  const emptyCheck = spotCheck([], 10)
  expect(emptyCheck.pool).toBe(10)
  expect(emptyCheck.sample?.counts).toEqual({ to_check: 0, good: 0, back: 0 })
})

test('startPrepare posts to /prepare without asking declined terms again by default', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 1 }, { status: 201 }))
  vi.stubGlobal('fetch', fetchMock)
  const res = await startPrepare('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/prepare')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string)).toEqual({ include_declined: false })
  expect(res).toEqual({ id: 1 })
})

test('startPrepare sends include_declined true to ask declined terms again', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 2 }, { status: 201 }))
  vi.stubGlobal('fetch', fetchMock)
  const res = await startPrepare('s', true)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/prepare')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string)).toEqual({ include_declined: true })
  expect(res).toEqual({ id: 2 })
})

test('getProposals asks for the kind it is given and defaults to glossary', async () => {
  const fetchMock = vi.fn().mockImplementation(() =>
    Promise.resolve(
      Response.json({
        job: null,
        counts: { pending: 0, accepted: 0, rejected: 0 },
        pending_by_kind: { glossary: 0, character: 0, style_guide: 0 },
        flagged_by_kind: { glossary: 0, character: 0, style_guide: 0 },
        total: 0,
        items: [],
      }),
    ),
  )
  vi.stubGlobal('fetch', fetchMock)
  await getProposals('s', 'character')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/proposals?kind=character')
  expect(fetchMock.mock.calls[0][1]?.method ?? 'GET').toBe('GET')

  await getProposals('s')
  expect(fetchMock.mock.calls[1][0]).toBe('/api/projects/s/proposals?kind=glossary')
})

test('acceptProposal sends a character edit and a style guide edit as the body', async () => {
  const fetchMock = vi
    .fn()
    .mockImplementation(() =>
      Promise.resolve(Response.json({ id: 1, key: 'k', status: 'accepted' })),
    )
  vi.stubGlobal('fetch', fetchMock)

  await acceptProposal('s', 1, { style: 'Calm.' })
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({ style: 'Calm.' })

  await acceptProposal('s', 2, { name: 'Girl', style: 'Shy.' })
  expect(JSON.parse(fetchMock.mock.calls[1][1]?.body)).toEqual({ name: 'Girl', style: 'Shy.' })

  await acceptProposal('s', 3, { text: 'Guide' })
  expect(JSON.parse(fetchMock.mock.calls[2][1]?.body)).toEqual({ text: 'Guide' })
})

test('proposalsOut derives pending_by_kind and total from the items', () => {
  const items = [
    proposal(1, { status: 'pending' }),
    characterProposal(2, { status: 'accepted' }),
    styleGuideProposal(3, { status: 'pending' }),
  ]
  const out = proposalsOut(items)
  expect(out.counts).toEqual({ pending: 2, flagged: 0, accepted: 1, rejected: 0 })
  expect(out.pending_by_kind).toEqual({ glossary: 1, character: 0, style_guide: 1 })
  expect(out.total).toBe(3)
})

test('acceptProposal sends the edit as the body and throws ApiError with the 409 detail', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ id: 1, key: '秤事', status: 'accepted' }))
    .mockResolvedValueOnce(
      Response.json({ detail: '"秤事" is already in the glossary' }, { status: 409 }),
    )
  vi.stubGlobal('fetch', fetchMock)

  const res = await acceptProposal('s', 1, { english: 'Hakarigoto' })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/proposals/1/accept')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({ english: 'Hakarigoto' })
  expect(res.status).toBe('accepted')

  await expect(acceptProposal('s', 1)).rejects.toMatchObject({
    status: 409,
    detail: '"秤事" is already in the glossary',
  })
})

test('reject, restore, accept-all and reject-remaining use their routes', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ id: 1, status: 'rejected' }))
    .mockResolvedValueOnce(Response.json({ id: 1, status: 'pending' }))
    .mockResolvedValueOnce(Response.json({ accepted: 3, skipped: 1 }))
    .mockResolvedValueOnce(Response.json({ rejected: 2 }))
  vi.stubGlobal('fetch', fetchMock)

  await rejectProposal('s', 1)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/proposals/1/reject')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')

  await restoreProposal('s', 1)
  expect(fetchMock.mock.calls[1][0]).toBe('/api/projects/s/proposals/1/restore')
  expect(fetchMock.mock.calls[1][1]?.method).toBe('POST')

  const acceptRes = await acceptAllProposals('s')
  expect(fetchMock.mock.calls[2][0]).toBe('/api/projects/s/proposals/accept-all')
  expect(fetchMock.mock.calls[2][1]?.method).toBe('POST')
  expect(acceptRes).toEqual({ accepted: 3, skipped: 1 })

  const rejectRes = await rejectRemaining('s')
  expect(fetchMock.mock.calls[3][0]).toBe('/api/projects/s/proposals/reject-remaining')
  expect(fetchMock.mock.calls[3][1]?.method).toBe('POST')
  expect(rejectRes).toEqual({ rejected: 2 })
})

test('fixPunctuation posts to /lines/:id/qc/fix-punctuation', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 42, translation: 'Fixed.' }))
  vi.stubGlobal('fetch', fetchMock)

  const res = await fixPunctuation('s', 42)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines/42/qc/fix-punctuation')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(res.id).toBe(42)
})

test('dismissQcIssue posts rule and key to /lines/:id/qc/dismiss', async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({ id: 42, qc_status: 'clean' })))
  vi.stubGlobal('fetch', fetchMock)

  await dismissQcIssue('s', 42, 'BOX_OVERFLOW')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/lines/42/qc/dismiss')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({ rule: 'BOX_OVERFLOW', key: '' })

  await dismissQcIssue('s', 42, 'GLOSSARY_CONSISTENCY', 'term')
  expect(fetchMock.mock.calls[1][0]).toBe('/api/projects/s/lines/42/qc/dismiss')
  expect(fetchMock.mock.calls[1][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[1][1]?.body)).toEqual({ rule: 'GLOSSARY_CONSISTENCY', key: 'term' })
})

test('previewQcRecheck posts to /qc/recheck/preview', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ checked: 10, would_send_back: 0, by_reason: {}, samples: [] }))
  vi.stubGlobal('fetch', fetchMock)

  const res = await previewQcRecheck('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/qc/recheck/preview')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(res.checked).toBe(10)
})

test('applyQcRecheck posts to /qc/recheck', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ checked: 10, sent_back: 1, by_reason: { Glossary: 1 } }))
  vi.stubGlobal('fetch', fetchMock)

  const res = await applyQcRecheck('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/qc/recheck')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(res.sent_back).toBe(1)
})

test('runPipeline posts scope and options', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 12 }))
  vi.stubGlobal('fetch', fetchMock)

  await runPipeline('s', { file_ids: [1, 2] }, { review_accepted: true, fluency_accepted: true })
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/pipeline')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({
    scope: { file_ids: [1, 2] },
    options: { review_accepted: true, fluency_accepted: true },
  })
})

test('runPipeline defaults scope and options to empty objects', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 12 }))
  vi.stubGlobal('fetch', fetchMock)

  await runPipeline('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/pipeline')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({
    scope: {},
    options: {},
  })
})


test('prompt client uses the stage routes and bodies', async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({})))
  vi.stubGlobal('fetch', fetchMock)
  const template = { system: 's', user: 'u' }
  await getPrompts('s')
  await savePrompt('s', 'review', template)
  await renderPrompt('s', 'review', { ...template, line_id: 3, runner: null })
  await randomLines('s', 'review')
  await startTry('s', 'review', { line_ids: [3], runner: 'r', templates: [template] })
  await getTry('s', 'review', 'abc')
  await stopTry('s', 'review', 'abc')
  expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method, init.body && JSON.parse(init.body)])).toEqual([
    ['/api/projects/s/prompts', 'GET', undefined],
    ['/api/projects/s/prompts/review', 'PUT', template],
    ['/api/projects/s/prompts/review/render', 'POST', { ...template, line_id: 3, runner: null }],
    ['/api/projects/s/prompts/review/random-lines', 'GET', undefined],
    ['/api/projects/s/prompts/review/try', 'POST', { line_ids: [3], runner: 'r', templates: [template] }],
    ['/api/projects/s/prompts/review/try/abc', 'GET', undefined],
    ['/api/projects/s/prompts/review/try/abc/stop', 'POST', undefined],
  ])
})

test('getChat sends after', async () => {
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json({})))
  vi.stubGlobal('fetch', fetchMock)
  await getChat('s')
  await getChat('s', 7)
  expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(['/api/projects/s/assistant?after=0', '/api/projects/s/assistant?after=7'])
})

test('answerCard posts the answer with after', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({}))
  vi.stubGlobal('fetch', fetchMock)
  await answerCard('s', 5, 'run', 9)
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/assistant/cards/5?after=9')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('POST')
  expect(JSON.parse(fetchMock.mock.calls[0][1]?.body)).toEqual({ answer: 'run' })
})

test('clearChat sends DELETE', async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', fetchMock)
  await clearChat('s')
  expect(fetchMock.mock.calls[0][0]).toBe('/api/projects/s/assistant')
  expect(fetchMock.mock.calls[0][1]?.method).toBe('DELETE')
})
