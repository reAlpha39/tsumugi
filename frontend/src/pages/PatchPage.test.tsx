import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { ReactNode } from 'react'
import { AssistantContext, useAssistant } from '../components/assistant/assistantContext'
import { formatStarted } from '../components/logs/format'
import { EngineContext, HostActionsContext, IsHostContext } from '../context'
import * as api from '../services/api'
import { deferred } from '../test/deferred'
import { readiness } from '../test/factories'
import type { PatchBuild, PatchInstall, Readiness } from '../types'
import { PatchPage } from './PatchPage'
import { findToast, mountToaster, toastTone } from '../test/toast'

/** The assistant as the page sees it, with its count of changes to the project. */
function Assistant({ changes, children }: { changes: number; children: ReactNode }) {
  const outside = useAssistant()
  return <AssistantContext.Provider value={{ ...outside, changes }}>{children}</AssistantContext.Provider>
}

/** Returns what tells the page that the assistant changed the project. */
function renderPatch(isHost: boolean, hostActions = isHost, engine = 'kirikiri') {
  const tree = (changes: number) => (
    <Assistant changes={changes}>
      <IsHostContext.Provider value={isHost}>
        <HostActionsContext.Provider value={hostActions}>
          <EngineContext.Provider value={engine}>
            <MemoryRouter>
              <PatchPage slug="s" />
            </MemoryRouter>
          </EngineContext.Provider>
        </HostActionsContext.Provider>
      </IsHostContext.Provider>
    </Assistant>
  )
  let changes = 0
  const { rerender } = render(tree(changes))
  return () => act(async () => rerender(tree(++changes)))
}

const NOT_BUILT: Partial<PatchBuild> = { state: 'not_built', installable: false, built_at: null, file: null, errors_left_out: null }
const INSTALLED: Partial<PatchInstall> = { state: 'installed', name: 'patch.xp3', removable: true }
const STALE: Partial<PatchBuild> = { state: 'stale', changed_lines: 41 }

async function open(state: Readiness = readiness(), isHost = true, hostActions = isHost, engine = 'kirikiri') {
  const get = vi.spyOn(api, 'getReadiness').mockResolvedValue(state)
  const assistantChange = renderPatch(isHost, hostActions, engine)
  await screen.findByRole('heading', { name: 'Game' })
  return Object.assign(get, { assistantChange })
}

const button = (name: string) => screen.getByRole('button', { name })
const click = (name: string) => userEvent.click(button(name))
const buildCard = () => screen.getByRole('region', { name: /in English$/ })
const gameCard = () => screen.getByRole('region', { name: 'Game' })
const pill = (card: HTMLElement) => within(card).getAllByRole('status')[0]!
const row = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling
/** The filled buttons and button-like links: there is never more than one. */
const filled = () =>
  [...screen.queryAllByRole('button'), ...screen.queryAllByRole('link')]
    .filter((el) => el.classList.contains('bg-indigo-solid'))
    .map((el) => el.textContent)
const reject = (name: 'buildPatch' | 'installPatch' | 'uninstallPatch' | 'launchGame', status: number, body: unknown) =>
  vi.spyOn(api, name).mockRejectedValue(new api.ApiError(status, body))

test.each<[string, Partial<PatchBuild>, Partial<PatchInstall>, string, string, string]>([
  ['not built', NOT_BUILT, {}, 'Not built', 'Not installed', 'Build'],
  ['stale', STALE, INSTALLED, 'Out of date', 'Installed', 'Build'],
  ['current, not installed', {}, {}, 'Up to date', 'Not installed', 'Install'],
  ['current, older installed', {}, { ...INSTALLED, state: 'older' }, 'Up to date', 'Older build', 'Install'],
  ['current and installed', {}, INSTALLED, 'Up to date', 'Installed', 'Launch'],
])('%s: the pills and the one filled button', async (_, build, install, left, right, next) => {
  await open(readiness({ build, install }))
  expect(pill(buildCard())).toHaveTextContent(left)
  expect(pill(gameCard())).toHaveTextContent(right)
  expect(filled()).toEqual([next])
})

test('the counts are named and zero counts are left out', async () => {
  await open(readiness({ errors: 1 }))
  expect(screen.getByRole('heading', { name: '5 lines in English' })).toBeInTheDocument()
  const legend = within(buildCard()).getAllByRole('listitem').map((li) => li.textContent)
  expect(legend).toEqual(['Accepted3', 'Approved1', 'Edited1', 'QC errors1', 'Untranslated1'])
})

