import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { PromptsPage } from './PromptsPage'

vi.mock('../../components/settings/useSettingsData', () => ({ useSettingsData: () => ({ data: {}, failed: false }) }))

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
