import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { EngineContext, HostActionsContext, IsHostContext } from '../context'
import * as api from '../services/api'
import type { Readiness } from '../types'
import { PatchPage } from './PatchPage'

const readiness = { total: 7, translated: 6, accepted: 4, reviewed: 1, approved: 1, needs_you: 1, errors: 1, warnings: 0, error_lines: [] }

function renderPatch(isHost: boolean, hostActions = isHost, engine = 'kirikiri') {
  return render(
    <IsHostContext.Provider value={isHost}>
      <HostActionsContext.Provider value={hostActions}>
        <EngineContext.Provider value={engine}>
          <MemoryRouter>
            <PatchPage slug="s" />
          </MemoryRouter>
        </EngineContext.Provider>
      </HostActionsContext.Provider>
    </IsHostContext.Provider>,
  )
}

test('LAN client cannot install or launch but can build', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue({ total: 7, translated: 6, accepted: 4, reviewed: 1, approved: 1, needs_you: 1, errors: 1, warnings: 0, error_lines: [] })
  renderPatch(false)
  expect(await screen.findByText(/4 accepted by the pipeline/)).toBeInTheDocument()
  expect(screen.getByText(/1 still in triage/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Install' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Uninstall' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Launch' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Build' })).toBeEnabled()
  expect(screen.getByText(/^Install, uninstall and launch work only on the machine that runs the server\./)).toBeInTheDocument()
  expect(screen.getByText(/Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here\./)).toBeInTheDocument()
})

test('a LAN client with host actions on can install and uninstall but not launch', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  renderPatch(false, true)
  expect(await screen.findByRole('button', { name: 'Install' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Uninstall' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Launch' })).toBeDisabled()
  expect(screen.getByText('Launch works only on the machine that runs the server.')).toBeInTheDocument()
  expect(screen.queryByText(/Turn on Allow host actions/)).toBeNull()
})

test('the host can install, uninstall and launch', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  renderPatch(true)
  expect(await screen.findByRole('button', { name: 'Install' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Uninstall' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Launch' })).toBeEnabled()
  expect(screen.queryByText(/work only on the machine that runs the server/)).toBeNull()
})

test('the shares list the untranslated lines and what ships for the others', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  renderPatch(false)
  expect(await screen.findByText(/1 approved by you/)).toBeInTheDocument()
  expect(screen.getByText('1 edited by you')).toBeInTheDocument() // human edits are counted, so the shares add up
  expect(screen.getByText(/1 error\. They ship as the original Japanese/)).toBeInTheDocument()
  expect(screen.getByText(/1 untranslated/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Triage' })).toHaveAttribute('href', '/p/s/triage')
})

test('a built patch shows its path and the fresh counts', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  const build = vi
    .spyOn(api, 'buildPatch')
    .mockResolvedValue({ patch: 'C:/ws/s/build/patch.xp3', readiness: { ...readiness, accepted: 5, needs_you: 0 } })
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(build).toHaveBeenCalledWith('s')
  expect(await screen.findByText('C:/ws/s/build/patch.xp3')).toBeInTheDocument()
  expect(screen.getByText(/5 accepted by the pipeline/)).toBeInTheDocument()
})

test.each([
  [409, { detail: 'stale', file: 'scenario/first.ks' }, /import again first.*scenario\/first\.ks/],
  [409, { detail: 'nothing_to_export' }, /nothing is translated yet/i],
  [409, { detail: 'the project is busy with an import' }, /the project is busy with an import/],
  [422, { detail: '2 lines hold text Shift-JIS cannot store: scene_a.bgi:3, scene_a.bgi:9' }, /scene_a\.bgi:3/],
  [424, { detail: 'Xp3Pack.exe not found' }, /Xp3Pack\.exe not found/],
  [422, { detail: 'Permission denied' }, /Permission denied/],
])('a failed build says why (%s %j)', async (status, body, message) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockRejectedValue(new api.ApiError(status, body))
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
})

