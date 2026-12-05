import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { CharacterOut, CharacterProposal, ProjectOut, ProposalsOut, SpeakerOut, VndbImportOut } from '../../types'
import { character, characterProposal, speakerTag } from './characterFixtures'
import { CharactersTab } from './CharactersTab'

const proposalsOut = (items: CharacterProposal[]) => ({ items }) as unknown as ProposalsOut
const project = (vndb_id: string | null) => ({ vndb_id }) as unknown as ProjectOut

function mockApi(characters: CharacterOut[], proposals: CharacterProposal[], speakers: SpeakerOut[], vndbId: string | null = 'v24519') {
  const getCharacters = vi.spyOn(api, 'getCharacters').mockResolvedValue(characters)
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut(proposals))
  vi.spyOn(api, 'getSpeakers').mockResolvedValue(speakers)
  const getProject = vi.spyOn(api, 'getProject').mockResolvedValue(project(vndbId))
  return { getCharacters, getProject }
}

function renderTab(entry = '/p/s/reference?tab=characters', onChanged: () => void = () => {}) {
  const router = createMemoryRouter(
    [{ path: '/p/:slug/reference', element: <CharactersTab slug="s" reloadKey={0} onChanged={onChanged} onDirtyChange={() => {}} /> }],
    { initialEntries: [entry] },
  )
  render(<RouterProvider router={router} />)
  return router
}

const ria = character({ id: 1, name_jp: '莉亜', name_en: 'Ria', lines: 412 })
const ken = character({ id: 2, name_jp: '健', name_en: 'Ken', aliases: ['店長'], lines: 1020 })
const ghost = character({ id: 3, name_jp: '幽', name_en: 'Yuu', lines: 0 })

beforeEach(() => vi.restoreAllMocks())

test('loads and lists waiting, game and no-lines groups', async () => {
  mockApi([ria, ken, ghost], [characterProposal({ id: 7, key: '莉亜' }, { line_count: 412 })], [speakerTag('客', 2)])
  renderTab()
  expect(await screen.findByText('Waiting for you 2')).toBeInTheDocument()
  expect(screen.getByText('In this game 2')).toBeInTheDocument()
  expect(screen.getByText('No lines in this game 1')).toBeInTheDocument()
  expect(screen.getByText('VNDB v24519')).toBeInTheDocument()
})

test('opens the first waiting row on desktop without writing it to the URL', async () => {
  mockApi([ria, ken], [characterProposal({ id: 7, key: '莉亜' })], [])
  const router = renderTab()
  const [waiting, game] = await screen.findAllByRole('button', { name: /莉亜/ })
  expect(waiting).toHaveAttribute('aria-current', 'true')
  expect(waiting).toHaveTextContent('Style proposed')
  expect(game).not.toHaveAttribute('aria-current')
  expect(router.state.location.search).toBe('?tab=characters')
})

test('with nothing waiting the first game row opens', async () => {
  mockApi([ria, ken], [], [])
  renderTab()
  expect(await screen.findByRole('button', { name: /健/ })).toHaveAttribute('aria-current', 'true')
})

test('?item=t店長 opens the character that now holds 店長', async () => {
  mockApi([ria, ken], [], [])
  renderTab('/p/s/reference?tab=characters&item=t%E5%BA%97%E9%95%B7')
  expect(await screen.findByRole('button', { name: /健/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /莉亜/ })).not.toHaveAttribute('aria-current')
})

test('Import names again shows the summary and re-reads the tab and the VNDB id', async () => {
  const { getCharacters, getProject } = mockApi([ria], [], [])
  const result: VndbImportOut = { vndb_id: 'v24519', added: 2, updated: 1, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 5 }
  const run = vi.spyOn(api, 'importVndb').mockResolvedValue(result)
  const onChanged = vi.fn()
  renderTab('/p/s/reference?tab=characters', onChanged)
  await userEvent.click(await screen.findByRole('button', { name: 'Import names again' }))
  expect(run).toHaveBeenCalledWith('s')
  expect(await screen.findByRole('status')).toHaveTextContent('Added 2, updated 1')
  expect(getCharacters).toHaveBeenCalledTimes(2)
  expect(getProject).toHaveBeenCalledTimes(2)
  expect(onChanged).toHaveBeenCalled()
})

test('a failed import shows the server message in the footer', async () => {
  mockApi([ria], [], [])
  vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is down' }))
  renderTab()
  await userEvent.click(await screen.findByRole('button', { name: 'Import names again' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('VNDB is down')
})

test('VNDB not linked when the project has none', async () => {
  mockApi([ria], [], [], null)
  renderTab()
  expect(await screen.findByText('VNDB not linked')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Import names again' })).not.toBeInTheDocument()
})

test('the filter chip writes ?filter=no-lines and shows only that group', async () => {
  mockApi([ria, ghost], [], [])
  const router = renderTab()
  const list = await screen.findByRole('region', { name: 'Characters list' })
  await userEvent.click(within(list).getByRole('button', { name: 'No lines' }))
  expect(router.state.location.search).toBe('?tab=characters&filter=no-lines')
  expect(screen.queryByText('In this game 1')).not.toBeInTheDocument()
  expect(screen.getByText('No lines in this game 1')).toBeInTheDocument()
})

test('a failed project read leaves the footer unsaid, not "VNDB not linked", until a read succeeds', async () => {
  mockApi([ria], [], [])
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(500, { detail: 'down' }))
  renderTab()
  await screen.findByText('In this game 1')
  expect(screen.queryByText('VNDB not linked')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Import names again' })).not.toBeInTheDocument()
})
