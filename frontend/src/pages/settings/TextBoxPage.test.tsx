import { beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import { EngineContext } from '../../context'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { SpeakerDetection } from '../../types'
import { TextBoxPage } from './TextBoxPage'
import { findToast, mountToaster } from '../../test/toast'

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
  expect(await screen.findByRole('button', { name: '+ Add setting' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Parser settings')).not.toBeInTheDocument()
  expect(screen.queryByText(/The parser settings are Kirikiri/)).not.toBeInTheDocument()
})

function renderBgi(parserConfig: Record<string, unknown>, engine = 'bgi') {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine, parser_config: parserConfig })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <EngineContext.Provider value={engine}>
      <MemoryRouter initialEntries={['/p/s/settings/text-box']}>
        <TextBoxPage />
      </MemoryRouter>
    </EngineContext.Provider>,
  )
}

test('a bgi project has a Default font size field and an Artemis or Kirikiri one does not', async () => {
  const bgi = renderBgi({})
  expect(await screen.findByLabelText('Default font size')).toHaveAttribute('placeholder', 'Optional')
  bgi.unmount()
  const artemis = renderBgi({}, 'artemis')
  await screen.findByText(/The parser settings are Kirikiri's/)
  expect(screen.queryByLabelText('Default font size')).not.toBeInTheDocument()
  artemis.unmount()
  renderPage('kirikiri')
  await screen.findByRole('button', { name: '+ Add setting' })
  expect(screen.queryByLabelText('Default font size')).not.toBeInTheDocument()
})

test('the bgi card no longer says the box size is all that applies; the artemis card still does', async () => {
  const bgi = renderBgi({})
  await screen.findByLabelText('Default font size')
  expect(screen.getByText(/This game's scripts come from Extract with bundled tools\.$/)).toBeInTheDocument()
  bgi.unmount()
  renderBgi({}, 'artemis')
  expect(await screen.findByText(/so the message box size above is all that applies/)).toBeInTheDocument()
})

test('saving a default font size sends it with the other parser keys', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ other: 1 })
  await userEvent.type(await screen.findByLabelText('Default font size'), '36')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', {
      chars_per_line: project().chars_per_line,
      lines_per_box: project().lines_per_box,
      parser_config: { other: 1, bgi_default_font_size: 36 },
    }),
  )
})

test('saving with the default font size unchanged sends the box sizes only', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ other: 1, bgi_default_font_size: 36 })
  expect(await screen.findByLabelText('Default font size')).toHaveValue(36)
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', {
      chars_per_line: project().chars_per_line,
      lines_per_box: project().lines_per_box,
    }),
  )
})

test('saving with no default font size set and the field blank sends the box sizes only', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ other: 1 })
  await screen.findByLabelText('Default font size')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', {
      chars_per_line: project().chars_per_line,
      lines_per_box: project().lines_per_box,
    }),
  )
})

test('clearing the default font size sends the config without the key', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ other: 1, bgi_default_font_size: 36 })
  const field = await screen.findByLabelText('Default font size')
  expect(field).toHaveValue(36)
  await userEvent.clear(field)
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', {
      chars_per_line: project().chars_per_line,
      lines_per_box: project().lines_per_box,
      parser_config: { other: 1 },
    }),
  )
})

test('a default font size outside 8 to 200 is refused before anything is sent', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({})
  await userEvent.type(await screen.findByLabelText('Default font size'), '7')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(await screen.findByText('The default font size must be a whole number from 8 to 200.')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

test('a catsystem2 project has the normal size field and neither a font size field nor a Parser card', async () => {
  renderBgi({ cs2_normal_chars: 68 }, 'catsystem2')
  expect(await screen.findByLabelText('Characters at normal size')).toHaveValue(68)
  expect(screen.queryByLabelText('Default font size')).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Parser' })).not.toBeInTheDocument()
  expect(screen.queryByText(/The parser settings are Kirikiri/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '+ Add setting' })).not.toBeInTheDocument()
})

test('an nscripter2 project has the two size fields only and no Parser card', async () => {
  renderBgi({}, 'nscripter2')
  expect(await screen.findAllByRole('spinbutton')).toHaveLength(2)
  expect(screen.queryByRole('heading', { name: 'Parser' })).not.toBeInTheDocument()
  expect(screen.queryByText(/The parser settings are Kirikiri/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '+ Add setting' })).not.toBeInTheDocument()
})

