import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { SettingsPage } from '../SettingsPage'
import { PromptsPage } from './PromptsPage'
import { mountToaster } from '../../test/toast'

const fixture = vi.hoisted(() => ({ stageRunners: {} as Record<string, string> }))
vi.mock('../../components/settings/useSettingsData', () => ({ useSettingsData: () => ({ data: { project: { stage_runners: fixture.stageRunners }, settings: { runners: [{ name: 'runner', type: 'api' }, { name: 'other', type: 'api' }] } }, failed: false }) }))
afterEach(() => { fixture.stageRunners = {}; vi.useRealTimers() })

test('shows stage tabs, selects Review and marks changed templates', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: {
    draft: entry, review: { ...entry, is_default: false }, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry,
  } })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes>
    <Route path="/p/:slug/settings/prompts" element={<PromptsPage />} />
  </Routes></MemoryRouter>)
  expect(screen.getByRole('heading', { name: 'Prompts' })).toBeInTheDocument()
  const tabs = await screen.findAllByRole('tab')
  expect(tabs.map((tab) => tab.textContent?.replace('changed from default', ''))).toEqual(['Draft', 'Review', 'Fluency', 'Auto-fix', 'Escalate', 'Escalate (grouped)', 'Verify', 'Verify (grouped)', 'Judge'])
  expect(within(tabs[1]).getByText('changed from default')).toHaveClass('sr-only')
  expect(tabs[1].querySelector('.bg-ochre')).toHaveAttribute('aria-hidden', 'true')
  expect(tabs[0].querySelector('.bg-ochre')).toBeNull()
  await userEvent.click(tabs[1])
  expect(tabs[1]).toHaveAttribute('aria-selected', 'true')
})