test.each(['bgi', 'yuris'])('a stale %s build links to Extract with bundled tools in Settings', async (engine) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockRejectedValue(new api.ApiError(409, { detail: 'stale', file: 'data01000.arc' }))
  renderPatch(false, false, engine)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByRole('link', { name: 'Extract again' })).toHaveAttribute('href', '/p/s/settings/game#get-scripts')
})

test.each(['hibiki', 'catsystem2'])('a stale %s build links to Import again in Settings', async (engine) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockRejectedValue(new api.ApiError(409, { detail: 'stale', file: 'data01000.arc' }))
  renderPatch(false, false, engine)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Settings changed since import: import again first.')
  expect(screen.getByRole('link', { name: 'Import again' })).toHaveAttribute('href', '/p/s/settings/game#get-scripts')
})

test('a stale build links to the re-import in Settings', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockRejectedValue(new api.ApiError(409, { detail: 'stale', file: 'scenario/first.ks' }))
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByRole('link', { name: 'Import again' })).toHaveAttribute('href', '/p/s/settings/game#reimport')
})

test('a launch without a game exe links to the game settings', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'launchGame').mockRejectedValue(new api.ApiError(422, { detail: 'set the game executable first' }))
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Launch' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Set the game executable first.')
  expect(screen.getByRole('link', { name: 'Game settings' })).toHaveAttribute('href', '/p/s/settings/game')
})

test('the host installs, and an install conflict shows the backend text', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  const install = vi.spyOn(api, 'installPatch').mockResolvedValueOnce({ name: 'patch2.xp3' })
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(install).toHaveBeenCalledWith('s')
  expect(await screen.findByText(/patch2\.xp3/)).toBeInTheDocument()
  install.mockRejectedValue(new api.ApiError(409, { detail: 'patch.xp3 in the game folder is not ours' }))
  await userEvent.click(screen.getByRole('button', { name: 'Install' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('patch.xp3 in the game folder is not ours')
})

test('the host uninstalls and launches', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  const uninstall = vi.spyOn(api, 'uninstallPatch').mockResolvedValue(undefined)
  const launch = vi.spyOn(api, 'launchGame').mockResolvedValue(undefined)
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Uninstall' }))
  expect(uninstall).toHaveBeenCalledWith('s')
  await userEvent.click(screen.getByRole('button', { name: 'Launch' }))
  expect(launch).toHaveBeenCalledWith('s')
})

test('a LAN client is told why the host actions are unavailable', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  renderPatch(false)
  expect(await screen.findByText(/only on the machine that runs the server/i)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Install' })).toHaveAttribute('title', 'host only')
})

test('a bgi install says the loose scripts must be checked in the game', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: '7 files' })
  renderPatch(true, true, 'bgi')
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as 7 files')).toBeInTheDocument()
  expect(
    screen.getByText('The patch is installed as loose script files. Check in the game that the translated text shows.'),
  ).toBeInTheDocument()
})

test('an artemis install says the loose scripts must be checked in the game', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: '12 files' })
  renderPatch(true, true, 'artemis')
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as 12 files')).toBeInTheDocument()
  expect(
    screen.getByText('The patch is installed as loose script files. Check in the game that the translated text shows.'),
  ).toBeInTheDocument()
})

test('a siglus install says Scene.pck was replaced and where the original is', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: 'Scene.pck' })
  renderPatch(true, true, 'siglus')
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as Scene.pck')).toBeInTheDocument()
  expect(
    screen.getByText(
      "The game's Scene.pck was replaced. The original is kept beside it as Scene.pck.tsumugi-orig; Uninstall puts it back.",
    ),
  ).toBeInTheDocument()
})

test('an advhd install says the script archives were replaced and the originals kept', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: 'advhd' })
  renderPatch(true, true, 'advhd')
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as advhd')).toBeInTheDocument()
  expect(
    screen.getByText(
      "The game's script archives were replaced. Each original is kept beside it as <name>.tsumugi-orig; Uninstall puts them back.",
    ),
  ).toBeInTheDocument()
})

test('a kirikiri install says nothing about loose scripts', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: 'patch.xp3' })
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as patch.xp3')).toBeInTheDocument()
  expect(screen.queryByText(/loose script files/)).toBeNull()
})

