import { expect, test } from 'vitest'
import type { RunnerView } from '../../../types'
import {
  draftOf, hostOf, isOpenRouter, newDraft, runnerNaturalDir, RUNNER_SORTS, sameDraft, sortRunners, STAGE_LABELS, toUpdate, usedBy, validateDraft, viewToUpdate, withKind,
} from './runnerForm'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: true }
const agy: RunnerView = { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, structured_output: false, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false, has_key: false }

test('a new draft is an API runner with the stock defaults', () => {
  expect(newDraft()).toEqual({
    name: '', type: 'api', base_url: '', model: '', json_mode: true, structured_output: false,
    max_concurrency: '2', chunk_size: '30', timeout_s: '120', reasoning: 'default', batch: false,
    key: '', replacing: false, keyError: null,
  })
})

test('draftOf turns a view into text fields with no key typed', () => {
  expect(draftOf(local)).toMatchObject({ name: 'local', base_url: 'http://x/v1', max_concurrency: '2', chunk_size: '30', timeout_s: '120', key: '', replacing: false, keyError: null })
  expect(draftOf(agy).base_url).toBe('')
})

test('withKind to agy moves a default API timeout to 600 and parallel to 2', () => {
  const next = withKind({ ...draftOf(local), max_concurrency: '4' }, 'agy')
  expect(next).toMatchObject({ type: 'agy', timeout_s: '600', max_concurrency: '2', reasoning: 'default', batch: false })
})

test('withKind to agy keeps a timeout and parallel the person changed', () => {
  const next = withKind({ ...draftOf(local), timeout_s: '90', max_concurrency: '3' }, 'agy')
  expect(next).toMatchObject({ timeout_s: '90', max_concurrency: '3' })
})

test('withKind back to API returns the agy timeout to 120 and keeps a typed one', () => {
  expect(withKind(draftOf(agy), 'api').timeout_s).toBe('120')
  expect(withKind({ ...draftOf(agy), timeout_s: '300' }, 'api').timeout_s).toBe('300')
})

test('withKind resets reasoning and batch for agy and drops a typed key, opening the key field', () => {
  const next = withKind({ ...draftOf(local), reasoning: 'high', batch: true, key: 'k', keyError: 'bad' }, 'agy')
  expect(next).toMatchObject({ reasoning: 'default', batch: false, key: '', keyError: null, replacing: true })
})

test('withKind keeps lines per call', () => {
  expect(withKind({ ...draftOf(local), chunk_size: '8' }, 'agy').chunk_size).toBe('8')
})

test('validateDraft gives a valid draft no errors', () => {
  expect(validateDraft(draftOf(local), [])).toEqual({})
})

test('validateDraft refuses an empty or spaces-only name', () => {
  expect(validateDraft({ ...draftOf(local), name: '' }, [])).toEqual({ name: 'Give the runner a name.' })
  expect(validateDraft({ ...draftOf(local), name: '   ' }, [])).toEqual({ name: 'Give the runner a name.' })
})

test('validateDraft refuses a name another runner has, ignoring case', () => {
  expect(validateDraft({ ...draftOf(local), name: 'Fake' }, ['fake'])).toEqual({ name: 'Another runner has this name.' })
  expect(validateDraft({ ...draftOf(local), name: ' fake ' }, [' Fake'])).toEqual({ name: 'Another runner has this name.' })
  expect(validateDraft({ ...draftOf(local), name: 'other' }, ['fake'])).toEqual({})
})

test('validateDraft wants an endpoint on an API runner, as http or https with a host', () => {
  const api = draftOf(local)
  expect(validateDraft({ ...api, base_url: '' }, [])).toEqual({ base_url: 'Give the endpoint, for example https://openrouter.ai/api/v1.' })
  expect(validateDraft({ ...api, base_url: '  ' }, [])).toEqual({ base_url: 'Give the endpoint, for example https://openrouter.ai/api/v1.' })
  for (const bad of ['localhost:1234/v1', 'ftp://x/v1', 'http://', 'not a url']) {
    expect(validateDraft({ ...api, base_url: bad }, [])).toEqual({ base_url: 'The endpoint must start with http:// or https://.' })
  }
  for (const good of ['http://localhost:1234/v1', 'https://openrouter.ai/api/v1']) expect(validateDraft({ ...api, base_url: good }, [])).toEqual({})
})

