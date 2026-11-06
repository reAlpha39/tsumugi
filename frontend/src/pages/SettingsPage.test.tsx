import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { HostActionsContext, IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { renderWithDataRouter } from '../test/dataRouter'
import { settingsRoute } from './settings/settingsRoute'
import type { SectionId } from '../components/settings/sections'

const settings = {
  runners: [{ name: 'local', type: 'api' as const, base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false }],
  host: { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null, agy_path: null, user_tools_dir: null, lan_host_actions: false },
}

const idle = { running: false, started_at: null, scripts_seen: 0 }
const running = { running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen: 3 }

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
  vi.spyOn(api, 'getBaseStyleGuide').mockResolvedValue({ text: 'Context: <x>', default_text: 'Context: <x>', is_default: true })
  vi.spyOn(api, 'getAssistantSettings').mockResolvedValue({ runner: null, default_mode: 'approval', max_tool_calls: 12, runner_ok: true, groups: { run_control: true, setup_names: true, line_repair: true, line_edit: true, try_prompt: true, spot_check: true } })
})

afterEach(() => {
  // @ts-expect-error jsdom has no scrollIntoView
  delete Element.prototype.scrollIntoView
})

function renderSettings(
  path = 'game',
  {
    isHost = false,
    hostActions = isHost,
    dump,
    vndbId = null,
    entries,
    initialIndex,
  }: { isHost?: boolean; hostActions?: boolean; dump?: typeof idle; vndbId?: string | null; entries?: string[]; initialIndex?: number } = {},
) {
  if (dump) vi.spyOn(api, 'getDump').mockResolvedValue(dump)
  if (vndbId !== null) {
    vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), vndb_id: vndbId, parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  }

  const entry = path.startsWith('#') || path === '' ? `/p/s/settings${path}` : `/p/s/settings/${path}`
  return renderWithDataRouter(
    <IsHostContext.Provider value={isHost}>
      <HostActionsContext.Provider value={hostActions}>
        <Routes>
          <Route path="/p/:slug">{settingsRoute}</Route>
          <Route path="/p/:slug/pipeline" element={<div>Run page</div>} />
          <Route path="/p/:slug/triage" element={<div>Triage page</div>} />
        </Routes>
      </HostActionsContext.Provider>
    </IsHostContext.Provider>,
    entries ?? entry,
    initialIndex,
  )
}

test('the sub-navigation lists the groups and sections in order', async () => {
  renderSettings('game')
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' })

  const groupNames = ['Project', 'Translation', 'Assistance', 'App']
  for (const name of groupNames) {
    expect(within(nav).getByText(name)).toBeInTheDocument()
  }

  const linkNames = within(nav).getAllByRole('link').map((link) => link.textContent)
  expect(linkNames).toEqual([
    'Game and raw scripts',
    'Text box and parser',
    'Pipeline and runners',
    'Style guide',
    'Prompts',
    'Characters 0',
    'Glossary 0',
    'Speaker names',
    'Assistant',
    'Base style guide',
    'Host and access',
  ])
})

test('the last group is App with Assistant, Base style guide and Host and access', async () => {
  renderSettings('game')
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' })
  const groups = Array.from(nav.querySelector('.xl\\:flex')!.children)
  const last = groups[groups.length - 1] as HTMLElement
  expect(last.firstElementChild).toHaveTextContent('App')
  expect(within(last).getAllByRole('link').map((link) => link.textContent)).toEqual(['Assistant', 'Base style guide', 'Host and access'])
})

const SECTIONS: [id: SectionId, title: string][] = [
  ['game', 'Game and raw scripts'],
  ['text-box', 'Text box and parser'],
  ['pipeline', 'Pipeline and runners'],
  ['style-guide', 'Style guide'],
  ['characters', 'Characters'],
  ['glossary', 'Glossary'],
  ['speakers', 'Speaker names'],
  ['assistant', 'Assistant'],
  ['base-style-guide', 'Base style guide'],
  ['access', 'Host and access'],
]

test.each(SECTIONS)('shows each section\'s title at its own route: %s', async (id, title) => {
  renderSettings(id)
  expect(await screen.findByRole('heading', { level: 2, name: title })).toBeInTheDocument()
  const link = screen.getByRole('link', { name: new RegExp(`^${title}`) })
  expect(link).toHaveAttribute('aria-current', 'page')
})

