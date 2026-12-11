import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { HostSettings } from '../../types'
import { PipelinePage } from './PipelinePage'

const settings = { runners: [], host: {} as HostSettings }

function renderPipelinePage() {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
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
  expect(await screen.findByRole('heading', { name: 'Pipeline and runners' })).toBeInTheDocument()
  expect(screen.queryByText(/Each stage uses one runner/)).not.toBeInTheDocument()
  expect(screen.queryByText(/only after review/)).not.toBeInTheDocument()
})