test('In Triage links to Triage', async () => {
  await open(readiness({ ships: { accepted: 3, triage: 1 } }))
  expect(screen.getByRole('link', { name: 'In Triage' })).toHaveAttribute('href', '/p/s/triage')
})

test('one line and thousands of lines are worded and grouped', async () => {
  await open(readiness({ ships: { english: 36365 } }))
  expect(screen.getByRole('heading', { name: '36,365 lines in English' })).toBeInTheDocument()
})

test('one line in English', async () => {
  await open(readiness({ ships: { english: 1 } }))
  expect(screen.getByRole('heading', { name: '1 line in English' })).toBeInTheDocument()
})

test.each([
  [0, ''],
  [1, ', 1 line changed since'],
  [41, ', 41 lines changed since'],
])('built row counts changed lines (%s)', async (changed_lines, suffix) => {
  const state = readiness({ build: { state: 'stale', changed_lines } })
  await open(state)
  expect(row('Built')?.textContent).toBe(`${formatStarted(state.build.built_at!)}${suffix}`)
  expect(row('File')).toHaveTextContent('C:/ws/s/build/patch.xp3')
})

test('a missing patch shows dashes', async () => {
  await open(readiness({ build: NOT_BUILT }))
  expect(row('Built')?.textContent).toBe('–')
  expect(row('File')?.textContent).toBe('–')
})

test.each([
  [3, '3 lines have QC errors and ship as the original Japanese.', '3 messages are drawn at a smaller font so the text fits the box.'],
  [1, '1 line has QC errors and ships as the original Japanese.', '1 message is drawn at a smaller font so the text fits the box.'],
])('the notes come from the build record (%s)', async (count, leftOut, lowered) => {
  await open(readiness({ build: { errors_left_out: count, font_lowered: count } }))
  expect(screen.getByText(leftOut)).toBeInTheDocument()
  expect(screen.getByText(lowered)).toBeInTheDocument()
})

test.each<[string, Partial<PatchBuild>]>([
  ['zero', { errors_left_out: 0, font_lowered: 0 }],
  ['unknown', { errors_left_out: null, font_lowered: null }],
  ['no patch', { ...NOT_BUILT, errors_left_out: 2, font_lowered: 2 }],
])('no build notes when %s', async (_, build) => {
  await open(readiness({ errors: 2, build }))
  expect(screen.queryByText(/ships? as the original/)).toBeNull()
  expect(screen.queryByText(/drawn at a smaller font/)).toBeNull()
})

test('Build shows the state the reply carries', async () => {
  const get = await open(readiness({ build: NOT_BUILT }))
  const build = vi.spyOn(api, 'buildPatch').mockResolvedValue({ patch: 'x', readiness: readiness() })
  mountToaster()
  await click('Build')
  expect(build).toHaveBeenCalledWith('s')
  await waitFor(() => expect(pill(buildCard())).toHaveTextContent('Up to date'))
  expect(await findToast()).toHaveTextContent('Patch built.')
  expect(filled()).toEqual(['Install'])
  expect(get).toHaveBeenCalledTimes(1)
})

test('a failed build that left no patch replaces the rows', async () => {
  const get = await open()
  get.mockResolvedValue(readiness({ build: NOT_BUILT }))
  reject('buildPatch', 424, { detail: 'Xp3Pack.exe not found' })
  await click('Build')
  expect(await within(buildCard()).findByRole('alert')).toHaveTextContent('Xp3Pack.exe not found')
  expect(pill(buildCard())).toHaveTextContent('Build failed')
  expect(screen.queryByText('Built', { selector: 'dt' })).toBeNull()
  expect(screen.queryByText('File', { selector: 'dt' })).toBeNull()
})

test('a busy project keeps the rows and Install', async () => {
  await open()
  reject('buildPatch', 409, { detail: 'the project is busy with an import' })
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('the project is busy with an import')
  expect(row('File')).toHaveTextContent('patch.xp3')
  expect(button('Install')).toBeEnabled()
  expect(filled()).toEqual(['Build again'])
})

test.each([
  ['kirikiri', 'Import again', 'reimport'],
  ['bgi', 'Extract again', 'get-scripts'],
  ['hibiki', 'Import again', 'get-scripts'],
])('a stale %s import offers the fix as the filled button', async (engine, label, anchor) => {
  await open(readiness(), true, true, engine)
  reject('buildPatch', 409, { detail: 'stale', file: 'scenario/first.ks' })
  await click('Build')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Settings changed since import')
  expect(alert).toHaveTextContent('Changed file: scenario/first.ks')
  expect(screen.getByRole('link', { name: label })).toHaveAttribute('href', `/p/s/settings/game#${anchor}`)
  expect(filled()).toEqual([label])
  expect(button('Build')).toBeInTheDocument()
})