test('counts come from the characters and the glossary', async () => {
  vi.spyOn(api, 'getCharacters').mockResolvedValue([
    { id: 1, name_jp: 'c1', name_en: 'c1', family_en: '', given_en: 'c1', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 1 },
    { id: 2, name_jp: 'c2', name_en: 'c2', family_en: '', given_en: 'c2', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 2 },
    { id: 3, name_jp: 'c3', name_en: 'c3', family_en: '', given_en: 'c3', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '', vndb_char_id: null, user_edited_fields: [], auto_named: false, lines: 3 },
  ])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([
    { id: 1, term_jp: 't1', term_en: 't1', notes: '' },
    { id: 2, term_jp: 't2', term_en: 't2', notes: '' },
  ])
  const { unmount } = renderSettings('game')
  expect(await screen.findByRole('link', { name: 'Characters 3' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Glossary 2' })).toBeInTheDocument()
  unmount()

  vi.spyOn(api, 'getCharacters').mockRejectedValue(new Error('Rejected'))
  renderSettings('game')
  expect(await screen.findByRole('link', { name: 'Characters' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Game and raw scripts' })).toBeInTheDocument()
})

test('/settings redirects to game and keeps the hash', async () => {
  const { router } = renderSettings('#reimport')
  await screen.findByRole('heading', { level: 2, name: 'Game and raw scripts' })
  expect(router.state.location.pathname).toBe('/p/s/settings/game')
  expect(router.state.location.hash).toBe('#reimport')
})

test('#reimport at /p/s/settings/game#reimport scrolls the reimport element into view once', async () => {
  renderSettings('game#reimport')
  await screen.findByRole('heading', { level: 3, name: 'Re-import' })
  const reimport = document.getElementById('reimport')
  expect(reimport).not.toBeNull()
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1)
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[0]).toBe(reimport)
})

test('the old link form /p/s/settings#get-scripts lands on game and scrolls the get-scripts element', async () => {
  const { router } = renderSettings('#get-scripts')
  await screen.findByRole('heading', { level: 3, name: 'Get the raw scripts' })
  expect(router.state.location.pathname).toBe('/p/s/settings/game')
  const getScripts = document.getElementById('get-scripts')
  expect(getScripts).not.toBeNull()
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1)
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[0]).toBe(getScripts)
})

test('the old link form /p/s/settings#game lands on game and scrolls the game element', async () => {
  const { router } = renderSettings('#game')
  await screen.findByRole('heading', { level: 3, name: 'Game' })
  expect(router.state.location.pathname).toBe('/p/s/settings/game')
  const game = document.getElementById('game')
  expect(game).not.toBeNull()
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1)
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[0]).toBe(game)
})

test('#nothing does not call scrollIntoView and does not throw', async () => {
  expect(() => renderSettings('game#nothing')).not.toThrow()
  await screen.findByRole('heading', { level: 3, name: 'Game' })
  expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled()
})

test('no hash does not call scrollIntoView', async () => {
  renderSettings('game')
  await screen.findByRole('heading', { level: 3, name: 'Game' })
  expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled()
})

test('going from #reimport to #get-scripts inside the page scrolls again', async () => {
  const { router } = renderSettings('game#reimport')
  await screen.findByRole('heading', { level: 3, name: 'Re-import' })
  const reimport = document.getElementById('reimport')
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1)
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[0]).toBe(reimport)

  await act(async () => {
    await router.navigate('/p/s/settings/game#get-scripts')
  })
  const getScripts = document.getElementById('get-scripts')
  expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(2)
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts[1]).toBe(getScripts)
})

test('an unknown section goes to game too', async () => {
  const { router } = renderSettings('nope')
  await screen.findByRole('heading', { level: 2, name: 'Game and raw scripts' })
  expect(router.state.location.pathname).toBe('/p/s/settings/game')
})

test('clicking a sub-navigation item opens its section', async () => {
  renderSettings('game')
  await userEvent.click(await screen.findByRole('link', { name: 'Style guide' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Style guide' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Style guide' })).toHaveAttribute('aria-current', 'page')
})

test('a section reads its data again each time it opens', async () => {
  renderSettings('text-box')
  const chars = await screen.findByLabelText('Characters per line')

  vi.spyOn(api, 'updateProject').mockResolvedValueOnce({ ...project(), chars_per_line: 48 })
  await userEvent.clear(chars)
  await userEvent.type(chars, '48')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved')

  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), chars_per_line: 48 })
  await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Style guide' })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('link', { name: 'Text box and parser' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Text box and parser' })).toBeInTheDocument()
  expect(await screen.findByLabelText('Characters per line')).toHaveValue(48)
  expect(api.getProject).toHaveBeenCalledTimes(3)
})