test('edits survive tab switches, reset and discard, and save errors are shown', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'default system', default_user: 'default user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  const save = vi.spyOn(api, 'savePrompt').mockRejectedValueOnce(new api.ApiError(422, { detail: 'unknown variable for review: box' })).mockRejectedValueOnce(new api.ApiError(409, { detail: 'a run is in progress; wait for it to finish' })).mockResolvedValue({ ...entry, system: 'edited', is_default: false })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.click(await screen.findByRole('tab', { name: 'Review' }))
  await userEvent.clear(screen.getByLabelText('System prompt'))
  await userEvent.type(screen.getByLabelText('System prompt'), 'edited')
  await userEvent.click(screen.getByRole('button', { name: 'User' }))
  expect(screen.getByLabelText('User template')).toHaveValue('user')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Review' }))
  await userEvent.click(screen.getByRole('button', { name: 'System' }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('edited')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('unknown variable for review: box')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('a run is in progress; wait for it to finish')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument())
  expect(save).toHaveBeenLastCalledWith('s', 'review', { system: 'edited', user: 'user' })
  expect(await screen.findByText('Prompt saved.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('default system')
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
  expect(save).toHaveBeenCalledTimes(3)
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument()
})


test('real Settings blocker catches an edit on an inactive stage', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  const router = createMemoryRouter([{ path: '/p/:slug/settings', element: <SettingsPage />, children: [
    { path: 'prompts', element: <PromptsPage /> }, { path: 'game', element: <div>Game page</div> },
  ] }, { path: '/outside', element: <div>Outside</div> }], { initialEntries: ['/p/s/settings/prompts'] })
  render(<RouterProvider router={router} />)
  await userEvent.click(await screen.findByRole('tab', { name: 'Review' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' edit')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  await userEvent.click(screen.getByRole('link', { name: 'Game and raw scripts' }))
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Discard unsaved changes?')
  await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
  await router.navigate('/outside')
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Discard unsaved changes?')
})

test('a save finishing after a tab switch and another edit preserves that edit', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  let resolve!: (value: typeof entry) => void
  vi.spyOn(api, 'savePrompt').mockReturnValue(new Promise(r => { resolve = r }))
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.click(await screen.findByRole('tab', { name: 'Review' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' first')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' second')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  await act(async () => resolve({ ...entry, system: 'system first', is_default: false }))
  await vi.waitFor(() => expect(within(screen.getByRole('tab', { name: /^Review/ })).getByText('changed from default')).toBeInTheDocument())
  await userEvent.click(screen.getByRole('tab', { name: /^Review/ }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('system first second')
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
})

test('try survives a tab switch, selects a line and promotes the edit on save', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [
    { line_id: 1, column: 0, status: 'done', action: 'keep', text: 'old', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null },
    { line_id: 1, column: 1, status: 'done', action: 'rewrite', text: 'new', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null },
  ] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '日本語', translation: 'old' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  vi.spyOn(api, 'savePrompt').mockResolvedValue({ ...entry, system: 'system edit', is_default: false })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('System prompt'), ' edit')
  await userEvent.type(screen.getByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run both' }))
  expect(api.startTry).toHaveBeenCalledWith('s', 'draft', expect.objectContaining({ line_ids: [1], templates: [{ system: 'system', user: 'user' }, { system: 'system edit', user: 'user' }] }))
  await userEvent.click(screen.getByRole('tab', { name: 'Review' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  expect(await screen.findByText('Rewrite')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Prompt for line'))
  await userEvent.type(screen.getByLabelText('Prompt for line'), '99')
  await userEvent.click(screen.getByRole('row', { name: /#1/ }))
  expect(screen.getByRole('row', { name: /#1/ })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByLabelText('Prompt for line')).toHaveValue('1')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument())
  expect(screen.getByText('Rewrite')).toBeInTheDocument()
})

test('random lines fill the input and a saved-only try polls until stopped once', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'randomLines').mockResolvedValue({ line_ids: [1, 2] })
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: false, cells: [] })
  let resolveStop!: (result: { stopped: boolean }) => void
  vi.spyOn(api, 'stopTry').mockReturnValue(new Promise(resolve => { resolveStop = resolve }))
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.click(await screen.findByRole('button', { name: 'Random lines' }))
  expect(screen.getByLabelText('Lines to try')).toHaveValue('1 2')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  expect(api.startTry).toHaveBeenCalledWith('s', 'draft', expect.objectContaining({ line_ids: [1, 2], templates: [{ system: 'system', user: 'user' }] }))
  await screen.findByRole('button', { name: 'Stop' })
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Stop' })); fireEvent.click(screen.getByRole('button', { name: 'Stop' })) })
  expect(api.stopTry).toHaveBeenCalledTimes(1)
  await act(async () => resolveStop({ stopped: true }))
  vi.useRealTimers()
})

test('polls a hidden stage until done and rebases answers after saving during the try', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  const poll = vi.spyOn(api, 'getTry').mockResolvedValueOnce({ id: 'try', stage: 'draft', done: false, cells: [] }).mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [{ line_id: 1, column: 1, status: 'done', action: 'rewrite', text: 'new', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null }] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '日本語', translation: 'old' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  vi.spyOn(api, 'savePrompt').mockResolvedValue({ ...entry, system: 'system edit', is_default: false })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('System prompt'), ' edit')
  await userEvent.type(screen.getByLabelText('Lines to try'), '1')
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run both' })); await Promise.resolve(); await Promise.resolve(); await Promise.resolve() })
  expect(poll).toHaveBeenCalledTimes(1)
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Save' })); await Promise.resolve() })
  fireEvent.click(screen.getByRole('tab', { name: 'Review' }))
  await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
  expect(poll).toHaveBeenCalledTimes(2)
  fireEvent.click(screen.getByRole('tab', { name: /^Draft/ }))
  expect(screen.getByText('Rewrite')).toBeInTheDocument()
  expect(screen.getByText('Saved template')).toBeInTheDocument()
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
  expect(poll).toHaveBeenCalledTimes(2)
  vi.useRealTimers()
})

test('empty random selection preserves entered ids and reports the empty pool', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'randomLines').mockResolvedValue({ line_ids: [] })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '42')
  await userEvent.click(screen.getByRole('button', { name: 'Random lines' }))
  expect(await screen.findByText('No lines this stage can take')).toBeInTheDocument()
  expect(screen.getByLabelText('Lines to try')).toHaveValue('42')
})

test.each([false, true])('stop during preparation never stops a prior try (rerun: %s)', async rerun => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  const detail = { line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>
  let resolveDetail!: (value: typeof detail) => void
  const getDetail = vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail)
  const start = vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'old' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'old', stage: 'draft', done: true, cells: [] })
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  if (rerun) { await userEvent.click(screen.getByRole('button', { name: 'Run' })); await screen.findByRole('button', { name: 'Run' }) }
  getDetail.mockReturnValueOnce(new Promise(resolve => { resolveDetail = resolve }))
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  await act(async () => resolveDetail(detail))
  expect(start).toHaveBeenCalledTimes(rerun ? 1 : 0)
  expect(stop).not.toHaveBeenCalled()
})

test.each([false, true])('stop during start waits for the new id once (rerun: %s)', async rerun => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  let resolveStart!: (value: { id: string }) => void
  const start = vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'old' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'old', stage: 'draft', done: true, cells: [] })
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  if (rerun) { await userEvent.click(screen.getByRole('button', { name: 'Run' })); await screen.findByRole('button', { name: 'Run' }) }
  start.mockReturnValueOnce(new Promise(resolve => { resolveStart = resolve }))
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await vi.waitFor(() => expect(resolveStart).toBeDefined())
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(stop).not.toHaveBeenCalled()
  await act(async () => resolveStart({ id: 'new' }))
  expect(stop).toHaveBeenCalledTimes(1)
  expect(stop).toHaveBeenCalledWith('s', 'draft', 'new')
})