test('sections are wrapped in cards and page heading is outside cards', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  renderPatch(false)
  const buildSection = await screen.findByRole('region', { name: 'Build and install' })
  expect(buildSection).toHaveClass('rounded-card')
  const heading = screen.getByRole('heading', { name: 'Patch', level: 2 })
  expect(heading.closest('.rounded-card')).toBeNull()
})

const withErrors = (errors: number, error_lines: Readiness['error_lines'] = []) => ({ ...readiness, errors, error_lines })

test('lists the lines that ship as Japanese', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(
    withErrors(2, [
      { id: 41, file: 'scene_a.bgi', label: 'Encoding' },
      { id: 57, file: 'scene_b.bgi', label: 'Encoding' },
    ]),
  )
  renderPatch(false)
  const first = await screen.findByRole('link', { name: '#41' })
  expect(first).toHaveAttribute('href', '/p/s/lines?line=41')
  expect(screen.getByRole('link', { name: '#57' })).toHaveAttribute('href', '/p/s/lines?line=57')
  expect(first.closest('li')).toHaveTextContent('#41 scene_a.bgi · Encoding')
  expect(screen.getByText('2 errors. They ship as the original Japanese.')).toBeInTheDocument()
  expect(screen.queryByText(/and \d+ more/)).toBeNull()
})

test('says how many more there are', async () => {
  const lines = Array.from({ length: 20 }, (_, i) => ({ id: i + 1, file: 'a.bgi', label: 'Encoding' }))
  vi.spyOn(api, 'getReadiness').mockResolvedValue(withErrors(25, lines))
  renderPatch(false)
  expect(await screen.findByText('and 5 more')).toBeInTheDocument()
})

test.each([
  [3, '3 lines have QC errors and ship as the original Japanese.'],
  [1, '1 line has QC errors and ships as the original Japanese.'],
])('the build outcome notes lines left out (%s)', async (errors, note) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockResolvedValue({ patch: 'C:/ws/s/build/patch.xp3', readiness: withErrors(errors) })
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByText(note)).toBeInTheDocument()
})

test('the build outcome has no note without errors', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockResolvedValue({ patch: 'C:/ws/s/build/patch.xp3', readiness: withErrors(0) })
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByText('C:/ws/s/build/patch.xp3')).toBeInTheDocument()
  expect(screen.queryByText(/QC errors and ships?/)).toBeNull()
})

test.each([
  [3, '3 messages are drawn at a smaller font so the text fits the box.'],
  [1, '1 message is drawn at a smaller font so the text fits the box.'],
])('the build outcome notes messages drawn at a smaller font (%s)', async (lowered, note) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockResolvedValue({ patch: 'C:/ws/s/build/patch.xp3', readiness: withErrors(0), font_lowered: lowered })
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByText(note)).toBeInTheDocument()
})

test.each([[0], [undefined]])('the build outcome has no font note for %s', async (lowered) => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(readiness)
  vi.spyOn(api, 'buildPatch').mockResolvedValue({ patch: 'C:/ws/s/build/patch.xp3', readiness: withErrors(0), font_lowered: lowered })
  renderPatch(false)
  await userEvent.click(await screen.findByRole('button', { name: 'Build' }))
  expect(await screen.findByText('C:/ws/s/build/patch.xp3')).toBeInTheDocument()
  expect(screen.queryByText(/drawn at a smaller font/)).toBeNull()
})

test('the install note follows the install reply', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(withErrors(0))
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: 'patch.xp3', errors_left_out: 2 })
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('2 lines have QC errors and ship as the original Japanese.')).toBeInTheDocument()
})

test('an install reply without a count shows no note, whatever the page says', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue(withErrors(4))
  vi.spyOn(api, 'installPatch').mockResolvedValue({ name: 'patch.xp3' })
  renderPatch(true)
  await userEvent.click(await screen.findByRole('button', { name: 'Install' }))
  expect(await screen.findByText('Installed as patch.xp3')).toBeInTheDocument()
  expect(screen.queryByText(/QC errors and ships?/)).toBeNull()
})
