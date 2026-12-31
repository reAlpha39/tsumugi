import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { FILES, ROUTES } from '../components/routes/routeFixtures'
import * as api from '../services/api'
import { renderWithDataRouter } from '../test/dataRouter'
import { deferred } from '../test/deferred'
import { project, referenceState } from '../test/factories'
import { serveWaiting } from '../test/waiting'
import type { FileOut } from '../types'
import { ReferencePage } from './ReferencePage'

/** `read` is the one that is held back; `frame` is what stands before it lands. */
const PAGES = [
  { tab: 'glossary', title: 'Glossary', read: 'getGlossary', error: 'Could not load the glossary.', frame: ['Glossary list', 'Glossary detail'], empty: 'No terms match.' },
  { tab: 'characters', title: 'Characters', read: 'getCharacters', error: 'Could not load the characters.', frame: ['Characters list', 'Characters detail'], empty: 'No characters yet' },
  { tab: 'style-guide', title: 'Style guide', read: 'getStyleGuideHistory', error: 'Could not load the style guide.', frame: ['Style guide'], empty: 'No style guide yet' },
  { tab: 'audit', title: 'Audit', read: 'getAudit', error: 'Could not load the audit.', frame: ['Audit list', 'Audit detail'], empty: 'No audit yet' },
  { tab: 'routes', title: 'Routes', read: 'getFiles', error: 'Could not load the routes.', frame: ['Route list'], empty: 'No scripts' },
] as const

const never = () => new Promise<never>(() => {})
const open = (tab: string) => renderWithDataRouter(<ReferencePage slug="s" />, `/p/s/reference?tab=${tab}`)
const region = (name: string) => screen.getByRole('region', { name })
const button = (name: string) => screen.getByRole('button', { name })

beforeEach(() => {
  vi.restoreAllMocks()
  serveWaiting()
  vi.spyOn(api, 'getReferenceState').mockResolvedValue(referenceState())
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { routes: ROUTES }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(FILES)
})

describe.each(PAGES)('$title before its first read lands', ({ tab, title, read, error, frame, empty }) => {
  it('shows its frame with bars, and claims nothing yet', async () => {
    vi.spyOn(api, read).mockImplementation(never)

    const { container } = open(tab)
    await act(async () => {}) // the other reads land

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(title)
    for (const name of frame) expect(region(name)).toBeInTheDocument()
    expect(container.querySelector('[aria-busy="true"]')).toBeInTheDocument()
    expect(container.querySelectorAll('.shown-late').length).toBeGreaterThan(0)
    expect(screen.queryByText(/^Loading/)).toBeNull()
    expect(screen.queryByText(empty)).toBeNull()
  })

  it('drops the bars when the read lands', async () => {
    const { container } = open(tab)
    const heading = screen.getByRole('heading', { level: 1 })

    await waitFor(() => expect(container.querySelector('.shown-late')).toBeNull())

    expect(container.querySelector('[aria-busy="true"]')).toBeNull()
    expect(heading).toBeInTheDocument() // the same element, so nothing jumps and a reader keeps its place
  })

  it('says so when the read fails, with no bars and no empty state', async () => {
    vi.spyOn(api, read).mockRejectedValue(new Error('offline'))

    const { container } = open(tab)

    expect(await screen.findByText(error)).toBeInTheDocument()
    expect(container.querySelector('.shown-late')).toBeNull()
    expect(container.querySelector('[aria-busy="true"]')).toBeNull()
    expect(screen.queryByText(empty)).toBeNull()
  })
})

it.each([
  ['glossary', 'getGlossary', 'Search glossary'],
  ['characters', 'getCharacters', 'Search characters'],
  ['audit', 'getAudit', 'Search Japanese or English'],
] as const)('a search typed while %s loads is kept', async (tab, read, label) => {
  const answer = deferred<never>()
  vi.spyOn(api, read).mockReturnValue(answer.promise)
  const { container } = open(tab)
  const search = screen.getByRole('searchbox', { name: label })
  await userEvent.type(search, 'cafe')

  await act(async () => answer.resolve((read === 'getAudit' ? { items: [] } : []) as never))

  expect(container.querySelector('[aria-busy="true"]')).toBeNull()
  expect(search).toBeInTheDocument()
  expect(search).toHaveValue('cafe')
  expect(search).toHaveFocus()
})

it.each([
  ['glossary', 'getGlossary', 'Add term'],
  ['characters', 'getCharacters', 'Add character'],
] as const)('a form opened while %s loads stays when the read fails, and when it lands', async (tab, read, add) => {
  const answer = deferred<never>()
  vi.spyOn(api, read).mockReturnValueOnce(answer.promise).mockResolvedValue([])
  open(tab)
  await userEvent.click(button(add))
  const field = screen.getAllByRole('textbox')[0]
  await userEvent.type(field, '猫')

  await act(async () => answer.reject(new Error('offline')))
  expect(field).toBeInTheDocument()
  await userEvent.click(button('Retry'))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Retry' })).toBeNull())

  expect(field).toBeInTheDocument()
  expect(field).toHaveValue('猫')
})

it('the audit filters show no counts before the audit is read', async () => {
  vi.spyOn(api, 'getAudit').mockImplementation(never)
  open('audit')
  await act(async () => {})
  expect(within(screen.getByRole('group', { name: 'Audit filter' })).getAllByRole('button').map((chip) => chip.textContent))
    .toEqual(['All', 'Waiting', 'Accepted', 'Declined', 'Rejected'])
})

it('the style guide cannot be edited before it is read, or a save would replace it with nothing', async () => {
  vi.spyOn(api, 'getStyleGuideHistory').mockImplementation(never)
  open('style-guide')
  await act(async () => {})
  expect(button('Edit')).toBeDisabled()
})

it('the routes cannot be changed before they are read, then open on the first one', async () => {
  const files = deferred<FileOut[]>()
  vi.spyOn(api, 'getFiles').mockReturnValue(files.promise)
  const suggest = vi.spyOn(api, 'suggestRoutes')
  open('routes')
  await act(async () => {})
  for (const name of ['Save', 'Discard', 'Group scripts', 'Link routes']) expect(button(name)).toHaveAttribute('aria-disabled', 'true')
  await userEvent.click(button('Group scripts'))
  expect(suggest).not.toHaveBeenCalled()
  expect(button('Not in a route').closest('[inert]')).not.toBeNull()
  expect(button('Not in a route')).not.toHaveAttribute('aria-current')
  expect(screen.queryByRole('button', { name: 'Add route' })).toBeNull()

  await act(async () => files.resolve(FILES))

  expect(screen.getByRole('textbox', { name: 'Route name' })).toHaveValue('Prologue')
  expect(button('Group scripts')).not.toHaveAttribute('aria-disabled')
  for (const name of ['Save', 'Discard']) expect(button(name)).toHaveAttribute('aria-disabled', 'true') // nothing unsaved
})