test('nothing translated offers Pipeline', async () => {
  await open(readiness({ build: NOT_BUILT }))
  reject('buildPatch', 409, { detail: 'nothing_to_export' })
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('Nothing is translated yet')
  expect(screen.getByRole('link', { name: 'Open Pipeline' })).toHaveAttribute('href', '/p/s/pipeline')
  expect(filled()).toEqual(['Open Pipeline'])
})

test('a tool failure folds its output', async () => {
  await open()
  reject('buildPatch', 424, { detail: 'Xp3Pack.exe failed: Unhandled exception.' })
  await click('Build')
  const summary = await screen.findByText('Show output')
  expect(summary.closest('details')).not.toHaveAttribute('open')
  expect(screen.getByText('Unhandled exception.')).not.toBeVisible()
  expect(screen.getByText('Xp3Pack.exe failed')).toBeInTheDocument()
  expect(filled()).toEqual(['Build again'])
})

test('text Shift-JIS cannot store is listed with how many more', async () => {
  await open()
  reject('buildPatch', 422, { detail: 'x', lines: ['a.bgi:3', 'a.bgi:9'], total: 5 })
  await click('Build')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('5 lines hold text Shift-JIS cannot store')
  expect(within(alert).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['a.bgi:3', 'a.bgi:9', 'and 3 more'])
})

test('a failed install shows in the Game card and Build stays quiet', async () => {
  await open()
  reject('installPatch', 409, { detail: 'patch.xp3 in the game folder is not ours' })
  await click('Install')
  expect(await within(gameCard()).findByRole('alert')).toHaveTextContent('patch.xp3 in the game folder is not ours')
  expect(pill(gameCard())).toHaveTextContent('Install failed')
  expect(within(buildCard()).queryByRole('alert')).toBeNull()
  expect(button('Build')).not.toHaveClass('bg-indigo-solid')
})

test.each([
  ['Uninstall', 'uninstallPatch'],
  ['Launch', 'launchGame'],
] as const)('a failed %s keeps the Installed pill', async (name, call) => {
  await open(readiness({ install: INSTALLED }))
  reject(call, 422, { detail: 'the game is running' })
  await click(name)
  expect(await within(gameCard()).findByRole('alert')).toHaveTextContent('the game is running')
  expect(pill(gameCard())).toHaveTextContent('Installed')
})

test.each([
  ['Build', 'buildPatch', 'The build failed.'],
  ['Install', 'installPatch', 'The install failed.'],
  ['Uninstall', 'uninstallPatch', 'The uninstall failed.'],
  ['Launch', 'launchGame', 'The game did not start.'],
] as const)('a failed %s says so in a toast and keeps its reason in the card', async (name, call, said) => {
  mountToaster()
  await open(readiness({ install: name === 'Install' ? readiness().install : INSTALLED }))
  reject(call, 422, { detail: 'the game is running' })
  await click(name)
  expect(await findToast()).toHaveTextContent(said)
  expect(toastTone()).toBe('error')
  expect(within(name === 'Build' ? buildCard() : gameCard()).getByRole('alert')).toHaveTextContent('the game is running')
})

test('a server that stops answering keeps the last state and frees the buttons', async () => {
  const get = await open()
  get.mockRejectedValue(new TypeError('fetch failed'))
  vi.spyOn(api, 'buildPatch').mockRejectedValue(new TypeError('fetch failed'))
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the server.')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(row('File')).toHaveTextContent('patch.xp3')
  expect(button('Build again')).toBeEnabled()
  expect(button('Install')).toBeEnabled()
})

test('every button is off until the state is read again', async () => {
  const get = await open(readiness({ install: INSTALLED }))
  let answer: (state: Readiness) => void = () => {}
  get.mockReturnValue(new Promise((resolve) => (answer = resolve)))
  vi.spyOn(api, 'uninstallPatch').mockResolvedValue(undefined)
  await click('Uninstall')
  for (const name of ['Build', 'Install', 'Launch', 'Uninstall']) expect(button(name)).toBeDisabled()
  expect(filled()).toEqual(['Launch'])
  answer(readiness())
  await waitFor(() => expect(button('Install')).toBeEnabled())
  expect(pill(gameCard())).toHaveTextContent('Not installed')
  expect(screen.queryByRole('button', { name: 'Uninstall' })).toBeNull()
})

