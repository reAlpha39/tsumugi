import { bootstrapSession } from './session'

test('exchanges token from URL and strips it', async () => {
  history.replaceState(null, '', '/?token=abc')
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ is_host: true }))
  vi.stubGlobal('fetch', fetchMock)
  expect(await bootstrapSession()).toEqual({ ok: true, isHost: true })
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ token: 'abc' })
  expect(location.search).toBe('')
})

test('401 means not authenticated', async () => {
  history.replaceState(null, '', '/')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 401 })))
  expect(await bootstrapSession()).toEqual({ ok: false })
})

test("keeps the history entry's state when it strips the token", async () => {
  history.replaceState({ idx: 3 }, '', '/?token=abc')
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ is_host: true }))
  vi.stubGlobal('fetch', fetchMock)
  expect(await bootstrapSession()).toEqual({ ok: true, isHost: true })
  expect(history.state).toEqual({ idx: 3 })
  expect(location.search).toBe('')
})

