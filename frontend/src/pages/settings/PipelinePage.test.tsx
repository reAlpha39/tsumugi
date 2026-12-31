import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { HostSettings, ProjectOut, RunnerView, SettingsOut } from '../../types'
import { PipelinePage } from './PipelinePage'

const codex: RunnerView = { name: 'sol', type: 'codex', base_url: null, model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false, has_key: false }
const settings = { runners: [codex], host: {} as HostSettings }

function renderPipelinePage(overrides: Partial<ProjectOut> = {}, app: Partial<SettingsOut> = {}) {
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, overrides))
  vi.spyOn(api, 'getSettings').mockResolvedValue({ cli_custom_agent: {}, cli_content_guard: {}, ...settings, ...app })
  return render(
    <MemoryRouter initialEntries={['/p/s/settings/pipeline']}>
      <Routes>
        <Route path="/p/:slug/settings/pipeline" element={<PipelinePage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('the page has no help line', async () => {
  renderPipelinePage()
  expect(await screen.findByRole('heading', { name: 'Pipeline' })).toBeInTheDocument()
  expect(screen.queryByText(/Each stage uses one runner/)).not.toBeInTheDocument()
  expect(screen.queryByText(/only after review/)).not.toBeInTheDocument()
})

test("the Read-through row shows the project's switch and the number of its routes", async () => {
  const route = (name: string) => ({ name, before: [], scripts: [] })
  renderPipelinePage({ stage_runners: { review: 'sol' }, route_review: true, routes: [route('Prologue'), route('Nana A'), route('Ran A')] })
  expect(await screen.findByRole('switch', { name: 'Read-through' })).toBeChecked()
  expect(screen.getByRole('link', { name: 'Routes (3)' })).toHaveAttribute('href', '/p/s/reference?tab=routes')
})

test('the row for explicit scripts reads its switch from the project and the content guard from the settings', async () => {
  renderPipelinePage({ stage_runners: { review: 'sol' }, route_review: true, route_explicit: true }, { cli_content_guard: { codex: true } })
  expect(await screen.findByRole('checkbox', { name: 'Include explicit scripts' })).toBeChecked()
  expect(screen.getByRole('note')).toHaveTextContent('The content guard for Codex is on')
})