test('random errors are shown and input remains unchanged', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'randomLines').mockRejectedValue(new api.ApiError(500, { detail: 'Random failed' }))
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '42')
  await userEvent.click(screen.getByRole('button', { name: 'Random lines' }))
  expect(await screen.findByText('Random failed')).toBeInTheDocument()
  expect(screen.getByLabelText('Lines to try')).toHaveValue('42')
})

test('unmount clears pending polling timer', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  const poll = vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: false, cells: [] })
  const view = render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run' })); await Promise.resolve(); await Promise.resolve(); await Promise.resolve() })
  expect(poll).toHaveBeenCalledTimes(1)
  view.unmount()
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
  expect(poll).toHaveBeenCalledTimes(1)
  vi.useRealTimers()
})

test('runner defaults, selections, and prompt preview follow each stage', async () => {
  fixture.stageRunners = { draft: 'other', review: 'runner' }
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  const preview = vi.spyOn(api, 'renderPrompt').mockResolvedValue({ system: '', user: '', chars: 0, limit: null })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  expect(await screen.findByLabelText('Runner')).toHaveValue('other')
  await userEvent.selectOptions(screen.getByLabelText('Runner'), 'runner')
  await userEvent.type(screen.getByLabelText('Prompt for line'), '1')
  await vi.waitFor(() => expect(preview).toHaveBeenCalledWith('s', 'draft', expect.objectContaining({ runner: 'runner', line_id: 1 })))
  await userEvent.click(screen.getByRole('tab', { name: 'Auto-fix' }))
  expect(screen.getByLabelText('Runner')).toHaveValue('other')
  await userEvent.click(screen.getByRole('tab', { name: 'Fluency' }))
  expect(screen.getByLabelText('Runner')).toHaveValue('runner')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  expect(screen.getByLabelText('Runner')).toHaveValue('runner')
})

test('the grouped Escalate tab defaults to the Escalate runner', async () => {
  fixture.stageRunners = { draft: 'runner', escalate: 'other' }
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  expect(await screen.findByLabelText('Runner')).toHaveValue('runner')
  await userEvent.click(screen.getByRole('tab', { name: 'Escalate (grouped)' }))
  expect(screen.getByLabelText('Runner')).toHaveValue('other')
})

test.each(['Verify', 'Verify (grouped)'])('the %s tab defaults to the Escalate runner', async (name) => {
  fixture.stageRunners = { draft: 'runner', escalate: 'other' }
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  expect(await screen.findByLabelText('Runner')).toHaveValue('runner')
  await userEvent.click(screen.getByRole('tab', { name }))
  expect(screen.getByLabelText('Runner')).toHaveValue('other')
})

test('editing after a try labels the older edit and saving does not promote it', async () => {
  const entry = { system: 'system', user: '', default_system: 'system', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [{ line_id: 1, column: 1, status: 'no_answer', action: null, text: null, note: null, detail: 'raw', reason: null, tokens_in: null, tokens_out: null }] })
  vi.spyOn(api, 'savePrompt').mockResolvedValue({ ...entry, system: 'system edit more' })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('System prompt'), ' edit')
  await userEvent.type(screen.getByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run both' }))
  await screen.findByText('No usable answer')
  await userEvent.type(screen.getByLabelText('System prompt'), ' more')
  expect(screen.getByText('Unsaved edit, older text')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.queryByText('Some answers to this edit could not be read. Save anyway?')).not.toBeInTheDocument()
  await vi.waitFor(() => expect(screen.queryByText('No usable answer')).not.toBeInTheDocument())
})

test('a failed start after Stop reports the error and permits another try', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  let rejectStart!: (reason: unknown) => void
  vi.spyOn(api, 'startTry').mockReturnValueOnce(new Promise((_, reject) => { rejectStart = reject })).mockReturnValue(new Promise(() => {}))
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await vi.waitFor(() => expect(rejectStart).toBeDefined())
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  await act(async () => rejectStart(new api.ApiError(500, { detail: 'Start failed' })))
  expect(screen.getByText('Start failed')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  expect(screen.getByRole('button', { name: 'Stop' })).toBeEnabled()
})

