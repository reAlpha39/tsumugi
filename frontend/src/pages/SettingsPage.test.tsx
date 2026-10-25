import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { renderWithDataRouter } from '../test/dataRouter'
import { settingsRoute } from './settings/settingsRoute'
import type { SectionId } from '../components/settings/sections'

const settings = {
  runners: [{ name: 'local', type: 'api' as const, base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }],
  host: { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null, agy_path: null, user_tools_dir: null },
}

const idle = { running: false, started_at: null, scripts_seen: 0 }
const running = { running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen: 3 }

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn()
  vi.spyOn(api, 'getDump').mockResolvedValue(idle)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
})

afterEach(() => {
  // @ts-expect-error jsdom has no scrollIntoView
  delete Element.prototype.scrollIntoView
})

function renderSettings(
  path = 'game',
  { isHost = false, dump, vndbId = null }: { isHost?: boolean; dump?: typeof idle; vndbId?: string | null } = {},
) {
  if (dump) vi.spyOn(api, 'getDump').mockResolvedValue(dump)
  if (vndbId !== null) {
    vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), vndb_id: vndbId, parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  }

  const entry = path.startsWith('#') || path === '' ? `/p/s/settings${path}` : `/p/s/settings/${path}`
  return renderWithDataRouter(
    <IsHostContext.Provider value={isHost}>
      <Routes>
        <Route path="/p/:slug">{settingsRoute}</Route>
      </Routes>
    </IsHostContext.Provider>,
    entry,
  )
}

test('the sub-navigation lists the groups and sections in order', async () => {
  renderSettings('game')
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' })

  const groupNames = ['Project', 'Translation', 'Assistance', 'Access']
  for (const name of groupNames) {
    expect(within(nav).getByText(name)).toBeInTheDocument()
  }

  const linkNames = within(nav).getAllByRole('link').map((link) => link.textContent)
  expect(linkNames).toEqual([
    'Game and scripts',
    'Text box and parser',
    'Pipeline and runners',
    'Style guide',
    'Characters 0',
    'Glossary 0',
    'Speaker names',
    'Host and access',
  ])
})

const SECTIONS: [id: SectionId, title: string][] = [
  ['game', 'Game and scripts'],
  ['text-box', 'Text box and parser'],
  ['pipeline', 'Pipeline and runners'],
  ['style-guide', 'Style guide'],
  ['characters', 'Characters'],
  ['glossary', 'Glossary'],
  ['speakers', 'Speaker names'],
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
  expect(screen.getByRole('heading', { level: 2, name: 'Game and scripts' })).toBeInTheDocument()
})

test('/settings redirects to game and keeps the hash', async () => {
  const { router } = renderSettings('#reimport')
  await screen.findByRole('heading', { level: 2, name: 'Game and scripts' })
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
  await screen.findByRole('heading', { level: 3, name: 'Get the scripts' })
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
  await screen.findByRole('heading', { level: 2, name: 'Game and scripts' })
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
  expect(screen.getByRole('link', { name: 'Game and scripts' })).toBeInTheDocument()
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
  expect(await screen.findByRole('button', { name: 'Add character' })).toBeInTheDocument()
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

test('the host changes the game folders; a refusal shows the backend detail', async () => {
  renderSettings('game', { isHost: true })
  const upd = vi
    .spyOn(api, 'updateGame')
    .mockRejectedValueOnce(new api.ApiError(422, { detail: 'extracted folder not found: D:/x' }))
    .mockResolvedValueOnce({ ...project(), extracted_dir: 'D:/scripts', game_exe: 'game.exe' })
  await userEvent.type(await screen.findByLabelText('Extracted scripts folder'), 'D:/x')
  await userEvent.click(screen.getByRole('button', { name: 'Save game' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('extracted folder not found: D:/x')
  await userEvent.clear(screen.getByLabelText('Extracted scripts folder'))
  await userEvent.type(screen.getByLabelText('Extracted scripts folder'), 'D:/scripts')
  await userEvent.type(screen.getByLabelText('Game exe'), 'game.exe')
  await userEvent.click(screen.getByRole('button', { name: 'Save game' }))
  expect(upd).toHaveBeenLastCalledWith('s', { game_path: 'C:/games/sample', extracted_dir: 'D:/scripts', game_exe: 'game.exe' })
  expect(await screen.findByRole('status')).toHaveTextContent('Saved. Import again below to read the scripts from the new folder.')
})

test('a LAN client sees why the game folders cannot be changed', async () => {
  renderSettings('game', { isHost: false })
  expect(await screen.findByText('The game folders can be changed only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save game' })).not.toBeInTheDocument()
})

test('the host can start a dump; a LAN client sees why not and has no buttons', async () => {
  const { unmount } = renderSettings('game', { isHost: true })
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeInTheDocument()
  unmount()
  renderSettings('game', { isHost: false })
  expect(await screen.findByText('Getting the scripts works only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
  expect(api.getDump).toHaveBeenCalledTimes(1)
})

test('a finished dump fills in the extracted folder, so saving the game does not clear it', async () => {
  renderSettings('game', { isHost: true, dump: running })
  await screen.findByLabelText('Extracted scripts folder')
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), extracted_dir: 'D:/ws/s/dump' })
  vi.spyOn(api, 'finishDump').mockResolvedValue({
    dump: { moved: 0, copied: 5, deleted: 5 },
    import: { kept: 0, moved: 0, new: 5, orphaned: 0, needs_unencrypted_dll: true },
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Finish dump' }))
  expect(await screen.findByDisplayValue('D:/ws/s/dump')).toHaveAccessibleName('Extracted scripts folder')
})

test('the re-import runs from Settings', async () => {
  renderSettings('game', { isHost: false })
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue({ kept: 6, moved: 0, new: 1, orphaned: 0, needs_unencrypted_dll: false })
  await userEvent.click(await screen.findByRole('button', { name: 'Import scripts' }))
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(await screen.findByText(/Kept 6, moved 0, new 1, orphaned 0/)).toBeInTheDocument()
})

test('saving a region-shaping parser change says a re-import is needed', async () => {
  renderSettings('text-box', { isHost: false })
  const saved = { boundary_tags: ['p', 'cm'], skip_blocks: [['macro', 'endmacro']] }
  vi.spyOn(api, 'updateProject')
    .mockResolvedValueOnce({ ...project(), parser_config: saved })
    .mockResolvedValueOnce({ ...project(), parser_config: saved })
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
