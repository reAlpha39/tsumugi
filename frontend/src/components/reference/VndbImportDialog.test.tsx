import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { findToast, mountToaster } from '../../test/toast'
import type { VndbHit, VndbImportOut } from '../../types'
import { VndbImportDialog, type VndbImportDialogProps } from './VndbImportDialog'

const hits: VndbHit[] = [
  { id: 'v4', title: 'CLANNAD', alttitle: null, released: '2004-04-28' },
  { id: 'v4060', title: 'CLANNAD Side Stories', alttitle: '光見守る坂道で', released: null },
]
const out = (over: Partial<VndbImportOut> = {}): VndbImportOut =>
  ({ vndb_id: 'v4', added: 0, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 0, ...over })

beforeEach(() => vi.restoreAllMocks())
beforeEach(mountToaster)

function show(over: Partial<VndbImportDialogProps> = {}) {
  const props = { slug: 's', vndbId: null, countUnnamed: vi.fn(async () => 0), onImported: vi.fn(), onClose: vi.fn(), ...over }
  render(<VndbImportDialog {...props} />)
  return props
}
const importButton = () => screen.getByRole('button', { name: 'Import characters' })

async function pick(over: Partial<VndbImportDialogProps> = {}) {
  vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  const props = show(over)
  await userEvent.type(screen.getByRole('textbox', { name: 'Title or v id' }), 'clannad{Enter}')
  await userEvent.click(await screen.findByRole('radio', { name: /^CLANNAD$/ }))
  return props
}

test('Enter searches and each result has its title, Japanese title, date and VNDB link', async () => {
  const find = vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  show()
  expect(screen.getByRole('textbox', { name: 'Title or v id' })).toHaveFocus()
  await userEvent.type(screen.getByRole('textbox', { name: 'Title or v id' }), ' clannad {Enter}')
  expect(find).toHaveBeenCalledWith('s', 'clannad')
  expect(await screen.findAllByRole('radio')).toHaveLength(2)
  expect(screen.getByText('光見守る坂道で')).toHaveAttribute('lang', 'ja')
  expect(screen.getByText('2004-04-28')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'v4060' })).toHaveAttribute('href', 'https://vndb.org/v4060')
})

test('with several results nothing is picked, so Import waits for a choice', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue(hits)
  show()
  await userEvent.type(screen.getByRole('textbox', { name: 'Title or v id' }), 'clannad')
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findAllByRole('radio', { checked: false })).toHaveLength(2)
  expect(importButton()).toBeDisabled()
  await userEvent.click(screen.getByRole('radio', { name: /Side Stories/ }))
  expect(importButton()).toBeEnabled()
})

test('a linked project opens on its own game, picked', async () => {
  const find = vi.spyOn(api, 'searchVndb').mockResolvedValue([hits[0]])
  show({ vndbId: 'v4' })
  expect(await screen.findByRole('radio', { name: 'CLANNAD' })).toBeChecked()
  expect(find).toHaveBeenCalledWith('s', 'v4')
  expect(importButton()).toBeEnabled()
})

test('a late lookup of the linked game does not replace a newer search', async () => {
  let late!: (found: VndbHit[]) => void
  vi.spyOn(api, 'searchVndb').mockReturnValueOnce(new Promise((r) => (late = r))).mockResolvedValueOnce(hits)
  show({ vndbId: 'v99' })
  const box = screen.getByRole('textbox', { name: 'Title or v id' })
  await userEvent.clear(box)
  await userEvent.type(box, 'clannad{Enter}')
  expect(await screen.findAllByRole('radio')).toHaveLength(2)
  late([{ id: 'v99', title: 'Old', alttitle: null, released: null }])
  await Promise.resolve()
  expect(screen.queryByText('Old')).not.toBeInTheDocument()
})

test('No novel found. on zero results, and a failed search is a toast', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValueOnce([]).mockRejectedValueOnce(new api.ApiError(502, {}))
  show()
  const box = screen.getByRole('textbox', { name: 'Title or v id' })
  await userEvent.type(box, 'x{Enter}')
  expect(await screen.findByText('No novel found.')).toBeInTheDocument()
  await userEvent.type(box, '{Enter}')
  expect(await findToast()).toHaveTextContent('Could not search VNDB.')
})

test('an import shows only the figures above zero, linked ones as updated, then Done', async () => {
  const run = vi.spyOn(api, 'importVndb').mockResolvedValue(out({ added: 11, updated: 1, linked: 2, ambiguous_keys: 4, lines_resolved: 13664 }))
  const { onImported, onClose } = await pick({ countUnnamed: async () => 1 })
  await userEvent.click(importButton())
  const result = await screen.findByRole('status')
  expect(run).toHaveBeenCalledWith('s', 'v4')
  expect(onImported).toHaveBeenCalledTimes(1)
  expect(within(result).getAllByRole('listitem').map((li) => li.textContent)).toEqual(
    ['11characters added', '3characters updated', '13,664lines matched', '1speaker unnamed'],
  )
  expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(onClose).toHaveBeenCalled()
})

test('an import with nothing new says No changes, whatever was skipped or is unnamed', async () => {
  vi.spyOn(api, 'importVndb').mockResolvedValue(out({ skipped: 3, ambiguous_keys: 2 }))
  await pick({ countUnnamed: async () => 5 })
  await userEvent.click(importButton())
  expect(await screen.findByRole('status')).toHaveTextContent(/^No changes$/)
})

test('a failed count leaves its figure out, and the import still reads as done', async () => {
  vi.spyOn(api, 'importVndb').mockResolvedValue(out({ added: 1, skipped: 2 }))
  await pick({ countUnnamed: () => Promise.reject(new Error('down')) })
  await userEvent.click(importButton())
  const result = await screen.findByRole('status')
  expect(within(result).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['1character added', '2characters skipped'])
})

test('a failed import is a toast and keeps the pick', async () => {
  vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is down' }))
  const { onImported } = await pick()
  await userEvent.click(importButton())
  expect(await findToast()).toHaveTextContent('VNDB is down')
  expect(screen.getByRole('radio', { name: 'CLANNAD' })).toBeChecked()
  expect(importButton()).toBeEnabled()
  expect(onImported).not.toHaveBeenCalled()
})
