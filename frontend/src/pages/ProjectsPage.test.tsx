import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { onTestFinished, beforeEach } from 'vitest'
import { MemoryRouter } from 'react-router'
import { HostActionsContext, IsHostContext } from '../context'
import * as api from '../services/api'
import { project } from '../test/factories'
import type { ProjectOut } from '../types'
import { ProjectsPage } from './ProjectsPage'
import { findToast, mountToaster } from '../test/toast'

function mount(list: ProjectOut[], { url = '/', host = true }: { url?: string; host?: boolean } = {}) {
  vi.spyOn(api, 'listProjects').mockResolvedValue(list)
  return render(
    <MemoryRouter initialEntries={[url]}>
      <HostActionsContext.Provider value={host}>
        <ProjectsPage />
      </HostActionsContext.Provider>
    </MemoryRouter>,
  )
}

async function openDelete(user: ReturnType<typeof userEvent.setup>, title = 'Sample') {
  await user.click(await screen.findByRole('button', { name: `More for ${title}` }))
  await user.click(screen.getByRole('menuitem', { name: 'Delete project…' }))
}

const named = (id: string, title: string, extra: Partial<ProjectOut> = {}, progress = {}): ProjectOut => ({
  ...project({ total: 100, translated: 10, accepted: 10, ...progress }),
  id,
  title,
  ...extra,
})

/** The search, the filters and the table heads stand before the list lands; a row's menu does not. */
const listLanded = () => screen.findAllByRole('button', { name: /^More for / })

const rowTitles = () =>
  within(screen.getAllByRole('table')[0])
    .getAllByRole('link')
    .filter((a) => a.getAttribute('href')?.endsWith('/overview'))
    .map((a) => a.textContent)

test('confirms permanent deletion, allows cancel, and removes the project after success', async () => {
  const user = userEvent.setup()
  const remove = vi.spyOn(api, 'deleteProject').mockResolvedValue(undefined)
  mount([project()])
  await openDelete(user)
  expect(screen.getByRole('alertdialog')).toHaveTextContent(/permanently delete/i)
  expect(screen.getByRole('alertdialog')).toHaveTextContent(/installed patch/i)
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(remove).not.toHaveBeenCalled()
  await openDelete(user)
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(remove).toHaveBeenCalledWith('s')
  expect(await screen.findByText(/No projects yet/)).toBeInTheDocument()
  expect(await findToast()).toHaveTextContent('Project deleted.')
})

test('keeps the project and shows an error when deletion fails', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'deleteProject').mockRejectedValue(new api.ApiError(409, { detail: 'a job is still running' }))
  mount([project()])
  await openDelete(user)
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(await screen.findByText('a job is still running')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Sample' })).toBeInTheDocument()
})