test('a new action clears the last error', async () => {
  await open(readiness({ install: INSTALLED }))
  reject('buildPatch', 424, { detail: 'broke' })
  vi.spyOn(api, 'launchGame').mockResolvedValue(undefined)
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('broke')
  await click('Launch')
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  expect(pill(buildCard())).toHaveTextContent('Up to date')
})

test('Uninstall shows only when something is installed', async () => {
  await open()
  expect(screen.queryByRole('button', { name: 'Uninstall' })).toBeNull()
  expect(row('Installed as')?.textContent).toBe('–')
})

test('a DLL alone can be uninstalled', async () => {
  await open(readiness({ install: { removable: true } }))
  expect(pill(gameCard())).toHaveTextContent('Not installed')
  expect(button('Uninstall')).toBeEnabled()
})

test('no executable: Launch is off, Not set links to Game settings, nothing is filled', async () => {
  await open(readiness({ install: { ...INSTALLED, exe: null } }))
  expect(button('Launch')).toBeDisabled()
  expect(button('Launch')).not.toHaveAttribute('title')
  expect(screen.getByRole('link', { name: 'Not set' })).toHaveAttribute('href', '/p/s/settings/game')
  expect(filled()).toEqual([])
})

test('a patch Install would refuse leaves Install off and unfilled', async () => {
  await open(readiness({ build: { installable: false } }))
  expect(button('Install')).toBeDisabled()
  expect(button('Install')).not.toHaveAttribute('title')
  expect(filled()).toEqual([])
})

test('the game rows show the folder, the file name, the engine and the install', async () => {
  await open(readiness({ install: { ...INSTALLED, exe: 'bin\\game.exe' } }))
  expect(row('Folder')).toHaveTextContent('C:/games/sample')
  expect(row('Executable')?.textContent).toBe('game.exe')
  expect(row('Engine')).toHaveTextContent('Kirikiri')
  expect(row('Installed as')).toHaveTextContent('patch.xp3')
})

test('LAN client cannot install but can build, and sees no Launch', async () => {
  await open(readiness({ install: INSTALLED }), false)
  expect(screen.queryByRole('button', { name: 'Launch' })).toBeNull()
  for (const name of ['Install', 'Uninstall']) {
    expect(button(name)).toBeDisabled()
    expect(button(name)).toHaveAttribute('title', 'host only')
  }
  expect(button('Build')).toBeEnabled()
  const notice = within(gameCard()).getByRole('note')
  expect(notice).toHaveTextContent(/^Install and uninstall work only on the machine that runs the server\./)
  expect(notice).toHaveTextContent('Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here.')
  expect(filled()).toEqual([])
})

test('a LAN client with host actions on can install and uninstall, sees no Launch and no text', async () => {
  await open(readiness({ install: INSTALLED }), false, true)
  expect(button('Install')).toBeEnabled()
  expect(button('Uninstall')).toBeEnabled()
  expect(screen.queryByRole('button', { name: 'Launch' })).toBeNull()
  expect(gameCard().querySelector('p')).toBeNull()
})

test('the host can install, uninstall and launch', async () => {
  await open(readiness({ install: INSTALLED }))
  const calls = (['installPatch', 'uninstallPatch', 'launchGame'] as const).map((name) =>
    vi.spyOn(api, name).mockResolvedValue({ name: 'patch.xp3' } as never),
  )
  mountToaster()
  for (const [name, said] of [['Install', 'Patch installed.'], ['Uninstall', 'Patch uninstalled.'], ['Launch', 'Game started.']]) {
    await waitFor(() => expect(button(name)).toBeEnabled())
    await click(name)
    expect(await screen.findByText(said)).toBeInTheDocument()
    expect(toastTone()).toBe('success')
  }
  for (const call of calls) expect(call).toHaveBeenCalledWith('s')
  expect(screen.queryByText(/work only on the machine that runs the server/)).toBeNull()
})

test.each(['bgi', 'artemis', 'siglus', 'advhd', 'kirikiri'])('a %s install, uninstall and launch add no text', async (engine) => {
  const get = await open(readiness(), true, true, engine)
  for (const name of ['installPatch', 'uninstallPatch', 'launchGame'] as const) vi.spyOn(api, name).mockResolvedValue({ name: 'patch.xp3' } as never)
  get.mockResolvedValue(readiness({ install: INSTALLED }))
  await click('Install')
  await waitFor(() => expect(pill(gameCard())).toHaveTextContent('Installed'))
  await click('Launch')
  await waitFor(() => expect(button('Launch')).toBeEnabled())
  expect(gameCard().querySelector('p')).toBeNull()
  get.mockResolvedValue(readiness())
  await click('Uninstall')
  await waitFor(() => expect(pill(gameCard())).toHaveTextContent('Not installed'))
  expect(gameCard().querySelector('p')).toBeNull()
})