test('validateDraft leaves the endpoint of an agy runner alone', () => {
  expect(validateDraft({ ...draftOf(agy), base_url: '' }, [])).toEqual({})
})

test('validateDraft keeps the name to the server pattern', () => {
  const message = 'Use letters, digits, spaces, dots, dashes or underscores, up to 64 characters.'
  for (const bad of ['a/b', 'café', 'a'.repeat(65), 'x:y']) expect(validateDraft({ ...draftOf(local), name: bad }, [])).toEqual({ name: message })
  expect(validateDraft({ ...draftOf(local), name: 'My runner_2.x-1' }, [])).toEqual({})
  expect(validateDraft({ ...draftOf(local), name: 'a'.repeat(64) }, [])).toEqual({})
})

test('validateDraft wants parallel as a whole number from 1 to 8', () => {
  const message = 'Parallel must be a whole number from 1 to 8.'
  for (const bad of ['9', '1.5', '0', '']) expect(validateDraft({ ...draftOf(local), max_concurrency: bad }, [])).toEqual({ max_concurrency: message })
  expect(validateDraft({ ...draftOf(local), max_concurrency: '8' }, [])).toEqual({})
})

test('validateDraft wants a timeout over 0', () => {
  const message = 'Timeout must be more than 0 seconds.'
  for (const bad of ['', '0', ' ', '-5']) expect(validateDraft({ ...draftOf(local), timeout_s: bad }, [])).toEqual({ timeout_s: message })
})

test('validateDraft wants lines per call from 1 to 100', () => {
  const message = 'Lines per call must be 1 to 100.'
  for (const bad of ['101', '0', '', '2.5']) expect(validateDraft({ ...draftOf(local), chunk_size: bad }, [])).toEqual({ chunk_size: message })
  expect(validateDraft({ ...draftOf(local), chunk_size: '100' }, [])).toEqual({})
})

test('validateDraft reports every bad field at once', () => {
  expect(Object.keys(validateDraft({ ...draftOf(local), name: '', max_concurrency: '9', timeout_s: '0', chunk_size: '0' }, []))).toEqual(['name', 'max_concurrency', 'timeout_s', 'chunk_size'])
})

test('toUpdate sends an agy draft with no endpoint and the placeholders', () => {
  const draft = { ...draftOf(agy), json_mode: false, structured_output: true, reasoning: 'high' as const, batch: true }
  expect(toUpdate(draft, agy)).toEqual({
    name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, structured_output: false,
    max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false,
  })
})

test('toUpdate sends an API draft as typed with numbers parsed', () => {
  const draft = { ...draftOf(local), reasoning: 'low' as const, batch: true, max_concurrency: '4', chunk_size: '8', timeout_s: '90' }
  expect(toUpdate(draft, local)).toEqual({
    name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, structured_output: false,
    max_concurrency: 4, chunk_size: 8, timeout_s: 90, reasoning: 'low', batch: true,
  })
})

test('toUpdate sends structured output only with JSON mode on', () => {
  expect(toUpdate({ ...draftOf(local), structured_output: true }, local).structured_output).toBe(true)
  expect(toUpdate({ ...draftOf(local), json_mode: false, structured_output: true }, local).structured_output).toBe(false)
})

test('toUpdate carries previous_name on a renamed saved runner only', () => {
  expect(toUpdate({ ...draftOf(local), name: 'renamed' }, local).previous_name).toBe('local')
  expect(toUpdate(draftOf(local), local)).not.toHaveProperty('previous_name')
  expect(toUpdate({ ...newDraft(), name: 'fresh' }, null)).not.toHaveProperty('previous_name')
})