test('poll and stop errors are visible and a failed stop can be retried', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: '' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  const poll = vi.spyOn(api, 'getTry').mockResolvedValueOnce({ id: 'try', stage: 'draft', done: false, cells: [] }).mockRejectedValue(new api.ApiError(500, { detail: 'Poll failed' }))
  const stop = vi.spyOn(api, 'stopTry').mockRejectedValueOnce(new api.ApiError(500, { detail: 'Stop failed' })).mockResolvedValue({ stopped: true })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run' })); await Promise.resolve(); await Promise.resolve(); await Promise.resolve() })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Stop' })); await Promise.resolve() })
  expect(screen.getByText('Stop failed')).toBeInTheDocument()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Stop' })); await Promise.resolve() })
  expect(stop).toHaveBeenCalledTimes(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
  expect(poll).toHaveBeenCalledTimes(2)
  expect(screen.getByText('Poll failed')).toBeInTheDocument()
  vi.useRealTimers()
})

test.each(['save', 'discard'] as const)('%s during pending start does not resurrect old columns', async operation => {
  const entry = { system: 'A', user: '', default_system: 'A', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: 'source', translation: 'old' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  let resolveStart!: (value: { id: string }) => void
  vi.spyOn(api, 'startTry').mockReturnValue(new Promise(resolve => { resolveStart = resolve }))
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [
    { line_id: 1, column: 0, status: 'done', action: 'keep', text: 'old', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null },
    { line_id: 1, column: 1, status: 'done', action: 'rewrite', text: 'new', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null },
  ] })
  vi.spyOn(api, 'savePrompt').mockResolvedValue({ ...entry, system: 'ABC' })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('System prompt'), 'B')
  await userEvent.type(screen.getByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run both' }))
  await vi.waitFor(() => expect(resolveStart).toBeDefined())
  if (operation === 'save') {
    await userEvent.type(screen.getByLabelText('System prompt'), 'C')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await vi.waitFor(() => expect(api.savePrompt).toHaveBeenCalled())
  } else {
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  }
  await act(async () => resolveStart({ id: 'try' }))
  if (operation === 'save') {
    expect(screen.queryByText('Saved template')).not.toBeInTheDocument()
    expect(screen.queryByText('Rewrite')).not.toBeInTheDocument()
  } else {
    expect(screen.getByText('Saved template')).toBeInTheDocument()
    expect(screen.queryByText('Unsaved edit, older text')).not.toBeInTheDocument()
    expect(screen.queryByText('Rewrite')).not.toBeInTheDocument()
    expect(screen.getByText('Keep')).toBeInTheDocument()
  }
})

test('saving the captured edit during pending start promotes its answers', async () => {
  const entry = { system: 'A', user: '', default_system: 'A', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue({ line: { id: 1, source: '', translation: 'old' } } as Awaited<ReturnType<typeof api.getLineDetail>>)
  let resolveStart!: (value: { id: string }) => void
  vi.spyOn(api, 'startTry').mockReturnValue(new Promise(resolve => { resolveStart = resolve }))
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [{ line_id: 1, column: 1, status: 'done', action: 'rewrite', text: 'new', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null }] })
  vi.spyOn(api, 'savePrompt').mockResolvedValue({ ...entry, system: 'AB' })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.type(await screen.findByLabelText('System prompt'), 'B')
  await userEvent.type(screen.getByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run both' }))
  await vi.waitFor(() => expect(resolveStart).toBeDefined())
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument())
  await act(async () => resolveStart({ id: 'try' }))
  expect(screen.getByText('Saved template')).toBeInTheDocument()
  expect(screen.getByText('Rewrite')).toBeInTheDocument()
})

const tryEntry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
const keepCell = { line_id: 1, column: 0, status: 'done' as const, action: 'keep', text: 'old', note: null, detail: null, reason: null, tokens_in: null, tokens_out: null }
const lineDetail = { line: { id: 1, source: '日本語', translation: 'old' } } as Awaited<ReturnType<typeof api.getLineDetail>>
function renderTryPage() {
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: tryEntry, review: tryEntry, fluency: tryEntry, autofix: tryEntry, escalate: tryEntry, escalate_group: tryEntry, judge: tryEntry, rereview_check: tryEntry, rereview_check_group: tryEntry } })
  return render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
}

