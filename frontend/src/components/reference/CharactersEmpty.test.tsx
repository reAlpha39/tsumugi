import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { VndbHit, VndbImportOut } from '../../types'
import { primaryButton } from '../common/buttons'
import { CharactersEmpty } from './CharactersEmpty'
import { findToast, mountToaster } from '../../test/toast'

const hits: VndbHit[] = [
  { id: 'v24519', title: 'Dracu-Riot!', alttitle: 'ドラクリオット', released: '2018-09-28' },
  { id: 'v99', title: 'Other Novel', alttitle: null, released: null },
]
const result: VndbImportOut = { vndb_id: 'v24519', added: 2, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 5 }

beforeEach(() => vi.restoreAllMocks())

async function search(onImported = vi.fn(), onAddByHand = vi.fn()) {
  render(<CharactersEmpty slug="s" onImported={onImported} onAddByHand={onAddByHand} />)
  await userEvent.type(screen.getByRole('textbox', { name: 'Title or v id' }), 'Dracu')
  await userEvent.click(screen.getByRole('button', { name: 'Search VNDB' }))
}

test('searches VNDB and lists title, Japanese title and date', async () => {
  const find = vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  await search()
  expect(find).toHaveBeenCalledWith('s', 'Dracu')
  expect(await screen.findByText('Dracu-Riot!')).toBeInTheDocument()
  expect(screen.getByText('ドラクリオット')).toHaveAttribute('lang', 'ja')
  expect(screen.getByText('2018-09-28')).toBeInTheDocument()
  expect(screen.getByText('Other Novel')).toBeInTheDocument()
})

test('the first Import characters is primary', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  await search()
  const [first, second] = await screen.findAllByRole('button', { name: 'Import characters' })
  expect(first.className).toContain(primaryButton.split(' ').find((c) => c.startsWith('bg-'))!)
  expect(second.className).not.toContain('bg-indigo-solid')
})

test('Import characters imports that id and reports the result', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  const run = vi.spyOn(api, 'importVndb').mockResolvedValue(result)
  const onImported = vi.fn()
  await search(onImported)
  await userEvent.click((await screen.findAllByRole('button', { name: 'Import characters' }))[1])
  expect(run).toHaveBeenCalledWith('s', 'v99')
  expect(onImported).toHaveBeenCalledWith(result)
})

test('a failed import shows the server message', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is down' }))
  await search()
  await userEvent.click((await screen.findAllByRole('button', { name: 'Import characters' }))[0])
  expect(await findToast()).toHaveTextContent('VNDB is down')
})

test('No novel found. on zero hits', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue([])
  await search()
  expect(await screen.findByText('No novel found.')).toBeInTheDocument()
})

test('a failed search says Could not search VNDB.', async () => {
  vi.spyOn(api, 'searchVndb').mockRejectedValue(new api.ApiError(502, {}))
  await search()
  expect(await findToast()).toHaveTextContent('Could not search VNDB.')
})

test('Add a character by hand calls onAddByHand', async () => {
  const onAddByHand = vi.fn()
  render(<CharactersEmpty slug="s" onImported={() => {}} onAddByHand={onAddByHand} />)
  expect(screen.getByText('No characters yet')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add a character by hand' }))
  expect(onAddByHand).toHaveBeenCalled()
})

beforeEach(mountToaster)
