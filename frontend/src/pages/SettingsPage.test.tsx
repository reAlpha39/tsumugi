import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import { SettingsPage } from './SettingsPage'

const settings = {
  runners: [{ name: 'local', type: 'api' as const, base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }],
  host: { bind_host: '0.0.0.0', port: 8765, workspace_root: 'C:/ws', locale_emulator_path: null, agy_path: null, user_tools_dir: null },
}

const idle = { running: false, started_at: null, scripts_seen: 0 }
const running = { running: true, started_at: '2026-10-22T14:05:00+00:00', scripts_seen: 3 }

function renderSettings(isHost: boolean, dump = idle, vndbId: string | null = null) {
  vi.spyOn(api, 'getDump').mockResolvedValue(dump)
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null })
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), vndb_id: vndbId, parser_config: { boundary_tags: ['p'] }, style_guide: 'Be terse.' })
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
  vi.spyOn(api, 'getGlossary').mockResolvedValue([])
  return render(
    <IsHostContext.Provider value={isHost}>
      <SettingsPage slug="s" />
    </IsHostContext.Provider>,
  )
}

test('the host sees host and access, a LAN client sees why not', async () => {
  const { unmount } = renderSettings(true)
  expect(await screen.findByRole('button', { name: 'Regenerate token' })).toBeInTheDocument()
  unmount()
  renderSettings(false)
  expect(await screen.findByText(/access token can be changed only on the machine that runs the server/i)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Regenerate token' })).not.toBeInTheDocument()
})

test('the sections come in order', async () => {
  renderSettings(true)
  await screen.findByLabelText('Draft runner')
  const names = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  expect(names).toEqual(['Pipeline', 'Runners', 'Characters', 'Glossary', 'Text box', 'Style guide', 'Game', 'Parser', 'Re-import', 'Get the scripts', 'Host and access'])
})

test('the characters section shows the novel the project is linked to', async () => {
  renderSettings(false, idle, 'v36687')
  expect(await screen.findByRole('link', { name: 'v36687' })).toHaveAttribute('href', 'https://vndb.org/v36687')
})

test('the characters section loads this project\'s characters, and a closing sentence says new terms apply only to later drafts', async () => {
  renderSettings(false)
  expect(await screen.findByRole('button', { name: 'Add character' })).toBeInTheDocument()
  expect(api.getCharacters).toHaveBeenCalledWith('s')
  const note = screen.getByText(
    'Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again.',
  )
  expect(note.tagName).toBe('P')
  const headings = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
  expect(headings.indexOf('Characters')).toBe(2)
  expect(screen.getByRole('heading', { name: 'Characters' }).compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Text box' }).compareDocumentPosition(note) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy()
})

test('the glossary section loads this project\'s terms between the characters and the closing sentence', async () => {
  renderSettings(false)
  expect(await screen.findByRole('button', { name: 'Add term' })).toBeInTheDocument()
  expect(api.getGlossary).toHaveBeenCalledWith('s')
  const glossary = screen.getByRole('heading', { name: 'Glossary' })
  const note = screen.getByText(/^Characters and terms apply to chunks sent from now on\./)
  expect(screen.getByRole('heading', { name: 'Characters' }).compareDocumentPosition(glossary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(glossary.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('the host changes the game folders; a refusal shows the backend detail', async () => {
  renderSettings(true)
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
  renderSettings(false)
  expect(await screen.findByText('The game folders can be changed only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save game' })).not.toBeInTheDocument()
})

test('the host can start a dump; a LAN client sees why not and has no buttons', async () => {
  const { unmount } = renderSettings(true)
  expect(await screen.findByRole('button', { name: 'Dump by playing' })).toBeInTheDocument()
  unmount()
  renderSettings(false)
  expect(await screen.findByText('Getting the scripts works only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Dump by playing' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Finish dump' })).not.toBeInTheDocument()
  expect(api.getDump).toHaveBeenCalledTimes(1) // the host's only
})

test('a finished dump fills in the extracted folder, so saving the game does not clear it', async () => {
  renderSettings(true, running)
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
  renderSettings(false)
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue({ kept: 6, moved: 0, new: 1, orphaned: 0, needs_unencrypted_dll: false })
  await userEvent.click(await screen.findByRole('button', { name: 'Import scripts' }))
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(await screen.findByText(/Kept 6, moved 0, new 1, orphaned 0/)).toBeInTheDocument()
})

test('saving a region-shaping parser change says a re-import is needed', async () => {
  renderSettings(false)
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
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' })) // nothing changed this time
  expect(await screen.findByRole('status')).toHaveTextContent(/^Saved$/)
})

test('a failed load says so', async () => {
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(500, null))
  vi.spyOn(api, 'getSettings').mockResolvedValue(settings)
  render(<SettingsPage slug="s" />)
  expect(await screen.findByText('Could not load the settings.')).toBeInTheDocument()
})

test('invalid parser JSON is not sent', async () => {
  renderSettings(false)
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
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const box = await screen.findByLabelText('Parser settings')
  await userEvent.clear(box)
  await userEvent.click(box)
  await userEvent.paste('{"boundary_tags": ["p", "cm"]}')
  await userEvent.click(screen.getByRole('button', { name: 'Save parser' }))
  expect(upd).toHaveBeenCalledWith('s', { parser_config: { boundary_tags: ['p', 'cm'] } })
})

test('the text box size is sent as whole numbers', async () => {
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const chars = await screen.findByLabelText('Characters per line')
  await userEvent.clear(chars)
  await userEvent.type(chars, '48')
  await userEvent.click(screen.getByRole('button', { name: 'Save text box' }))
  expect(upd).toHaveBeenCalledWith('s', { chars_per_line: 48, lines_per_box: 3 })
})

test('the style guide is saved', async () => {
  renderSettings(false)
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project())
  const box = await screen.findByLabelText('Style guide')
  await userEvent.type(box, ' Keep honorifics.')
  await userEvent.click(screen.getByRole('button', { name: 'Save style guide' }))
  expect(upd).toHaveBeenCalledWith('s', { style_guide: 'Be terse. Keep honorifics.' })
})