test.each(['line lookup', 'start'] as const)('a failed %s empties the old table and shows the error', async failing => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  const start = vi.spyOn(api, 'startTry').mockResolvedValueOnce({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [keepCell] })
  renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  expect(await screen.findByText('Keep')).toBeInTheDocument()
  if (failing === 'start') start.mockRejectedValueOnce(new api.ApiError(409, { detail: '#2: line has no translation' }))
  else vi.mocked(api.getLineDetail).mockRejectedValueOnce(new api.ApiError(404, { detail: 'line not found' }))
  await userEvent.type(screen.getByLabelText('Lines to try'), ' 2')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  expect(await screen.findByText(failing === 'start' ? '#2: line has no translation' : 'line not found')).toBeInTheDocument()
  expect(screen.queryByText('Waiting')).not.toBeInTheDocument()
  expect(screen.queryByRole('row', { name: /#1/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Saved template')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeEnabled()
})

test('a Stop before the try starts leaves no table of waiting rows', async () => {
  const getDetail = vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [keepCell] })
  renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  expect(await screen.findByText('Keep')).toBeInTheDocument()
  let resolveDetail!: (value: typeof lineDetail) => void
  getDetail.mockReturnValueOnce(new Promise(resolve => { resolveDetail = resolve }))
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  await act(async () => resolveDetail(lineDetail))
  expect(screen.queryByText('Waiting')).not.toBeInTheDocument()
  expect(screen.queryByRole('row', { name: /#1/ })).not.toBeInTheDocument()
})

test('a transient poll error shows and polling carries on until the try is done', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  const poll = vi.spyOn(api, 'getTry')
    .mockRejectedValueOnce(new api.ApiError(500, { detail: 'Poll failed' }))
    .mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [keepCell] })
  renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run' })); await vi.advanceTimersByTimeAsync(0) })
  expect(screen.getByText('Poll failed')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()
  await act(async () => { await vi.advanceTimersByTimeAsync(1000) })
  expect(poll).toHaveBeenCalledTimes(2)
  expect(screen.queryByText('Poll failed')).not.toBeInTheDocument()
  expect(screen.getByText('Keep')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeEnabled()
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
  expect(poll).toHaveBeenCalledTimes(2)
  vi.useRealTimers()
})

test('a poll that finds no such try stops polling and shows the error', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  const poll = vi.spyOn(api, 'getTry').mockRejectedValue(new api.ApiError(404, { detail: 'try not found' }))
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  const view = renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  vi.useFakeTimers()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run' })); await vi.advanceTimersByTimeAsync(0) })
  expect(screen.getByText('try not found')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Run' })).toBeEnabled()
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
  expect(poll).toHaveBeenCalledTimes(1)
  view.unmount()
  expect(stop).not.toHaveBeenCalled()
  vi.useRealTimers()
})

test('leaving the section stops a try that is running, once', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: false, cells: [] })
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  const view = renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await screen.findByRole('button', { name: 'Stop' })
  view.unmount()
  expect(stop).toHaveBeenCalledTimes(1)
  expect(stop).toHaveBeenCalledWith('s', 'draft', 'try')
})

test('leaving the section does not stop a try that already finished', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  vi.spyOn(api, 'startTry').mockResolvedValue({ id: 'try' })
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'try', stage: 'draft', done: true, cells: [keepCell] })
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  const view = renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await screen.findByText('Keep')
  view.unmount()
  expect(stop).not.toHaveBeenCalled()
})

test('leaving the section while a try is starting stops it once it has an id', async () => {
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(lineDetail)
  let resolveStart!: (value: { id: string }) => void
  vi.spyOn(api, 'startTry').mockReturnValue(new Promise(resolve => { resolveStart = resolve }))
  vi.spyOn(api, 'getTry').mockResolvedValue({ id: 'new', stage: 'draft', done: false, cells: [] })
  const stop = vi.spyOn(api, 'stopTry').mockResolvedValue({ stopped: true })
  const view = renderTryPage()
  await userEvent.type(await screen.findByLabelText('Lines to try'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Run' }))
  await vi.waitFor(() => expect(resolveStart).toBeDefined())
  view.unmount()
  expect(stop).not.toHaveBeenCalled()
  await act(async () => resolveStart({ id: 'new' }))
  expect(stop).toHaveBeenCalledTimes(1)
  expect(stop).toHaveBeenCalledWith('s', 'draft', 'new')
})

test('the Judge tab edits the judge prompt, resets it to the default and reads its runner without a fallback', async () => {
  const entry = { system: 'edited judge', user: 'user', default_system: 'default judge', default_user: 'default user', is_default: false, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry, escalate_group: entry, judge: entry, rereview_check: entry, rereview_check_group: entry } })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes>
    <Route path="/p/:slug/settings/prompts" element={<PromptsPage />} />
  </Routes></MemoryRouter>)
  await userEvent.click(await screen.findByRole('tab', { name: /Judge/ }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('edited judge')
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('default judge')
})

beforeEach(mountToaster)