test('a failed load says so and the sub-navigation stays', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(500, null))
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])

  renderSettings('game')
  expect(await screen.findByText('Could not load the settings.')).toBeInTheDocument()
  expect(screen.getByRole('navigation', { name: 'Settings sections' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Game and raw scripts' })).toBeInTheDocument()
})

test('the host sees host and access, a LAN client sees why not', async () => {
  const { unmount } = renderSettings('access', { isHost: true })
  expect(await screen.findByRole('button', { name: 'Regenerate token' })).toBeInTheDocument()
  unmount()
  renderSettings('access', { isHost: false })
  expect(await screen.findByText(/access token can be changed only on the machine that runs the server/i)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Regenerate token' })).not.toBeInTheDocument()
})

test('the characters section shows the novel the project is linked to', async () => {
  renderSettings('characters', { isHost: false, vndbId: 'v36687' })
  expect(await screen.findByRole('link', { name: 'v36687' })).toHaveAttribute('href', 'https://vndb.org/v36687')
})

test('the characters section loads this project\'s characters, and a closing sentence says new terms apply only to later drafts', async () => {
  renderSettings('characters', { isHost: false })
  expect(await screen.findByRole('button', { name: 'New character' })).toBeInTheDocument()
  expect(api.getCharacters).toHaveBeenCalledWith('s')
  expect(
    screen.getByText(
      'Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again.',
    ),
  ).toBeInTheDocument()
})

test('the glossary section loads this project\'s terms', async () => {
  renderSettings('glossary', { isHost: false })
  expect(await screen.findByRole('button', { name: 'Add term' })).toBeInTheDocument()
  expect(api.getGlossary).toHaveBeenCalledWith('s')
  expect(screen.getByText(/^Characters and terms apply to chunks sent from now on\./)).toBeInTheDocument()
})

test('path inputs show their end after loading and blur while remaining editable', async () => {
  vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(500)
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), extracted_dir: 'D:/long/path/scripts' })
  renderSettings('game', { isHost: true })
  const folder = await screen.findByLabelText('Raw scripts folder') as HTMLInputElement
  expect(folder.scrollLeft).toBe(500)
  folder.scrollLeft = 0
  await userEvent.click(folder)
  await userEvent.type(folder, '/more')
  expect(folder.value).toBe('D:/long/path/scripts/more')
  await userEvent.tab()
  expect(folder.scrollLeft).toBe(500)
})

test('style guide uses the available viewport height with a minimum', async () => {
  renderSettings('style-guide')
  const box = await screen.findByRole('textbox', { name: 'Style guide' })
  expect(box).toHaveClass('min-h-[12rem]', 'h-[calc(100vh-16rem)]')
})

