import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { EngineContext } from '../../context'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { TextBoxPage } from './TextBoxPage'

const settings = { runners: [], host: {} as import('../../types').HostSettings }

function renderPage(engine: string) {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), parser_config: { boundary_tags: ['p'] } })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <EngineContext.Provider value={engine}>
      <MemoryRouter initialEntries={['/p/s/settings/text-box']}>
        <TextBoxPage />
      </MemoryRouter>
    </EngineContext.Provider>,
  )
}

test('an artemis project is told the parser settings are Kirikiri\'s', async () => {
  renderPage('artemis')
  expect(await screen.findByText(/The parser settings are Kirikiri's/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Parser settings')).not.toBeInTheDocument()
})

test('a bgi project is told the same: its scripts come from the bundled tools too', async () => {
  renderPage('bgi')
  expect(await screen.findByText(/The parser settings are Kirikiri's/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Parser settings')).not.toBeInTheDocument()
})

test('a kirikiri project keeps the parser fields', async () => {
  renderPage('kirikiri')
  expect(await screen.findByLabelText('Parser settings')).toBeInTheDocument()
  expect(screen.queryByText(/The parser settings are Kirikiri/)).not.toBeInTheDocument()
})