test('QC errors card lists the lines', async () => {
  await open(readiness({ errors: 1, error_lines: [{ id: 41, file: 'scene_a.bgi', label: 'Encoding' }] }))
  const card = screen.getByRole('region', { name: 'QC errors' })
  expect(within(card).getByRole('link', { name: '#41' })).toHaveAttribute('href', '/p/s/lines?line=41')
  expect(within(card).getByRole('listitem')).toHaveTextContent('#41scene_a.bgiEncoding')
  expect(within(card).queryByText(/and \d+ more/)).toBeNull()
})

test('the QC errors card says how many more there are', async () => {
  const error_lines = Array.from({ length: 20 }, (_, i) => ({ id: i + 1, file: 'a.bgi', label: 'Encoding' }))
  await open(readiness({ errors: 25, error_lines, ships: { english: 6, accepted: 4 } }))
  expect(screen.getByText('and 5 more')).toBeInTheDocument()
})

test('no QC errors card without errors', async () => {
  await open()
  expect(screen.queryByRole('heading', { name: 'QC errors' })).toBeNull()
})

test('a project with no lines', async () => {
  const empty = { english: 0, accepted: 0, approved: 0, edited: 0, untranslated: 0 }
  await open({ ...readiness({ ships: empty, build: NOT_BUILT }), total: 0 })
  expect(screen.getByRole('heading', { name: '0 lines in English' })).toBeInTheDocument()
  expect(buildCard().innerHTML).not.toContain('NaN')
  expect(within(buildCard()).queryAllByRole('listitem')).toHaveLength(0)
  expect(filled()).toEqual(['Build'])
})

test('a readiness that cannot be loaded says so', async () => {
  vi.spyOn(api, 'getReadiness').mockRejectedValue(new Error('x'))
  renderPatch(true)
  expect(await screen.findByText('Could not load the patch readiness.')).toBeInTheDocument()
})

test('the page title is outside the cards', async () => {
  await open()
  expect(gameCard()).toHaveClass('rounded-card')
  expect(buildCard()).toHaveClass('rounded-card')
  expect(screen.getByRole('heading', { name: 'Patch', level: 2 }).closest('.rounded-card')).toBeNull()
})

test('an assistant build shows without a reload', async () => {
  const get = await open(readiness({ build: NOT_BUILT }))
  get.mockResolvedValue(readiness())
  await get.assistantChange()
  expect(pill(buildCard())).toHaveTextContent('Up to date')
  expect(button('Install')).toBeEnabled()
  expect(filled()).toEqual(['Install'])
})

test('a failed read after an assistant change keeps the state', async () => {
  const get = await open()
  get.mockRejectedValue(new TypeError('fetch failed'))
  await get.assistantChange()
  expect(get).toHaveBeenCalledTimes(2)
  expect(screen.queryByRole('alert')).toBeNull()
  expect(pill(buildCard())).toHaveTextContent('Up to date')
})

test('an assistant build clears a failed build', async () => {
  const get = await open(readiness({ build: STALE }))
  reject('buildPatch', 424, { detail: 'broke' })
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('broke')
  get.mockResolvedValue(readiness({ build: { built_at: '2026-12-24T11:00:00Z' } }))
  await get.assistantChange()
  expect(screen.queryByRole('alert')).toBeNull()
  expect(pill(buildCard())).toHaveTextContent('Up to date')
})

test("an assistant edit keeps the failed build's lines", async () => {
  const get = await open()
  reject('buildPatch', 422, { detail: 'x', lines: ['a.bgi:3'], total: 1 })
  await click('Build')
  expect(await screen.findByRole('alert')).toHaveTextContent('a.bgi:3')
  get.mockResolvedValue(readiness({ build: STALE }))
  await get.assistantChange()
  expect(get).toHaveBeenCalledTimes(3)
  expect(screen.getByRole('alert')).toHaveTextContent('a.bgi:3')
})

test('an older read never replaces a newer one', async () => {
  const get = await open(readiness({ build: NOT_BUILT }))
  const older = deferred<Readiness>()
  const newer = deferred<Readiness>()
  get.mockReturnValueOnce(older.promise).mockReturnValueOnce(newer.promise)
  await get.assistantChange()
  await get.assistantChange()
  await act(async () => newer.resolve(readiness()))
  await act(async () => older.resolve(readiness({ build: STALE })))
  expect(pill(buildCard())).toHaveTextContent('Up to date')
})