test('the host changes the game folders; a refusal shows the backend detail', async () => {
  renderSettings('game', { isHost: true })
  const upd = vi
    .spyOn(api, 'updateGame')
    .mockRejectedValueOnce(new api.ApiError(422, { detail: 'extracted folder not found: D:/x' }))
    .mockResolvedValueOnce({ ...project(), extracted_dir: 'D:/scripts', game_exe: 'game.exe' })
  await userEvent.type(await screen.findByLabelText('Raw scripts folder'), 'D:/x')
  await userEvent.click(screen.getByRole('button', { name: 'Save game' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('extracted folder not found: D:/x')
  await userEvent.clear(screen.getByLabelText('Raw scripts folder'))
  await userEvent.type(screen.getByLabelText('Raw scripts folder'), 'D:/scripts')
  await userEvent.type(screen.getByLabelText('Game exe'), 'game.exe')
  await userEvent.click(screen.getByRole('button', { name: 'Save game' }))
  expect(upd).toHaveBeenLastCalledWith('s', { game_path: 'C:/games/sample', extracted_dir: 'D:/scripts', game_exe: 'game.exe' })
  expect(await screen.findByRole('status')).toHaveTextContent('Saved. Import again below to read the raw scripts from the new folder.')
})

test('a LAN client sees why the game folders cannot be changed', async () => {
  renderSettings('game', { isHost: false })
  expect(await screen.findByText(/^The game folders can be changed only on the machine that runs the server\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save game' })).not.toBeInTheDocument()
  expect(screen.getAllByText(/Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here\./)).toHaveLength(2) // under the game folders and under Get the raw scripts
})

test('a LAN device with host actions on edits the game folders and gets the scripts', async () => {
  renderSettings('game', { isHost: false, hostActions: true, dump: running })
  expect(await screen.findByLabelText('Game folder')).toBeInTheDocument()
  expect(screen.getByLabelText('Raw scripts folder')).toBeInTheDocument()
  expect(screen.getByLabelText('Game exe')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save game' })).toBeEnabled()
  expect(await screen.findByRole('button', { name: 'Finish dump' })).toBeDisabled() // a dump started at the host
  expect(screen.getByText('Dump by playing works only on the machine that runs the server.')).toBeInTheDocument()
})

test('a LAN device with host actions on can let an agent extract; Dump by playing is disabled', async () => {
  renderSettings('game', { isHost: false, hostActions: true, dump: idle })
  expect(await screen.findByRole('button', { name: 'Let an agent extract' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Dump by playing' })).toBeDisabled()
  expect(screen.getByText('Dump by playing works only on the machine that runs the server.')).toBeInTheDocument()
})

test('the host can start a dump; a LAN client sees why not and has no buttons', async () => {
  const { unmount } = renderSettings('game', { isHost: true })
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeInTheDocument()
  unmount()
  renderSettings('game', { isHost: false })
  expect(await screen.findByText(/^Getting the raw scripts works only on the machine that runs the server\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
  expect(api.getDump).toHaveBeenCalledTimes(1)
})

test('a finished dump fills in the extracted folder, so saving the game does not clear it', async () => {
  renderSettings('game', { isHost: true, dump: running })
  await screen.findByLabelText('Raw scripts folder')
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), extracted_dir: 'D:/ws/s/dump' })
  vi.spyOn(api, 'finishDump').mockResolvedValue({
    dump: { moved: 0, copied: 5, deleted: 5 },
    import: { kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: true },
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  expect(await screen.findByDisplayValue('D:/ws/s/dump')).toHaveAccessibleName('Raw scripts folder')
})

test('the re-import runs from Settings', async () => {
  renderSettings('game', { isHost: false })
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue({ kept: 6, moved: 0, new: 1, orphaned: 0, needs_unencrypted_dll: false })
  await userEvent.click(await screen.findByRole('button', { name: 'Import raw scripts' }))
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(await screen.findByText(/Kept 6, moved 0, new 1, orphaned 0/)).toBeInTheDocument()
})

test('saving a region-shaping parser change says a re-import is needed', async () => {
  renderSettings('text-box', { isHost: false })
  const saved = { boundary_tags: ['p', 'cm'], skip_blocks: [['macro', 'endmacro']] }
  vi.spyOn(api, 'updateProject')
    .mockResolvedValueOnce({ ...project(), parser_config: saved })
    .mockResolvedValueOnce({ ...project(), parser_config: saved })
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const box = await screen.findByLabelText('Parser settings')
  await userEvent.clear(box)
  await userEvent.click(box)
  await userEvent.paste(JSON.stringify(saved))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    'Saved. Import again below to apply the new boundary tags and skip blocks.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await screen.findByRole('status')).toHaveTextContent(/^Saved$/)
})

test('invalid parser JSON is not sent', async () => {
  renderSettings('text-box', { isHost: false })
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const box = await screen.findByLabelText('Parser settings')
  expect(box).toHaveValue(JSON.stringify({ boundary_tags: ['p'] }, null, 2))
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  await userEvent.clear(box)
  await userEvent.type(box, 'not json')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(upd).not.toHaveBeenCalled()
  expect(screen.getByRole('alert')).toHaveTextContent(/not valid JSON/i)
})

test('valid parser JSON is sent as an object', async () => {
  renderSettings('text-box', { isHost: false })
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const box = await screen.findByLabelText('Parser settings')
  await userEvent.clear(box)
  await userEvent.click(box)
  await userEvent.paste('{"boundary_tags": ["p", "cm"]}')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(upd).toHaveBeenCalledWith('s', { parser_config: { boundary_tags: ['p', 'cm'] } })
})

test('the text box size is sent as whole numbers', async () => {
  renderSettings('text-box', { isHost: false })
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const chars = await screen.findByLabelText('Characters per line')
  await userEvent.clear(chars)
  await userEvent.type(chars, '48')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(upd).toHaveBeenCalledWith('s', { chars_per_line: 48, lines_per_box: 3 })
})

test('the style guide is saved', async () => {
  renderSettings('style-guide', { isHost: false })
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const box = await screen.findByRole('textbox', { name: 'Style guide' })
  await userEvent.type(box, ' Keep honorifics.')
  await userEvent.click(screen.getByRole('button', { name: 'Save style guide' }))
  expect(upd).toHaveBeenCalledWith('s', { style_guide: 'Be terse. Keep honorifics.' })
})

test('a blocked section selection stays on the current section', async () => {
  renderSettings('style-guide')
  await userEvent.type(await screen.findByRole('textbox', { name: 'Style guide' }), 'x')
  const select = screen.getByRole('combobox', { name: 'Settings section' })
  await userEvent.selectOptions(select, 'glossary')
  expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
  expect(select).toHaveValue('style-guide')
})

describe('unsaved edits', () => {
  const getField = (label: string) =>
    screen.queryByRole('textbox', { name: label }) ??
    screen.queryByRole('spinbutton', { name: label }) ??
    screen.queryByLabelText(label)

  const CASES = [
    {
      id: 'game',
      fieldLabel: 'Raw scripts folder',
      originalValue: '',
      typeText: 'D:/x',
      saveButton: 'Save game',
      leaveLink: 'Style guide',
      targetHeading: 'Style guide',
      returnLink: 'Game and raw scripts',
      returnHeading: 'Game and raw scripts',
      setupSave: () => vi.spyOn(api, 'updateGame').mockResolvedValue({ ...project(), extracted_dir: 'D:/x' }),
    },
    {
      id: 'text-box',
      fieldLabel: 'Characters per line',
      originalValue: '60',
      clearFirst: true,
      typeText: '48',
      saveButton: 'Save text box',
      leaveLink: 'Style guide',
      targetHeading: 'Style guide',
      returnLink: 'Text box and parser',
      returnHeading: 'Text box and parser',
      setupSave: () => vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), chars_per_line: 48 }),
    },
    {
      id: 'text-box',
      fieldLabel: 'Parser settings',
      originalValue: JSON.stringify({ boundary_tags: ['p'] }, null, 2),
      typeText: ' ',
      saveButton: 'Save parser',
      leaveLink: 'Style guide',
      targetHeading: 'Style guide',
      returnLink: 'Text box and parser',
      returnHeading: 'Text box and parser',
      setupSave: () => vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: { boundary_tags: ['p'] } }),
    },
    {
      id: 'style-guide',
      fieldLabel: 'Style guide',
      originalValue: 'Be terse.',
      typeText: 'x',
      saveButton: 'Save style guide',
      leaveLink: 'Game and raw scripts',
      targetHeading: 'Game and raw scripts',
      returnLink: 'Style guide',
      returnHeading: 'Style guide',
      setupSave: () => vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), style_guide: 'Be terse.x' }),
    },
    {
      id: 'glossary',
      fieldLabel: 'Term 1 English',
      originalValue: 'the academy',
      stub: () => vi.spyOn(api, 'getGlossary').mockResolvedValue([{ id: 1, source_term: '学園', target_term: 'the academy', category: 'location', notes: '' }]),
      typeText: 'x',
      saveButton: 'Save term 1',
      leaveLink: 'Style guide',
      targetHeading: 'Style guide',
      returnLink: 'Glossary 1',
      returnHeading: 'Glossary',
      setupSave: () => vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ id: 1, source_term: '学園', target_term: 'the academyx', category: 'location', notes: '' }),
    },
    {
      id: 'access',
      fieldLabel: 'Port',
      originalValue: '8765',
      clearFirst: true,
      typeText: '9000',
      saveButton: 'Save host settings',
      leaveLink: 'Style guide',
      targetHeading: 'Style guide',
      returnLink: 'Host and access',
      returnHeading: 'Host and access',
      setupSave: () => vi.spyOn(api, 'putHostSettings').mockResolvedValue({ ...settings.host, port: 9000 }),
    },
  ]

  test.each(CASES)('$id asks before leaving when dirty', async (c) => {
    c.stub?.()
    const { unmount } = renderSettings(c.id, { isHost: true })

    // clean, clicking the link goes straight there (no dialog)
    await userEvent.click(await screen.findByRole('link', { name: new RegExp(`^${c.leaveLink}`) }))
    expect(await screen.findByRole('heading', { level: 2, name: c.targetHeading })).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    unmount()

    c.stub?.()
    const rendered = renderSettings(c.id, { isHost: true })
    await screen.findByRole('heading', { level: 2, name: c.returnHeading })
    if (c.fieldLabel === 'Parser settings') await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
    await waitFor(() => expect(getField(c.fieldLabel)).not.toBeNull())
    const input = getField(c.fieldLabel)!
    if (c.clearFirst) await userEvent.clear(input)
    await userEvent.type(input, c.typeText)

    // dirty, clicking it shows the dialog and the route is unchanged
    await userEvent.click(screen.getByRole('link', { name: new RegExp(`^${c.leaveLink}`) }))
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
    expect(rendered.router.state.location.pathname).toBe(`/p/s/settings/${c.id}`)

    // Stay closes it and the typed text is still there
    await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(getField(c.fieldLabel)).toHaveDisplayValue(c.clearFirst ? c.typeText : `${c.originalValue}${c.typeText}`)

    // Discard goes to the section and, coming back, the saved value is shown, not the draft
    await userEvent.click(screen.getByRole('link', { name: new RegExp(`^${c.leaveLink}`) }))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(await screen.findByRole('heading', { level: 2, name: c.targetHeading })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: new RegExp(`^${c.returnLink}`) }))
    expect(await screen.findByRole('heading', { level: 2, name: c.returnHeading })).toBeInTheDocument()
    if (c.fieldLabel === 'Parser settings') await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
    await waitFor(() => expect(getField(c.fieldLabel)).not.toBeNull())
    expect(getField(c.fieldLabel)).toHaveDisplayValue(c.originalValue)

    // after a successful save (markSaved) the same click goes straight there
    const freshInput = getField(c.fieldLabel)!
    if (c.clearFirst) await userEvent.clear(freshInput)
    await userEvent.type(freshInput, c.typeText)
    c.setupSave()
    await userEvent.click(screen.getByRole('button', { name: c.saveButton }))
    expect(await screen.findByRole('status')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: new RegExp(`^${c.leaveLink}`) }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 2, name: c.targetHeading })).toBeInTheDocument()
  })

  test('two edited parts of one page both count', async () => {
    renderSettings('text-box', { isHost: true })
    const chars = await screen.findByLabelText('Characters per line')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
    const parser = screen.getByLabelText('Parser settings')

    vi.spyOn(api, 'updateProject')
      .mockResolvedValueOnce({ ...project(), chars_per_line: 48 })
      .mockResolvedValueOnce({ ...project(), parser_config: { boundary_tags: ['p'] } })

    await userEvent.clear(chars)
    await userEvent.type(chars, '48')
    await userEvent.type(parser, ' ')

    await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Saved')

    await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Stay' }))

    await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
    await waitFor(() => {
      const statuses = screen.getAllByRole('status')
      expect(statuses).toHaveLength(2)
      expect(statuses.every((s) => s.textContent === 'Saved')).toBe(true)
    })

    await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 2, name: 'Style guide' })).toBeInTheDocument()
  })

  test('a save the server refuses keeps the prompt', async () => {
    renderSettings('text-box', { isHost: true })
    const chars = await screen.findByLabelText('Characters per line')
    vi.spyOn(api, 'updateProject').mockRejectedValueOnce(new api.ApiError(422, { detail: 'bad chars' }))

    await userEvent.clear(chars)
    await userEvent.type(chars, '48')
    await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('bad chars')

    await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  })

  test('a glossary form draft prompts before navigation', async () => {
    vi.spyOn(api, 'getGlossary').mockResolvedValue([{ id: 1, source_term: '学園', target_term: 'academy', category: 'location', notes: '', kind: 'flexible', forms: [], note_count: 0 }])
    vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
    vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
    renderSettings('glossary', { isHost: true })
    await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
    await userEvent.type(screen.getByLabelText('New form'), 'draft')
    await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  })

  test('back asks too', async () => {
    const { router } = renderSettings('text-box', {
      isHost: true,
      entries: ['/p/s/triage', '/p/s/settings/text-box'],
      initialIndex: 1,
    })
    const chars = await screen.findByLabelText('Characters per line')
    await userEvent.clear(chars)
    await userEvent.type(chars, '48')

    await act(async () => {
      await router.navigate(-1)
    })
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  })

  test('a main-nav link asks too', async () => {
    const { router } = renderSettings('text-box', { isHost: true })
    const chars = await screen.findByLabelText('Characters per line')
    await userEvent.clear(chars)
    await userEvent.type(chars, '48')

    await act(async () => {
      await router.navigate('/p/s/pipeline')
    })
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  })

  test('a hash change inside the section is not held', async () => {
    const { router } = renderSettings('game', { isHost: true })
    const folder = await screen.findByLabelText('Raw scripts folder')
    await userEvent.type(folder, 'D:/x')

    await act(async () => {
      await router.navigate('/p/s/settings/game#reimport')
    })
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(router.state.location.hash).toBe('#reimport')
  })

  test('closing the tab warns only while dirty', async () => {
    renderSettings('text-box', { isHost: true })
    const chars = await screen.findByLabelText('Characters per line')

    const cleanEvent = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(cleanEvent)
    expect(cleanEvent.defaultPrevented).toBe(false)

    await userEvent.clear(chars)
    await userEvent.type(chars, '48')

    const dirtyEvent = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(dirtyEvent)
    expect(dirtyEvent.defaultPrevented).toBe(true)
  })

  test('leaving a clean page does not warn', async () => {
    renderSettings('text-box', { isHost: true })
    await screen.findByLabelText('Characters per line')

    await userEvent.click(screen.getByRole('link', { name: 'Style guide' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 2, name: 'Style guide' })).toBeInTheDocument()
  })
})

