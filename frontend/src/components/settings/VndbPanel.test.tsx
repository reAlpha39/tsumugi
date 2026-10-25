import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { VndbImportOut } from '../../types'
import { VndbPanel } from './VndbPanel'

const hit = { id: 'v36687', title: 'D.C.5 ~Da Capo 5~', alttitle: 'D.C.5 ~ダ・カーポ5~', released: '2026-02-27' }
const result: VndbImportOut = { vndb_id: 'v36687', added: 12, updated: 3, linked: 1, skipped: 1, ambiguous_keys: 2, lines_resolved: 40 }
const SENTENCE = 'Added 12, updated 3, linked 1, skipped 1, 2 names left out as ambiguous, 40 lines now have a character.'

function renderPanel(props: { vndbId?: string | null; hasImported?: boolean } = {}) {
  const onImported = vi.fn()
  render(<VndbPanel slug="s" vndbId={props.vndbId ?? null} hasImported={props.hasImported ?? false} onImported={onImported} />)
  return onImported
}

const search = async (text: string) => {
  await userEvent.type(screen.getByLabelText('Title or v<id>'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
}

test('searching lists the hits with their original title and release date', async () => {
  const searchVndb = vi.spyOn(api, 'searchVndb').mockResolvedValue([hit, { id: 'v1', title: 'Plain', alttitle: null, released: null }])
  renderPanel()
  await search('  da capo ')
  expect(searchVndb).toHaveBeenCalledWith('s', 'da capo')
  expect(await screen.findByText('D.C.5 ~Da Capo 5~')).toBeInTheDocument()
  expect(screen.getByText('D.C.5 ~ダ・カーポ5~')).toBeInTheDocument()
  expect(screen.getByText('2026-02-27')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Use this for Plain' })).toBeInTheDocument()
})

test('Use this for ... imports that novel, shows the counts and tells the section', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue([hit])
  const imp = vi.spyOn(api, 'importVndb').mockResolvedValue(result)
  const onImported = renderPanel()
  await search('da capo')
  await userEvent.click(await screen.findByRole('button', { name: 'Use this for D.C.5 ~Da Capo 5~' }))
  expect(imp).toHaveBeenCalledWith('s', 'v36687')
  expect(await screen.findByText(SENTENCE)).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledTimes(1)
  expect(onImported).toHaveBeenCalledWith(result)
  expect(screen.queryByRole('button', { name: 'Use this for D.C.5 ~Da Capo 5~' })).not.toBeInTheDocument() // the list has done its job
})

test('a count of one reads in the singular, the other clauses stay as they are', async () => {
  vi.spyOn(api, 'importVndb').mockResolvedValue({ ...result, added: 1, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 1, lines_resolved: 1 })
  renderPanel({ vndbId: 'v36687' })
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  expect(await screen.findByText('Added 1, updated 0, linked 0, skipped 0, 1 name left out as ambiguous, 1 line now has a character.')).toBeInTheDocument()
})

test('a linked project shows the VNDB link, and Import characters uses the stored id', async () => {
  const imp = vi.spyOn(api, 'importVndb').mockResolvedValue(result)
  const onImported = renderPanel({ vndbId: 'v36687' })
  const link = screen.getByRole('link', { name: 'v36687' })
  expect(link).toHaveAttribute('href', 'https://vndb.org/v36687')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  expect(link).toHaveAttribute('target', '_blank')
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  expect(imp).toHaveBeenCalledWith('s') // no id: the server uses the one it holds
  expect(await screen.findByText(SENTENCE)).toBeInTheDocument()
  expect(onImported).toHaveBeenCalledWith(result)
})

test('after characters came from VNDB the button says Update from VNDB', () => {
  renderPanel({ vndbId: 'v36687', hasImported: true })
  expect(screen.getByRole('button', { name: 'Update from VNDB' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Import characters' })).not.toBeInTheDocument()
})

test('an unlinked project has no link and no import button', () => {
  renderPanel()
  expect(screen.getByText('VNDB id')).toBeInTheDocument()
  expect(screen.getByText('Not linked')).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Import characters' })).not.toBeInTheDocument()
})

test('a linked project shows the label VNDB id before the link', () => {
  renderPanel({ vndbId: 'v36687' })
  const label = screen.getByText('VNDB id')
  const link = screen.getByRole('link', { name: 'v36687' })
  expect(label).toBeInTheDocument()
  expect(label.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('the search box has the placeholder Find another novel, title or v id', () => {
  renderPanel()
  expect(screen.getByPlaceholderText('Find another novel, title or v id')).toBeInTheDocument()
})

test('an id that is not v and digits is shown as plain text, never as a link', () => {
  renderPanel({ vndbId: 'javascript:alert(1)' })
  expect(screen.getByText('javascript:alert(1)')).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

test('VNDB text is shown as text, not as markup', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue([{ ...hit, title: '<b>Bold</b>' }])
  renderPanel()
  await search('x')
  expect(await screen.findByText('<b>Bold</b>')).toBeInTheDocument()
})

test('a VNDB failure shows the server detail and changes nothing else', async () => {
  vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is busy, try again in a minute' }))
  const onImported = renderPanel({ vndbId: 'v36687' })
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('VNDB is busy, try again in a minute')
  expect(screen.queryByText(/Added/)).not.toBeInTheDocument()
  expect(onImported).not.toHaveBeenCalled()
  expect(screen.getByRole('link', { name: 'v36687' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Import characters' })).toBeEnabled()
})

test('a failed import from a hit keeps the hits and the alert', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue([hit])
  vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'Could not reach VNDB' }))
  const onImported = renderPanel()
  await search('da capo')
  await userEvent.click(await screen.findByRole('button', { name: 'Use this for D.C.5 ~Da Capo 5~' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach VNDB')
  expect(screen.getByRole('button', { name: 'Use this for D.C.5 ~Da Capo 5~' })).toBeInTheDocument()
  expect(onImported).not.toHaveBeenCalled()
})

test('a failed search shows the detail', async () => {
  vi.spyOn(api, 'searchVndb').mockRejectedValue(new api.ApiError(502, { detail: 'Could not reach VNDB' }))
  renderPanel()
  await search('da capo')
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach VNDB')
})

test('an empty search result says so', async () => {
  vi.spyOn(api, 'searchVndb').mockResolvedValue([])
  renderPanel()
  await search('zzzz')
  expect(await screen.findByText('No novel found.')).toBeInTheDocument()
})

test('Search waits for some text, and is disabled while a search is running', async () => {
  let finish: (hits: (typeof hit)[]) => void = () => {}
  vi.spyOn(api, 'searchVndb').mockReturnValue(new Promise((resolve) => (finish = resolve)))
  renderPanel()
  expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled()
  await search('da capo')
  expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled()
  finish([hit])
  await screen.findByRole('button', { name: 'Use this for D.C.5 ~Da Capo 5~' })
  expect(screen.getByRole('button', { name: 'Search' })).toBeEnabled()
})

test('an import in flight disables the import buttons', async () => {
  let finish: (r: VndbImportOut) => void = () => {}
  vi.spyOn(api, 'importVndb').mockReturnValue(new Promise((resolve) => (finish = resolve)))
  renderPanel({ vndbId: 'v36687' })
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  expect(screen.getByRole('button', { name: 'Import characters' })).toBeDisabled()
  finish(result)
  await screen.findByText(SENTENCE)
  expect(screen.getByRole('button', { name: 'Import characters' })).toBeEnabled()
})
