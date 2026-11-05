import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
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

const SIGLUS_CONFIG = { siglus_const_profile: 0, siglus_game_font: 'Noto Sans CJK JP DemiLight' }

function renderSiglus(parserConfig: Record<string, unknown> = SIGLUS_CONFIG, setDirty: (dirty: boolean) => void = () => {}) {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: parserConfig })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <EngineContext.Provider value="siglus">
      <MemoryRouter initialEntries={['/p/s/settings/text-box']}>
        <Routes>
          <Route element={<Outlet context={{ refresh: () => {}, setDirty, setCount: () => {} }} />}>
            <Route path="/p/s/settings/text-box" element={<TextBoxPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </EngineContext.Provider>,
  )
}

test('a siglus project shows the Message font field with the game font as its placeholder and a hint', async () => {
  renderSiglus()
  const field = await screen.findByLabelText('Message font')
  expect(field).toHaveAttribute('placeholder', 'Noto Sans CJK JP DemiLight')
  expect(field).toHaveAccessibleDescription('Pick a monospaced font such as ＭＳ ゴシック if English letters overlap in game')
  expect(screen.getByText('Pick a monospaced font such as ＭＳ ゴシック if English letters overlap in game')).toBeInTheDocument()
})

test('saving a font sends the whole parser config plus siglus_font', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderSiglus()
  await userEvent.type(await screen.findByLabelText('Message font'), 'ＭＳ ゴシック')
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { ...SIGLUS_CONFIG, siglus_font: 'ＭＳ ゴシック' } }))
})

test('a font save keeps the keys the server stored after the page opened', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderSiglus()
  const field = await screen.findByLabelText('Message font')
  const fresh = { siglus_const_profile: 2, siglus_game_font: 'Meiryo' }
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: fresh })
  await userEvent.type(field, 'ＭＳ ゴシック')
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { ...fresh, siglus_font: 'ＭＳ ゴシック' } }))
})

test('clearing the font and saving sends the config without siglus_font', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderSiglus({ ...SIGLUS_CONFIG, siglus_font: 'ＭＳ ゴシック' })
  await userEvent.clear(await screen.findByLabelText('Message font'))
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: SIGLUS_CONFIG }))
})

test('a kirikiri project has no Message font field', async () => {
  renderPage('kirikiri')
  await screen.findByLabelText('Parser settings')
  expect(screen.queryByLabelText('Message font')).not.toBeInTheDocument()
})

test('a 422 from the server shows its detail under the field', async () => {
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'the font name must not contain a quote' }))
  renderSiglus()
  await userEvent.type(await screen.findByLabelText('Message font'), 'bad')
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('the font name must not contain a quote')
})

test('a font save refreshes the parser editor so it does not show a stale copy', async () => {
  const saved = { ...project(), engine: 'siglus', parser_config: { ...SIGLUS_CONFIG, siglus_font: 'ＭＳ ゴシック' } }
  vi.spyOn(api, 'updateProject').mockResolvedValue(saved)
  renderSiglus()
  await userEvent.type(await screen.findByLabelText('Message font'), 'ＭＳ ゴシック')
  vi.spyOn(api, 'getProject').mockResolvedValue(saved)
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await waitFor(() => expect((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value).toContain('ＭＳ ゴシック'))
})

test('a font saved through the Parser editor shows in the font field', async () => {
  renderSiglus()
  await screen.findByLabelText('Message font')
  const withFont = { ...SIGLUS_CONFIG, siglus_font: 'Meiryo' }
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  const editor = screen.getByLabelText('Parser settings')
  await userEvent.clear(editor)
  await userEvent.click(editor)
  await userEvent.paste(JSON.stringify(withFont))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  await waitFor(() => expect(screen.getByLabelText('Message font')).toHaveValue('Meiryo'))
})

test('a font save leaves unsaved Parser JSON alone and the page stays dirty', async () => {
  const setDirty = vi.fn()
  const withFont = { ...SIGLUS_CONFIG, siglus_font: 'Meiryo' }
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  renderSiglus(SIGLUS_CONFIG, setDirty)
  const editor = (await screen.findByLabelText('Parser settings')) as HTMLTextAreaElement
  await userEvent.click(editor)
  await userEvent.paste(' ')
  const typed = editor.value
  await userEvent.type(screen.getByLabelText('Message font'), 'Meiryo')
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await screen.findByRole('status')
  await waitFor(() => expect(api.getProject).toHaveBeenCalledTimes(3)) // page open, the save's re-read, the refresh
  expect((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value).toBe(typed)
  expect(setDirty).toHaveBeenLastCalledWith(true)
})