describe('Pipeline and runners', () => {
  test('the honorific box shows the project setting', async () => {
    vi.spyOn(api, 'getProject').mockResolvedValue({
      ...project(),
      stage_runners: { draft: 'local', fluency: 'local' },
      fluency_guard_standalone_honorifics: false,
    })
    renderSettings('pipeline')
    const box = await screen.findByLabelText('Protect standalone honorifics (Senpai, Sensei)')
    expect(box).not.toBeChecked()
    expect(box).toBeEnabled()
  })

  test('Used by Draft pill tracks current draft runner and moves on select or stays on failed save', async () => {
    const other = { name: 'other', type: 'api' as const, base_url: 'http://y/v1', model: 'm2', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false }
    vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), stage_runners: { draft: 'local' } })
    vi.spyOn(api, 'getSettings').mockResolvedValue({
      ...settings,
      runners: [settings.runners[0], other],
    })
    const upd = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), stage_runners: { draft: 'other' } })

    renderSettings('pipeline')
    const select = await screen.findByLabelText('Draft runner')
    const card1 = screen.getByRole('region', { name: 'Runner 1' })
    const card2 = screen.getByRole('region', { name: 'Runner 2' })
    // The pill sits inside the open row, so open a row before looking for it.
    await userEvent.click(within(card1).getByRole('button', { name: 'Edit' }))
    expect(within(card1).getByText('Used by Draft')).toBeInTheDocument()
    await userEvent.click(within(card2).getByRole('button', { name: 'Edit' }))
    expect(within(card2).queryByText('Used by Draft')).not.toBeInTheDocument()

    // Select other runner
    await userEvent.selectOptions(select, 'other')
    expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'other' } })
    expect(within(card2).getByText('Used by Draft')).toBeInTheDocument()
    await userEvent.click(within(card1).getByRole('button', { name: 'Edit' }))
    expect(within(card1).queryByText('Used by Draft')).not.toBeInTheDocument()

    // Failed save leaves it on other
    await userEvent.click(within(card2).getByRole('button', { name: 'Edit' }))
    upd.mockRejectedValue(new api.ApiError(422, { detail: 'nope' }))
    await userEvent.selectOptions(select, 'local')
    expect(await screen.findByRole('alert')).toHaveTextContent('nope')
    expect(within(card2).getByText('Used by Draft')).toBeInTheDocument()
  })
})



test('changing blank-line messages says to re-import', async () => {
  renderSettings('text-box', { isHost: false })
  const saved = { blank_line_ends_message: true }
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), parser_config: saved })
  await userEvent.click(await screen.findByRole('button', { name: 'Edit as JSON' }))
  const box = await screen.findByLabelText('Parser settings')
  await userEvent.clear(box)
  await userEvent.paste(JSON.stringify(saved))
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(await screen.findByRole('status')).toHaveTextContent('blank-line messages')
})