test('requires host action access and keeps keyboard focus in the confirmation', async () => {
  const user = userEvent.setup()
  const view = mount([project()], { host: false })
  await user.click(await screen.findByRole('button', { name: 'More for Sample' }))
  expect(screen.getByRole('menuitem', { name: 'Delete project…' })).toBeDisabled()
  expect(screen.getByText(/Allow host actions from the LAN/)).toBeInTheDocument()
  view.unmount()
  mount([project()])
  await openDelete(user)
  expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
  await user.tab({ shift: true })
  expect(screen.getByRole('button', { name: 'Delete project' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(screen.getByRole('button', { name: 'More for Sample' })).toHaveFocus()
})

test('keeps focus inside while deletion is pending', async () => {
  const user = userEvent.setup()
  let finish!: () => void
  vi.spyOn(api, 'deleteProject').mockReturnValue(new Promise<void>((resolve) => { finish = resolve }))
  mount([project()])
  await openDelete(user)
  await user.click(screen.getByRole('button', { name: 'Delete project' }))
  expect(screen.getByRole('button', { name: 'Deleting…' })).toBeDisabled()
  await user.tab()
  expect(screen.getByRole('alertdialog')).toContainElement(document.activeElement)
  finish()
  expect(await screen.findByText(/No projects yet/)).toBeInTheDocument()
})

test('lists projects with progress, lines, triage and last run, linking to the overview', async () => {
  const first = project({ total: 200, accepted: 50, reviewed: 5, approved: 10, needs_you: 7 }, { installed_patch_name: 'patch.xp3' })
  first.last_run = { id: 1, status: 'cancelled', created_at: '2026-10-20T10:00:00Z', finished_at: '2026-10-21T10:00:00Z' }
  mount([first, { ...project(), id: 't', title: 'Other' }])
  expect(await screen.findByRole('link', { name: 'Sample' })).toHaveAttribute('href', '/p/s/overview')
  expect(screen.getByText('65 of 200 lines')).toBeInTheDocument() // your edits count as done too
  expect(screen.queryByText('Installed')).toBeNull()
  expect(screen.queryByRole('columnheader', { name: 'Patch' })).toBeNull()
  expect(screen.getAllByRole('cell').map((c) => c.textContent)).toContain('Lines: 200')
  expect(screen.getByText(/Stopped, 21 Oct 2026/)).toBeInTheDocument()
  expect(screen.getByText('Never')).toBeInTheDocument()
  expect(screen.getAllByText('Kirikiri').length).toBeGreaterThan(0)
})

test('a last run that finished with errors says so, with the warning shape', async () => {
  const errors = project()
  errors.last_run = { id: 1, status: 'done_with_errors', created_at: '2026-10-20T10:00:00Z', finished_at: '2026-10-21T10:00:00Z' }
  mount([errors])
  const state = await screen.findByText(/Finished with errors, 21 Oct 2026/)
  expect(state.querySelector('svg')).toHaveClass('text-ochre-ink')
})

test('the list is on a card and the theme switch is in the header', async () => {
  mount([project()])
  await listLanded()
  const section = screen.getByRole('region', { name: 'All projects' })
  expect(section).toHaveClass('rounded-card')
  expect(screen.getByRole('group', { name: 'Theme' })).toBeInTheDocument()
})

test('the header button opens Waiting for you with a row per project', async () => {
  const user = userEvent.setup()
  const running = named('a', 'Runner')
  running.last_run = { id: 1, status: 'running', created_at: '2026-11-03T14:02:00', finished_at: null }
  const triage = named('b', 'Triager', {}, { needs_you: 2 })
  mount([running, triage])
  const button = await screen.findByRole('button', { name: 'Waiting for you, 2 projects' })
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
  await user.click(button)
  const waiting = screen.getByRole('region', { name: 'Waiting for you' })
  expect(within(waiting).getByRole('link', { name: 'Running 14:02' })).toHaveAttribute('href', '/p/a/pipeline')
  expect(within(waiting).getByRole('link', { name: '2 in Triage' })).toHaveAttribute('href', '/p/b/triage')
})

test('no Waiting for you button without projects', async () => {
  mount([])
  await screen.findByText('No projects yet.')
  expect(screen.queryByRole('button', { name: /Waiting for you/ })).not.toBeInTheDocument()
})

test('search matches the folder and shows it under the title', async () => {
  const user = userEvent.setup()
  mount([
    named('a', 'Alpha', { game_path: 'E:/Sharing/alpha' }),
    named('b', 'Beta', { game_path: 'E:/other/beta' }),
  ])
  await listLanded()
  await user.type(screen.getByRole('searchbox', { name: 'Search projects' }), 'sharing')
  expect(rowTitles()).toEqual(['Alpha'])
  const mark = screen.getByText('Sharing', { selector: 'mark' })
  expect(mark.parentElement).toHaveTextContent('E:/Sharing/alpha')
  expect(screen.getByText('1–1 of 1')).toBeInTheDocument()
})

test('status dropdown counts after the search, hides empty options, and filters projects', async () => {
  const user = userEvent.setup()
  mount([
    named('a', 'Alpha one', {}, { translated: 0, accepted: 0 }),
    named('b', 'Alpha two', {}, { needs_you: 1 }),
    named('c', 'Beta', {}, { translated: 0, accepted: 0 }),
  ])
  await listLanded()
  const status = screen.getByRole('combobox', { name: 'Status' })
  expect(within(status).getByRole('option', { name: 'All 3' })).toBeInTheDocument()
  expect(within(status).getByRole('option', { name: 'Not started 2' })).toBeInTheDocument()
  expect(within(status).queryByRole('option', { name: /^Done/ })).not.toBeInTheDocument()
  await user.type(screen.getByRole('searchbox', { name: 'Search projects' }), 'alpha')
  expect(within(status).getByRole('option', { name: 'All 2' })).toBeInTheDocument()
  expect(within(status).getByRole('option', { name: 'Not started 1' })).toBeInTheDocument()
  expect(within(status).getByRole('option', { name: 'Waiting for you 1' })).toBeInTheDocument()
  await user.selectOptions(status, 'waiting')
  expect(rowTitles()).toEqual(['Alpha two'])
  expect(status).toHaveValue('waiting')
})

test('engine and sort read from the URL, and an unknown value falls back', async () => {
  const list = [
    named('a', 'Small BGI', { engine: 'bgi' }, { total: 10 }),
    named('b', 'Big BGI', { engine: 'bgi' }, { total: 500 }),
    named('c', 'Kirikiri', { engine: 'kirikiri', updated_at: '2026-11-01T00:00:00Z' }),
    named('d', 'Older', { engine: 'kirikiri', updated_at: '2026-10-01T00:00:00Z' }),
  ]
  const view = mount(list, { url: '/?engine=bgi&sort=lines' })
  await screen.findByRole('link', { name: 'Big BGI' })
  expect(rowTitles()).toEqual(['Big BGI', 'Small BGI'])
  view.unmount()
  mount(list, { url: '/?status=bogus&sort=bogus' })
  await screen.findByRole('link', { name: 'Kirikiri' })
  expect(rowTitles()).toEqual(['Kirikiri', 'Small BGI', 'Big BGI', 'Older'])
  expect(screen.getByRole('combobox', { name: 'Status' })).toHaveValue('all')
  expect(screen.getByRole('combobox', { name: 'Sort' })).toHaveValue('recent')
})

test('an unknown engine in the URL falls back to all engines', async () => {
  mount([named('a', 'Alpha', { engine: 'bgi' }), named('b', 'Beta', { engine: 'kirikiri' })], { url: '/?engine=foo' })
  await screen.findByRole('link', { name: 'Alpha' })
  expect(rowTitles()).toHaveLength(2)
  expect(screen.getByRole('combobox', { name: 'Engine' })).toHaveValue('')
})

test('no match offers to clear the search and filters', async () => {
  const user = userEvent.setup()
  mount([named('a', 'Alpha'), named('b', 'Beta')])
  await listLanded()
  const box = screen.getByRole('searchbox', { name: 'Search projects' })
  await user.type(box, 'zzz')
  expect(screen.getByText('No project matches "zzz".')).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Clear the search and filters' }))
  expect(rowTitles()).toEqual(expect.arrayContaining(['Alpha', 'Beta']))
  expect(box).toHaveFocus()
  expect(box).toHaveValue('')
})

test('filters alone with no match say No project here', async () => {
  mount([named('a', 'Alpha')], { url: '/?status=done' })
  expect(await screen.findByText(/No project here\./)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Clear the search and filters' })).toBeInTheDocument()
})

test('shows the slash shortcut hint', async () => {
  mount([named('a', 'Alpha')])
  await listLanded()
  expect(screen.getByText('/', { selector: 'kbd' })).toBeInTheDocument()
})

test('clear search replaces the shortcut hint and returns focus', async () => {
  const user = userEvent.setup()
  mount([named('a', 'Alpha')])
  await listLanded()
  const box = screen.getByRole('searchbox', { name: 'Search projects' })
  await user.type(box, 'alp')
  expect(screen.queryByText('/', { selector: 'kbd' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Clear search' }))
  expect(box).toHaveValue('')
  expect(box).toHaveFocus()
  expect(screen.getByText('/', { selector: 'kbd' })).toBeInTheDocument()
})

test('slash focuses the search, Escape clears it', async () => {
  const user = userEvent.setup()
  mount([named('a', 'Alpha')])
  await listLanded()
  const box = screen.getByRole('searchbox', { name: 'Search projects' })
  await user.keyboard('/')
  expect(box).toHaveFocus()
  expect(box).toHaveValue('')
  await user.type(box, 'alp')
  expect(box).toHaveValue('alp')
  await user.keyboard('{Escape}')
  expect(box).toHaveValue('')
})

test('while the list loads, the search and the table heads stand and nothing is counted yet', async () => {
  let land!: (list: ProjectOut[]) => void
  vi.spyOn(api, 'listProjects').mockReturnValue(new Promise((resolve) => { land = resolve }))
  const user = userEvent.setup()
  const { container } = render(<MemoryRouter><ProjectsPage /></MemoryRouter>)

  const box = screen.getByRole('searchbox')
  const heads = screen.getAllByRole('columnheader').map((h) => h.textContent)
  expect(heads).toEqual(['Game', 'Progress', 'Lines', 'Triage', 'Last run', 'Actions'])
  expect(within(screen.getByRole('combobox', { name: 'Status' })).getAllByRole('option').map((o) => o.textContent)).toEqual(['All'])
  expect(container.querySelectorAll('.shown-late').length).toBeGreaterThan(0)
  expect(container.querySelector('[aria-busy="true"]')).toBeInTheDocument()
  expect(screen.queryByText(/No project/)).toBeNull()
  await user.type(box, 'oth')

  await act(async () => land([project(), named('b', 'Other')]))
  expect(rowTitles()).toEqual(['Other']) // what was typed while waiting already counts
  expect(screen.getByRole('searchbox')).toBe(box)
  expect(box).toHaveFocus()
  expect(container.querySelector('.shown-late')).toBeNull()
  expect(container.querySelector('[aria-busy="true"]')).toBeNull()
})

test('a list that cannot be read shows the error and no table', async () => {
  vi.spyOn(api, 'listProjects').mockRejectedValue(new api.ApiError(500, {}))
  render(<MemoryRouter><ProjectsPage /></MemoryRouter>)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the projects.')
  expect(screen.queryByRole('table')).toBeNull()
})

test('no projects shows only No projects yet and New project', async () => {
  mount([])
  expect(await screen.findByText('No projects yet.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'New project' })).toHaveAttribute('href', '/new')
  expect(screen.queryByRole('searchbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('region')).not.toBeInTheDocument()
})

test.each([[[], true], [[], false], [[project()], true]])('Host and access is offered to the host when there is no project to open it from', async (list, isHost) => {
  vi.spyOn(api, 'listProjects').mockResolvedValue(list)
  render(<MemoryRouter><IsHostContext.Provider value={isHost}><ProjectsPage /></IsHostContext.Provider></MemoryRouter>)
  await screen.findByText(list.length ? 'Sample' : 'No projects yet.')
  const link = screen.queryByRole('link', { name: 'Host and access' })
  if (isHost && !list.length) expect(link).toHaveAttribute('href', '/settings/access')
  else expect(link).not.toBeInTheDocument()
})

test('a workspace that cannot be read still offers Host and access to the host', async () => {
  vi.spyOn(api, 'listProjects').mockRejectedValue(new api.ApiError(500, {}))
  render(<MemoryRouter><IsHostContext.Provider value><ProjectsPage /></IsHostContext.Provider></MemoryRouter>)
  expect(await screen.findByRole('link', { name: 'Host and access' })).toHaveAttribute('href', '/settings/access')
})

test('a project with no lines reads 0 of 0 lines and Not started', async () => {
  mount([project()])
  expect(await screen.findByText('0 of 0 lines')).toBeInTheDocument()
  expect(within(screen.getByRole('combobox', { name: 'Status' })).getByRole('option', { name: 'Not started 1' })).toBeInTheDocument()
})

test('New project links to /new', async () => {
  mount([project()])
  expect(await screen.findByRole('link', { name: 'New project' })).toHaveAttribute('href', '/new')
})

test('footer counts the projects: Rows, then the pages, then the range', async () => {
  mount([named('a', 'A'), named('b', 'B')])
  const range = await screen.findByText('1–2 of 2')
  const rows = screen.getByRole('combobox', { name: 'Rows' })
  const pages = screen.getByRole('navigation', { name: 'Pages' })
  expect(rows.compareDocumentPosition(pages) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(pages.compareDocumentPosition(range) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('one project gives one page, with every page button off', async () => {
  const user = userEvent.setup()
  mount([named('a', 'Alpha')])
  expect(await screen.findByText('1–1 of 1')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
  await user.type(screen.getByRole('searchbox', { name: 'Search projects' }), 'alp')
  expect(screen.getByText('1–1 of 1')).toBeInTheDocument()
})

const thirty = () => Array.from({ length: 30 }, (_, i) => named(`p${i + 1}`, `Project ${String(i + 1).padStart(2, '0')}`))

test('shows 25 projects a page, with Previous and Next', async () => {
  const user = userEvent.setup()
  mount(thirty(), { url: '/?sort=title' })
  expect(await screen.findByText('1–25 of 30')).toBeInTheDocument()
  expect(rowTitles()).toHaveLength(25)
  expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByText('26–30 of 30')).toBeInTheDocument()
  expect(rowTitles()).toEqual(['Project 26', 'Project 27', 'Project 28', 'Project 29', 'Project 30'])
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Previous' }))
  expect(screen.getByText('1–25 of 30')).toBeInTheDocument()
})

test('page numbers jump to a page, First and Last to the ends', async () => {
  const user = userEvent.setup()
  localStorage.setItem('tsumugi.projects.pageSize', '10')
  onTestFinished(() => localStorage.clear())
  const many = Array.from({ length: 80 }, (_, i) => named(`p${i + 1}`, `Project ${String(i + 1).padStart(2, '0')}`))
  mount(many, { url: '/?sort=title&page=5' })
  expect(await screen.findByText('41–50 of 80')).toBeInTheDocument()
  const nav = screen.getByRole('navigation', { name: 'Pages' })
  expect(within(nav).getAllByRole('button').map((b) => b.textContent || b.getAttribute('aria-label')))
    .toEqual(['First', 'Previous', '3', '4', '5', '6', '7', 'Next', 'Last'])
  expect(within(nav).getAllByText('…')).toHaveLength(2)
  expect(within(nav).getByRole('button', { name: '5' })).toHaveAttribute('aria-current', 'page')
  await user.click(within(nav).getByRole('button', { name: '7' }))
  expect(screen.getByText('61–70 of 80')).toBeInTheDocument()
  await user.click(within(nav).getByRole('button', { name: 'Last' }))
  expect(screen.getByText('71–80 of 80')).toBeInTheDocument()
  expect(within(nav).getByRole('button', { name: 'Last' })).toBeDisabled()
  await user.click(within(nav).getByRole('button', { name: 'First' }))
  expect(screen.getByText('1–10 of 80')).toBeInTheDocument()
  expect(within(nav).getByRole('button', { name: 'First' })).toBeDisabled()
})

test('Rows picks the page size and goes back to page 1', async () => {
  const user = userEvent.setup()
  mount(thirty(), { url: '/?page=2' })
  expect(await screen.findByText('26–30 of 30')).toBeInTheDocument()
  await user.selectOptions(screen.getByRole('combobox', { name: 'Rows' }), '10')
  expect(screen.getByText('1–10 of 30')).toBeInTheDocument()
  expect(rowTitles()).toHaveLength(10)
  localStorage.clear()
})

test('searching on page 2 goes back to page 1', async () => {
  const user = userEvent.setup()
  mount(thirty(), { url: '/?page=2' })
  expect(await screen.findByText('26–30 of 30')).toBeInTheDocument()
  await user.type(screen.getByRole('searchbox', { name: 'Search projects' }), 'Project')
  expect(screen.getByText('1–25 of 30')).toBeInTheDocument()
})

test('a page past the end shows the last page', async () => {
  mount(thirty(), { url: '/?page=9' })
  expect(await screen.findByText('26–30 of 30')).toBeInTheDocument()
  expect(rowTitles()).toHaveLength(5)
})

test('no match shows no range and no page buttons', async () => {
  const user = userEvent.setup()
  mount(thirty())
  await listLanded()
  await user.type(screen.getByRole('searchbox', { name: 'Search projects' }), 'zzz')
  expect(screen.getByText(/No project matches/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument()
  expect(screen.queryByRole('combobox', { name: 'Rows' })).not.toBeInTheDocument()
})

test('slash does not pull focus out of the delete dialog', async () => {
  const user = userEvent.setup()
  mount([named('a', 'Alpha')])
  await openDelete(user, 'Alpha')
  const cancel = screen.getByRole('button', { name: 'Cancel' })
  expect(cancel).toHaveFocus()
  await user.keyboard('/')
  expect(cancel).toHaveFocus()
})

test('clicking a heading sorts by it, and a second click flips the direction', async () => {
  const user = userEvent.setup()
  const list = [named('a', 'Beta', {}, { needs_you: 1 }), named('b', 'Alpha', {}, { needs_you: 9 })]
  mount(list)
  await screen.findByRole('link', { name: 'Alpha' })
  const game = () => screen.getByRole('columnheader', { name: 'Game' })
  expect(game()).not.toHaveAttribute('aria-sort')
  expect(screen.getByRole('columnheader', { name: 'Last run' })).toHaveAttribute('aria-sort', 'descending')

  await user.click(screen.getByRole('button', { name: 'Game' }))
  expect(rowTitles()).toEqual(['Alpha', 'Beta'])
  expect(game()).toHaveAttribute('aria-sort', 'ascending')

  await user.click(screen.getByRole('button', { name: 'Game' }))
  expect(rowTitles()).toEqual(['Beta', 'Alpha'])
  expect(game()).toHaveAttribute('aria-sort', 'descending')

  await user.click(screen.getByRole('button', { name: 'Triage' }))
  expect(rowTitles()).toEqual(['Alpha', 'Beta'])
  expect(screen.getByRole('columnheader', { name: 'Triage' })).toHaveAttribute('aria-sort', 'descending')
  expect(game()).not.toHaveAttribute('aria-sort')
})

test('the Sort select lists Lines and Triage', async () => {
  mount([named('a', 'Alpha')])
  await screen.findByRole('link', { name: 'Alpha' })
  const options = within(screen.getByRole('combobox', { name: 'Sort' })).getAllByRole('option').map((o) => o.textContent)
  expect(options).toEqual(['Last activity', 'Title', 'Progress', 'Lines', 'Triage'])
})

beforeEach(mountToaster)