test('a tyranoscript project has the two size fields only and no Parser card', async () => {
  renderBgi({ bgi_default_font_size: 26 }, 'tyranoscript')
  expect(await screen.findAllByRole('spinbutton')).toHaveLength(2)
  expect(screen.queryByLabelText('Default font size')).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Parser' })).not.toBeInTheDocument()
  expect(screen.queryByText(/The parser settings are Kirikiri/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: '+ Add setting' })).not.toBeInTheDocument()
})

test('saving a tyranoscript width sends no parser config, so the font size stays', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ bgi_default_font_size: 26 }, 'tyranoscript')
  const field = await screen.findByLabelText('Characters per line')
  await userEvent.clear(field)
  await userEvent.type(field, '50')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', { chars_per_line: 50, lines_per_box: project().lines_per_box }),
  )
})

test.each([
  ['70', { cs2_normal_chars: 70 }],
  ['', {}],
])('saving the normal size as "%s" sends the matching parser config', async (typed, parser_config) => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({ cs2_normal_chars: 68 }, 'catsystem2')
  const field = await screen.findByLabelText('Characters at normal size')
  await userEvent.clear(field)
  if (typed) await userEvent.type(field, typed)
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith('s', {
      chars_per_line: project().chars_per_line,
      lines_per_box: project().lines_per_box,
      parser_config,
    }),
  )
})

test('a normal size outside 20 to 200 is refused before anything is sent', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderBgi({}, 'catsystem2')
  await userEvent.type(await screen.findByLabelText('Characters at normal size'), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(await screen.findByText('Characters at normal size must be a whole number from 20 to 200.')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

const SIGLUS_CONFIG = { siglus_const_profile: 0, siglus_game_font: 'Noto Sans CJK JP DemiLight' }

function renderSiglus(parserConfig: Record<string, unknown> = SIGLUS_CONFIG, setDirty: (dirty: boolean) => void = () => {}) {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: parserConfig })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <EngineContext.Provider value="siglus">
      <MemoryRouter initialEntries={['/p/s/settings/text-box']}>
        <Routes>
          <Route element={<Outlet context={{ refresh: () => {}, setDirty }} />}>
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
  await screen.findByRole('button', { name: '+ Add setting' })
  expect(screen.queryByLabelText('Message font')).not.toBeInTheDocument()
})

test('a 422 from the server shows its detail under the field', async () => {
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'the font name must not contain a quote' }))
  renderSiglus()
  await userEvent.type(await screen.findByLabelText('Message font'), 'bad')
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  expect(await findToast()).toHaveTextContent('the font name must not contain a quote')
})

test('a font save refreshes the parser editor so it does not show a stale copy', async () => {
  const saved = { ...project(), engine: 'siglus', parser_config: { ...SIGLUS_CONFIG, siglus_font: 'ＭＳ ゴシック' } }
  vi.spyOn(api, 'updateProject').mockResolvedValue(saved)
  renderSiglus()
  await userEvent.type(await screen.findByLabelText('Message font'), 'ＭＳ ゴシック')
  vi.spyOn(api, 'getProject').mockResolvedValue(saved)
  await userEvent.click(screen.getByRole('button', { name: 'Save message font' }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
  await waitFor(() => expect((screen.getByLabelText('Parser settings') as HTMLTextAreaElement).value).toContain('ＭＳ ゴシック'))
})

test('a font saved through the Parser editor shows in the font field', async () => {
  renderSiglus()
  await screen.findByLabelText('Message font')
  const withFont = { ...SIGLUS_CONFIG, siglus_font: 'Meiryo' }
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), engine: 'siglus', parser_config: withFont })
  await userEvent.click(screen.getByRole('button', { name: 'Edit as JSON' }))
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
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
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

const found = (overrides: Partial<SpeakerDetection> = {}): SpeakerDetection => ({
  applies: true,
  keys: { speaker_tag_pattern: '^【(.+)】$', speaker_tag_export: false },
  messages: 40,
  named: 38,
  names: 6,
  summary: '38 of 40 messages follow a 【name】 line.',
  skipped: 0,
  reason: null,
  ...overrides,
})

function renderDetect(parserConfig: Record<string, unknown> = { boundary_tags: ['p'] }, reads_ks = true) {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), reads_ks, parser_config: parserConfig })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  return render(
    <EngineContext.Provider value="kirikiri">
      <MemoryRouter initialEntries={['/p/s/settings/text-box']}>
        <TextBoxPage />
      </MemoryRouter>
    </EngineContext.Provider>,
  )
}

