import { afterEach, expect, test, vi } from 'vitest'
import * as api from './api'
import { primeProjectFromUrl, takePrimedProject } from './projectPrefetch'
import { project } from '../test/factories'

afterEach(() => {
  takePrimedProject('s') // never leak a primed read into the next test
  vi.restoreAllMocks()
})

test('a project page starts reading its project at once, and hands that read over once', async () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  primeProjectFromUrl('/p/s/triage', '')
  expect(get).toHaveBeenCalledWith('s')
  const primed = takePrimedProject('s')
  expect(primed).toBeDefined()
  await expect(primed).resolves.toEqual(project())
  expect(takePrimedProject('s')).toBeUndefined()
})

test('a link carrying the access token reads nothing until the session cookie exists', () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  primeProjectFromUrl('/p/s/triage', '?token=abc')
  expect(get).not.toHaveBeenCalled()
  expect(takePrimedProject('s')).toBeUndefined()
})

test('a page outside a project reads nothing', () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  primeProjectFromUrl('/new', '')
  primeProjectFromUrl('/', '')
  expect(get).not.toHaveBeenCalled()
})

test('a primed read is handed over only for its own project', () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  primeProjectFromUrl('/p/s/triage', '')
  expect(takePrimedProject('other')).toBeUndefined()
  expect(takePrimedProject('s')).toBeDefined()
})

test('a primed read that fails and is never taken raises no unhandled rejection', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(401, null))
  primeProjectFromUrl('/p/s/triage', '')
  await new Promise((resolve) => setTimeout(resolve, 0))
})

test('a malformed address reads nothing and does not throw', () => {
  const get = vi.spyOn(api, 'getProject').mockResolvedValue(project())
  expect(() => primeProjectFromUrl('/p/%E0%A4%A/triage', '')).not.toThrow()
  expect(get).not.toHaveBeenCalled()
})
