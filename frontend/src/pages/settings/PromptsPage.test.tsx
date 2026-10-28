import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { SettingsPage } from '../SettingsPage'
import { PromptsPage } from './PromptsPage'

vi.mock('../../components/settings/useSettingsData', () => ({ useSettingsData: () => ({ data: { project: { stage_runners: {} }, settings: { runners: [] } }, failed: false }) }))

test('shows stage tabs, selects Review and marks changed templates', async () => {
  const entry = { system: '', user: '', default_system: '', default_user: '', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: {
    draft: entry, review: { ...entry, is_default: false }, fluency: entry, autofix: entry, escalate: entry,
  } })
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes>
    <Route path="/p/:slug/settings/prompts" element={<PromptsPage />} />
  </Routes></MemoryRouter>)
  expect(screen.getByRole('heading', { name: 'Prompts' })).toBeInTheDocument()
  const tabs = await screen.findAllByRole('tab')
  expect(tabs.map((tab) => tab.textContent)).toEqual(['Draft', 'Review', 'Fluency', 'Auto-fix', 'Escalate'])
  expect(within(tabs[1]).getByLabelText('Changed from default')).toHaveClass('bg-ochre')
  await userEvent.click(tabs[1])
  expect(tabs[1]).toHaveAttribute('aria-selected', 'true')
})

test('edits survive tab switches, reset and discard, and save errors are shown', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'default system', default_user: 'default user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry } })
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
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('default system')
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
  expect(save).toHaveBeenCalledTimes(3)
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.queryByText('Unsaved edit')).not.toBeInTheDocument()
})


test('real Settings blocker catches an edit on an inactive stage', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry } })
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
  const router = createMemoryRouter([{ path: '/p/:slug/settings', element: <SettingsPage />, children: [
    { path: 'prompts', element: <PromptsPage /> }, { path: 'style-guide', element: <div>Style page</div> },
  ] }, { path: '/outside', element: <div>Outside</div> }], { initialEntries: ['/p/s/settings/prompts'] })
  render(<RouterProvider router={router} />)
  await userEvent.click(await screen.findByRole('tab', { name: 'Review' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' edit')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Discard unsaved changes?')
  await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
  await router.navigate('/outside')
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Discard unsaved changes?')
})

test('a save finishing after a tab switch and another edit preserves that edit', async () => {
  const entry = { system: 'system', user: 'user', default_system: 'system', default_user: 'user', is_default: true, variables: [] }
  vi.spyOn(api, 'getPrompts').mockResolvedValue({ stages: { draft: entry, review: entry, fluency: entry, autofix: entry, escalate: entry } })
  let resolve!: (value: typeof entry) => void
  vi.spyOn(api, 'savePrompt').mockReturnValue(new Promise(r => { resolve = r }))
  render(<MemoryRouter initialEntries={['/p/s/settings/prompts']}><Routes><Route path="/p/:slug/settings/prompts" element={<PromptsPage />} /></Routes></MemoryRouter>)
  await userEvent.click(await screen.findByRole('tab', { name: 'Review' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' first')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await userEvent.type(screen.getByLabelText('System prompt'), ' second')
  await userEvent.click(screen.getByRole('tab', { name: 'Draft' }))
  await act(async () => resolve({ ...entry, system: 'system first', is_default: false }))
  await vi.waitFor(() => expect(within(screen.getByRole('tab', { name: /^Review/ })).getByLabelText('Changed from default')).toBeInTheDocument())
  await userEvent.click(screen.getByRole('tab', { name: /^Review/ }))
  expect(screen.getByLabelText('System prompt')).toHaveValue('system first second')
  expect(screen.getByText('Unsaved edit')).toBeInTheDocument()
})