test('Detect speakers shows what it found, and Apply saves the merged parser config once', async () => {
  const detect = vi.spyOn(api, 'detectSpeakers').mockResolvedValue(found())
  const saved = { ...project(), parser_config: { boundary_tags: ['p'], ...found().keys } }
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(saved)
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Detect speakers' }))
  expect(await screen.findByText('38 of 40 messages follow a 【name】 line.')).toBeInTheDocument()
  expect(detect).toHaveBeenCalledWith('s')
  await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
  await waitFor(() => expect(update).toHaveBeenCalledTimes(1))
  expect(update).toHaveBeenCalledWith('s', { parser_config: { boundary_tags: ['p'], ...found().keys } })
  expect(await screen.findByText(/Import again below to apply the new speaker tag pattern\./)).toBeInTheDocument()
})

test('Apply merges into JSON the owner edited and has not saved', async () => {
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue(found())
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const editor = await screen.findByLabelText('Parser settings')
  await userEvent.clear(editor)
  await userEvent.click(editor)
  await userEvent.paste('{"skip_blocks": ["x"]}')
  await userEvent.click(screen.getByRole('button', { name: 'Detect speakers' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Apply' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', { parser_config: { skip_blocks: ['x'], ...found().keys } }))
})

test('Apply with JSON that does not parse shows the invalid-JSON failure and saves nothing', async () => {
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue(found())
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const editor = await screen.findByLabelText('Parser settings')
  await userEvent.type(editor, '{{')
  await userEvent.click(screen.getByRole('button', { name: 'Detect speakers' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Apply' }))
  expect(await screen.findByText('The parser settings are not valid JSON.')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

test('a finding with no keys shows the summary and no Apply', async () => {
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue(found({ keys: {}, summary: 'Nothing to change.' }))
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Detect speakers' }))
  expect(await screen.findByText('Nothing to change.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Apply' })).not.toBeInTheDocument()
})

test('a finding that does not apply shows its reason and no Apply', async () => {
  vi.spyOn(api, 'detectSpeakers').mockResolvedValue(found({ applies: false, keys: {}, summary: '', reason: 'set by hand' }))
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Detect speakers' }))
  expect(await screen.findByText('set by hand')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Apply' })).not.toBeInTheDocument()
})

test('a failed detection shows the failure and no Apply', async () => {
  vi.spyOn(api, 'detectSpeakers').mockRejectedValue(new Error('boom'))
  renderDetect()
  await userEvent.click(await screen.findByRole('button', { name: 'Detect speakers' }))
  expect(await findToast()).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Apply' })).not.toBeInTheDocument()
})

test('a project that does not read .ks (a .scn game) has no Detect speakers button', async () => {
  renderDetect({}, false)
  await screen.findByRole('button', { name: '+ Add setting' })
  expect(screen.queryByRole('button', { name: 'Detect speakers' })).not.toBeInTheDocument()
})

test('saving a speaker tag pattern or export change says to import again', async () => {
  const saved = { ...project(), parser_config: { speaker_tag_pattern: 'x' } }
  vi.spyOn(api, 'updateProject').mockResolvedValue(saved)
  renderDetect({})
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const editor = await screen.findByLabelText('Parser settings')
  await userEvent.clear(editor)
  await userEvent.click(editor)
  await userEvent.paste('{"speaker_tag_pattern": "x"}')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await screen.findByText(/Import again below to apply the new speaker tag pattern\./)).toBeInTheDocument()
})

beforeEach(mountToaster)