test('toUpdate sends a stored runner unchanged', () => {
  const { has_key: _key, ...config } = local
  expect(toUpdate(draftOf(local), local)).toEqual(config)
})

test('viewToUpdate drops has_key and has no previous_name', () => {
  const update = viewToUpdate(local)
  expect(update).not.toHaveProperty('has_key')
  expect(update).not.toHaveProperty('previous_name')
  expect(update).toMatchObject({ name: 'local', type: 'api', max_concurrency: 2 })
})

test('sameDraft is true for a draft and its copy', () => {
  expect(sameDraft(draftOf(local), draftOf(local))).toBe(true)
})

test('sameDraft ignores keyError and replacing but not a typed key', () => {
  expect(sameDraft(draftOf(local), { ...draftOf(local), keyError: 'x', replacing: true })).toBe(true)
  expect(sameDraft(draftOf(local), { ...draftOf(local), key: 'k' })).toBe(false)
})

test('sameDraft sees a changed field', () => {
  expect(sameDraft(draftOf(local), { ...draftOf(local), timeout_s: '121' })).toBe(false)
  expect(sameDraft(draftOf(local), { ...draftOf(local), batch: true })).toBe(false)
})

test('isOpenRouter takes openrouter.ai and its subdomains, not look-alikes or junk', () => {
  expect(isOpenRouter('https://openrouter.ai/api/v1')).toBe(true)
  expect(isOpenRouter('https://eu.openrouter.ai/api/v1')).toBe(true)
  expect(isOpenRouter('https://openrouter.ai.evil.com/v1')).toBe(false)
  expect(isOpenRouter('https://notopenrouter.ai/v1')).toBe(false)
  expect(isOpenRouter('not a url')).toBe(false)
})

test('STAGE_LABELS lists the slots in order', () => {
  expect(STAGE_LABELS.map(([key]) => key)).toEqual(['draft', 'autofix', 'review', 'fluency', 'escalate', 'judge', 'fallback', 'prepare', 'context', 'reading_order', 'extract'])
  expect(STAGE_LABELS.map(([, label]) => label)).toEqual(['Draft', 'Auto-fix', 'Review', 'Fluency', 'Escalate', 'Judge', 'Fallback', 'Reference', 'Context', 'Reading order', 'Extract'])
})

test('usedBy lists the labels of the slots naming the runner, in label order', () => {
  expect(usedBy('x', { draft: 'x', prepare: 'x', review: 'y', autofix: '' })).toEqual(['Draft', 'Reference'])
  expect(usedBy('x', {})).toEqual([])
  expect(usedBy('', { draft: '' })).toEqual([])
})

test('hostOf gives the host, or the raw text when the URL does not parse', () => {
  expect(hostOf('https://openrouter.ai/api/v1')).toBe('openrouter.ai')
  expect(hostOf('http://127.0.0.1:1234/v1')).toBe('127.0.0.1:1234')
  expect(hostOf('not a url')).toBe('not a url')
  expect(hostOf('localhost:1234/v1')).toBe('localhost:1234/v1')
  expect(hostOf('')).toBe('')
})

const r = (name: string, over: Partial<RunnerView> = {}): RunnerView => ({ ...local, name, model: `m-${name}`, ...over })
const names = (list: RunnerView[]) => list.map((x) => x.name)

test('RUNNER_SORTS lists the keys in select order, and numbers and Used by start largest first', () => {
  expect(RUNNER_SORTS.map(([, label]) => label)).toEqual(['Saved order', 'Name', 'Model', 'Parallel', 'Lines', 'Timeout', 'Used by'])
  expect(RUNNER_SORTS.map(([key]) => runnerNaturalDir(key))).toEqual(['asc', 'asc', 'asc', 'desc', 'desc', 'desc', 'desc'])
})

test('sortRunners keeps the saved order whatever the direction, and returns a copy', () => {
  const list = [r('b'), r('a'), r('c')]
  expect(names(sortRunners(list, 'saved', 'desc', {}))).toEqual(['b', 'a', 'c'])
  expect(sortRunners(list, 'saved', 'asc', {})).not.toBe(list)
})

test('sortRunners orders names and models naturally, ignoring case, both ways', () => {
  const list = [r('r10', { model: 'M10' }), r('R2', { model: 'm2' }), r('r1', { model: 'm1' })]
  expect(names(sortRunners(list, 'name', 'asc', {}))).toEqual(['r1', 'R2', 'r10'])
  expect(names(sortRunners(list, 'name', 'desc', {}))).toEqual(['r10', 'R2', 'r1'])
  expect(names(sortRunners(list, 'model', 'asc', {}))).toEqual(['r1', 'R2', 'r10'])
  expect(names(sortRunners(list, 'model', 'desc', {}))).toEqual(['r10', 'R2', 'r1'])
})

test('sortRunners orders parallel, lines and timeout by value', () => {
  const list = [
    r('a', { max_concurrency: 2, chunk_size: 30, timeout_s: 600 }),
    r('b', { max_concurrency: 8, chunk_size: 5, timeout_s: 120 }),
    r('c', { max_concurrency: 1, chunk_size: 10, timeout_s: 240 }),
  ]
  expect(names(sortRunners(list, 'parallel', 'desc', {}))).toEqual(['b', 'a', 'c'])
  expect(names(sortRunners(list, 'parallel', 'asc', {}))).toEqual(['c', 'a', 'b'])
  expect(names(sortRunners(list, 'lines', 'desc', {}))).toEqual(['a', 'c', 'b'])
  expect(names(sortRunners(list, 'timeout', 'asc', {}))).toEqual(['b', 'c', 'a'])
})

test('sortRunners orders by how many slots use the runner', () => {
  const list = [r('a'), r('b'), r('c')]
  const slots = { draft: 'b', review: 'b', fluency: 'c' }
  expect(names(sortRunners(list, 'used', 'desc', slots))).toEqual(['b', 'c', 'a'])
  expect(names(sortRunners(list, 'used', 'asc', slots))).toEqual(['a', 'c', 'b'])
})

test('sortRunners keeps list order among ties in both directions', () => {
  const list = [r('z'), r('y'), r('x')]
  expect(names(sortRunners(list, 'parallel', 'asc', {}))).toEqual(['z', 'y', 'x'])
  expect(names(sortRunners(list, 'parallel', 'desc', {}))).toEqual(['z', 'y', 'x'])
})

const codexDraft = { ...draftOf(local), type: 'codex' as const, base_url: '', timeout_s: '600' }

test('switching to codex keeps reasoning and drops endpoint, key and batch', () => {
  const d = withKind({ ...draftOf(local), reasoning: 'high', batch: true, key: 'k' }, 'codex')
  expect(d).toMatchObject({ type: 'codex', reasoning: 'high', batch: false, key: '', timeout_s: '600' })
})

test('codex toUpdate sends no endpoint and keeps reasoning', () => {
  expect(toUpdate({ ...codexDraft, reasoning: 'low' }, null)).toMatchObject({ type: 'codex', base_url: null, reasoning: 'low', batch: false, structured_output: false })
})

test('codex draft needs no endpoint', () => {
  expect(validateDraft({ ...codexDraft, name: 'c' }, []).base_url).toBeUndefined()
})

test('Extra high and Max reasoning survive a switch between codex and API', () => {
  expect(withKind({ ...codexDraft, reasoning: 'xhigh' }, 'api')).toMatchObject({ type: 'api', reasoning: 'xhigh' })
  expect(withKind({ ...draftOf(local), reasoning: 'max' }, 'codex')).toMatchObject({ type: 'codex', reasoning: 'max' })
})
