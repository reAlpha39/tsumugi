import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { GlossaryOut } from '../../types'
import { GlossaryEditor } from './GlossaryEditor'

const school: GlossaryOut = { id: 1, source_term: '学園', target_term: 'the academy', category: 'location', notes: 'Where the story starts', kind: 'fixed', forms: [], note_count: 0 }
const sakura: GlossaryOut = { id: 2, source_term: '桜', target_term: 'cherry tree', category: 'other', notes: '', kind: 'fixed', forms: [], note_count: 0 }

function renderEditor(entries: GlossaryOut[]) {
  vi.spyOn(api, 'getGlossary').mockResolvedValue(entries)
  render(<GlossaryEditor slug="s" />)
}

const rowOf = (n: number) => within(screen.getByLabelText(`Term ${n} Japanese`).closest('tbody')!)

test('source exclusions save, clear, and participate in dirty state', async () => {
  const entry = { ...sakura, source_term: 'プリン', source_exclusions: ['プリント'] }
  vi.spyOn(api, 'getGlossary').mockResolvedValue([entry])
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockImplementation(async (_slug, _id, body) => ({ ...entry, ...body }))
  const dirty = vi.fn()
  render(<GlossaryEditor slug="s" onDirtyChange={dirty} />)
  const exclusions = await screen.findByLabelText('Term 1 excluded phrases')
  expect(exclusions).toHaveValue('プリント')
  await userEvent.type(exclusions, '\nプリンセス')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  expect(update).toHaveBeenLastCalledWith('s', 2, expect.objectContaining({ source_exclusions: ['プリント', 'プリンセス'] }))
  expect(dirty).toHaveBeenLastCalledWith(false)
  await userEvent.clear(screen.getByLabelText('Term 1 excluded phrases'))
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  expect(update).toHaveBeenLastCalledWith('s', 2, expect.objectContaining({ source_exclusions: [] }))
})

test('rows show their fields, in the order the server sent them', async () => {
  renderEditor([school, sakura])
  expect(await screen.findByLabelText('Term 1 Japanese')).toHaveValue('学園')
  expect(screen.getByLabelText('Term 1 English')).toHaveValue('the academy')
  expect(screen.getByLabelText('Term 1 category')).toHaveValue('location')
  expect(screen.getByLabelText('Term 1 notes')).toHaveValue('Where the story starts')
  expect(screen.getByLabelText('Term 2 Japanese')).toHaveValue('桜')
  expect(screen.getByLabelText('Term 2 category')).toHaveValue('other')
  expect(api.getGlossary).toHaveBeenCalledWith('s')
})

test('the category can be one of location, item, concept and other', async () => {
  renderEditor([sakura])
  const options = within(await screen.findByLabelText('Term 1 category')).getAllByRole('option')
  expect(options.map((o) => o.getAttribute('value'))).toEqual(['location', 'item', 'concept', 'other'])
})

test('kind is editable, saved, and marks the row dirty', async () => {
  vi.spyOn(api, 'getGlossary').mockResolvedValue([sakura])
  const onDirtyChange = vi.fn()
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...sakura, kind: 'flexible' })
  render(<GlossaryEditor slug="s" onDirtyChange={onDirtyChange} />)
  const kind = await screen.findByLabelText('Term 1 kind')
  expect(within(kind).getAllByRole('option').map((option) => option.textContent)).toEqual(['Fixed', 'Flexible'])
  await userEvent.selectOptions(kind, 'flexible')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  expect(update).toHaveBeenCalledWith('s', 2, expect.objectContaining({ kind: 'flexible' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('a flexible term can expand its forms', async () => {
  vi.spyOn(api, 'getGlossary').mockResolvedValue([{ ...sakura, kind: 'flexible' }])
  render(<GlossaryEditor slug="s" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  expect(await screen.findByText('Forms for 桜')).toBeInTheDocument()
})

test('saving a row sends all four fields and the row takes the server answer', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...sakura, target_term: 'sakura tree', category: 'item', notes: 'Trimmed' })
  renderEditor([school, sakura])
  await userEvent.clear(await screen.findByLabelText('Term 2 English'))
  await userEvent.type(screen.getByLabelText('Term 2 English'), 'sakura tree')
  await userEvent.selectOptions(screen.getByLabelText('Term 2 category'), 'item')
  await userEvent.type(screen.getByLabelText('Term 2 notes'), '  Trimmed ')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 2' }))
  expect(update).toHaveBeenCalledWith('s', 2, { source_term: '桜', target_term: 'sakura tree', category: 'item', notes: '  Trimmed ', kind: 'fixed', source_exclusions: [] })
  expect(await rowOf(2).findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByLabelText('Term 2 notes')).toHaveValue('Trimmed')
})

test('a refused save shows the server detail under that row and keeps what was typed', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(409, { detail: '"学園" is already in the glossary' }))
  renderEditor([school, sakura])
  await userEvent.clear(await screen.findByLabelText('Term 2 Japanese'))
  await userEvent.type(screen.getByLabelText('Term 2 Japanese'), '学園')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 2' }))
  expect(await rowOf(2).findByRole('alert')).toHaveTextContent('"学園" is already in the glossary')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(screen.getByLabelText('Term 2 Japanese')).toHaveValue('学園')
  expect(rowOf(2).queryByRole('status')).not.toBeInTheDocument()
})

test('a 422 validation list shows too', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(
    new api.ApiError(422, { detail: [{ loc: ['body', 'target_term'], msg: 'String should have at least 1 character' }] }),
  )
  renderEditor([sakura])
  await userEvent.clear(await screen.findByLabelText('Term 1 English'))
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('String should have at least 1 character')
})

test('saving one row does not throw away what is typed in another', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(school)
  renderEditor([school, sakura])
  await userEvent.type(await screen.findByLabelText('Term 2 notes'), 'Spring')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  await rowOf(1).findByRole('status')
  expect(screen.getByLabelText('Term 2 notes')).toHaveValue('Spring')
})

test('Add term appends an empty row in category other, whose save creates the term', async () => {
  const create = vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue({ id: 3, source_term: '部室', target_term: 'club room', category: 'other', notes: '', kind: 'fixed', forms: [], note_count: 0 })
  renderEditor([school, sakura])
  await userEvent.click(await screen.findByRole('button', { name: 'Add term' }))
  expect(screen.getByLabelText('Term 3 Japanese')).toHaveValue('')
  expect(screen.getByLabelText('Term 3 category')).toHaveValue('other')
  expect(screen.queryByRole('button', { name: 'Delete term 3' })).not.toBeInTheDocument() // nothing to delete yet
  await userEvent.type(screen.getByLabelText('Term 3 Japanese'), '部室')
  await userEvent.type(screen.getByLabelText('Term 3 English'), 'club room')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 3' }))
  expect(create).toHaveBeenCalledWith('s', { source_term: '部室', target_term: 'club room', category: 'other', notes: '', kind: 'fixed', source_exclusions: [] })
  expect(await rowOf(3).findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByRole('button', { name: 'Delete term 3' })).toBeInTheDocument()
})

test('a saved new row saves again as an update, not a second create', async () => {
  vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue({ id: 3, source_term: '部室', target_term: 'club room', category: 'other', notes: '', kind: 'fixed', forms: [], note_count: 0 })
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ id: 3, source_term: '部室', target_term: 'club room', category: 'location', notes: '', kind: 'fixed', forms: [], note_count: 0 })
  renderEditor([])
  await userEvent.click(await screen.findByRole('button', { name: 'Add term' }))
  await userEvent.type(screen.getByLabelText('Term 1 Japanese'), '部室')
  await userEvent.type(screen.getByLabelText('Term 1 English'), 'club room')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  await rowOf(1).findByRole('status')
  await userEvent.selectOptions(screen.getByLabelText('Term 1 category'), 'location')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', 3, expect.objectContaining({ category: 'location' })))
  expect(api.createGlossaryEntry).toHaveBeenCalledTimes(1)
})

test('Delete removes the row and the rows after it move up', async () => {
  const del = vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  renderEditor([school, sakura])
  await userEvent.click(await screen.findByRole('button', { name: 'Delete term 1' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  await waitFor(() => expect(screen.queryByDisplayValue('学園')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Term 1 Japanese')).toHaveValue('桜')
  expect(screen.queryByLabelText('Term 2 Japanese')).not.toBeInTheDocument()
})

test('a refused delete keeps the row and says why', async () => {
  vi.spyOn(api, 'deleteGlossaryEntry').mockRejectedValue(new api.ApiError(404, { detail: 'glossary entry not found' }))
  renderEditor([school])
  await userEvent.click(await screen.findByRole('button', { name: 'Delete term 1' }))
  expect(await rowOf(1).findByRole('alert')).toHaveTextContent('glossary entry not found')
  expect(screen.getByLabelText('Term 1 Japanese')).toHaveValue('学園')
})

test('a failed load says so', async () => {
  vi.spyOn(api, 'getGlossary').mockRejectedValue(new api.ApiError(500, null))
  render(<GlossaryEditor slug="s" />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the glossary.')
})

test('onDirtyChange tracks changes against saved and empty rows', async () => {
  const onDirtyChange = vi.fn()
  vi.spyOn(api, 'getGlossary').mockResolvedValue([sakura])
  vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...sakura, target_term: 'sakura tree' })
  render(<GlossaryEditor slug="s" onDirtyChange={onDirtyChange} />)

  await screen.findByLabelText('Term 1 English')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Term 1 English'), ' tree')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  await userEvent.clear(screen.getByLabelText('Term 1 English'))
  await userEvent.type(screen.getByLabelText('Term 1 English'), 'cherry tree')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.clear(screen.getByLabelText('Term 1 English'))
  await userEvent.type(screen.getByLabelText('Term 1 English'), 'sakura tree')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  await rowOf(1).findByRole('status')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.click(screen.getByRole('button', { name: 'Add term' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Term 2 Japanese'), '花')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('onCountChange gets loaded count, then +1 after created term and -1 after delete', async () => {
  const onCountChange = vi.fn()
  vi.spyOn(api, 'getGlossary').mockResolvedValue([school, sakura])
  vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue({ id: 3, source_term: '部室', target_term: 'club room', category: 'other', notes: '', kind: 'fixed', forms: [], note_count: 0 })
  vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  render(<GlossaryEditor slug="s" onCountChange={onCountChange} />)

  await screen.findByLabelText('Term 1 English')
  expect(onCountChange).toHaveBeenLastCalledWith(2)

  await userEvent.click(screen.getByRole('button', { name: 'Add term' }))
  await userEvent.type(screen.getByLabelText('Term 3 Japanese'), '部室')
  await userEvent.type(screen.getByLabelText('Term 3 English'), 'club room')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 3' }))
  await rowOf(3).findByRole('status')
  expect(onCountChange).toHaveBeenLastCalledWith(3)

  await userEvent.click(screen.getByRole('button', { name: 'Delete term 1' }))
  await waitFor(() => expect(screen.queryByDisplayValue('学園')).not.toBeInTheDocument())
  expect(onCountChange).toHaveBeenLastCalledWith(2)
})



test('compact rows retain field and action order with errors under their entry', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(409, { detail: 'Conflict' }))
  renderEditor([school])
  const japanese = await screen.findByLabelText('Term 1 Japanese')
  const table = japanese.closest('table')!
  expect(table.parentElement).toHaveClass('@container')
  expect(table.querySelector('thead')).toHaveClass('@max-[760px]:hidden')
  const row = japanese.closest('tr')!
  expect(row).toHaveClass('@max-[760px]:grid', '@max-[760px]:grid-cols-6')
  expect(Array.from(row.querySelectorAll('input, textarea, select, button')).map((el) => el.getAttribute('aria-label'))).toEqual([
    'Term 1 Japanese', 'Term 1 English', 'Term 1 category', 'Term 1 kind', 'Term 1 notes', 'Save term 1', 'Delete term 1',
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  expect((await screen.findByRole('alert')).closest('tbody')).toBe(row.closest('tbody'))
})

test('form mutations preserve drafts in other rows and expanded forms', async () => {
  const first = { ...school, kind: 'flexible' as const }
  const second = { ...sakura, kind: 'flexible' as const }
  vi.spyOn(api, 'getGlossary').mockResolvedValue([first, second])
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'addGlossaryForm').mockResolvedValue({ id: 9, text: 'academy', when_note: '', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null })
  render(<GlossaryEditor slug="s" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  await userEvent.click(screen.getByRole('button', { name: 'Show forms for term 2' }))
  await userEvent.type(screen.getByLabelText('Term 2 notes'), 'draft')
  const forms = screen.getAllByLabelText('New form')
  await userEvent.type(forms[1], 'other draft')
  await userEvent.type(forms[0], 'academy')
  await userEvent.click(screen.getAllByRole('button', { name: 'Add form' })[0])
  await waitFor(() => expect(api.getGlossary).toHaveBeenCalledTimes(2))
  expect(screen.getByLabelText('Term 2 notes')).toHaveValue('draft')
  expect(screen.getAllByLabelText('New form')[1]).toHaveValue('other draft')
})

test('form drafts report dirty and cannot be hidden or invalidated by unsaved kind', async () => {
  vi.spyOn(api, 'getGlossary').mockResolvedValue([{ ...sakura, kind: 'flexible' }])
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  const onDirtyChange = vi.fn()
  render(<GlossaryEditor slug="s" onDirtyChange={onDirtyChange} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  await userEvent.type(screen.getByLabelText('New form'), 'draft')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  expect(screen.getByRole('button', { name: 'Hide forms for term 1' })).toBeDisabled()
  await userEvent.selectOptions(screen.getByLabelText('Term 1 kind'), 'fixed')
  expect(screen.getByLabelText('New form')).toHaveValue('draft')
})

test('unsaved flexible kind does not expose form actions', async () => {
  renderEditor([sakura])
  await userEvent.selectOptions(await screen.findByLabelText('Term 1 kind'), 'flexible')
  expect(screen.queryByRole('button', { name: 'Show forms for term 1' })).not.toBeInTheDocument()
})

test('a late form refresh does not replace a newer saved row snapshot', async () => {
  const original = { ...sakura, kind: 'flexible' as const }
  let resolveRefresh!: (value: GlossaryOut[]) => void
  vi.spyOn(api, 'getGlossary').mockResolvedValueOnce([original]).mockReturnValueOnce(new Promise((resolve) => { resolveRefresh = resolve }))
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'addGlossaryForm').mockResolvedValue({ id: 9, text: 'flower', when_note: '', status: 'listed', origin: 'owner', line_id: null, reason: null, draft_note: null })
  vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...original, target_term: 'new name' })
  const onDirtyChange = vi.fn()
  render(<GlossaryEditor slug="s" onDirtyChange={onDirtyChange} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  await userEvent.type(screen.getByLabelText('New form'), 'flower')
  await userEvent.click(screen.getByRole('button', { name: 'Add form' }))
  await waitFor(() => expect(api.getGlossary).toHaveBeenCalledTimes(2))
  await userEvent.clear(screen.getByLabelText('Term 1 English'))
  await userEvent.type(screen.getByLabelText('Term 1 English'), 'new name')
  await userEvent.click(screen.getByRole('button', { name: 'Save term 1' }))
  await screen.findByRole('status')
  resolveRefresh([original])
  await waitFor(() => expect(screen.getByLabelText('Term 1 English')).toHaveValue('new name'))
  await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(false))
})

test('an older form refresh cannot overwrite a newer mutation', async () => {
  const original = { ...sakura, kind: 'flexible' as const }
  const form = { id: 9, text: 'flower', when_note: '', status: 'listed' as const, origin: 'owner' as const, line_id: null, reason: null, draft_note: null }
  let resolveFirst!: (value: GlossaryOut[]) => void
  let resolveSecond!: (value: GlossaryOut[]) => void
  vi.spyOn(api, 'getGlossary').mockResolvedValueOnce([original])
    .mockReturnValueOnce(new Promise((resolve) => { resolveFirst = resolve }))
    .mockReturnValueOnce(new Promise((resolve) => { resolveSecond = resolve }))
  vi.spyOn(api, 'getPendingForms').mockResolvedValue([])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'addGlossaryForm').mockResolvedValue(form)
  render(<GlossaryEditor slug="s" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  await userEvent.type(screen.getByLabelText('New form'), 'flower')
  await userEvent.click(screen.getByRole('button', { name: 'Add form' }))
  await waitFor(() => expect(api.getGlossary).toHaveBeenCalledTimes(2))
  await userEvent.type(screen.getByLabelText('New form'), 'another')
  await userEvent.click(screen.getByRole('button', { name: 'Add form' }))
  await waitFor(() => expect(api.getGlossary).toHaveBeenCalledTimes(3))
  const another = { ...form, id: 10, text: 'another' }
  resolveSecond([{ ...original, forms: [form, another] }])
  expect(await screen.findByLabelText('When to use another')).toBeInTheDocument()
  resolveFirst([{ ...original, forms: [form] }])
  await waitFor(() => expect(screen.getByLabelText('When to use another')).toBeInTheDocument())
  await new Promise((resolve) => setTimeout(resolve, 0))
  expect(screen.getByLabelText('When to use another')).toBeInTheDocument()
})

test('a stale form refresh preserves drafts while removing the missing form', async () => {
  const form = { id: 9, text: 'flower', when_note: '', status: 'pending' as const, origin: 'agent', line_id: null, reason: null, draft_note: null }
  const original = { ...sakura, kind: 'flexible' as const, forms: [form] }
  vi.spyOn(api, 'getGlossary').mockResolvedValueOnce([original]).mockResolvedValueOnce([{ ...original, forms: [] }])
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  vi.spyOn(api, 'keepGlossaryForm').mockRejectedValue(new api.ApiError(404, { detail: 'form not found' }))
  const onDirtyChange = vi.fn()
  render(<GlossaryEditor slug="s" onDirtyChange={onDirtyChange} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Show forms for term 1' }))
  await userEvent.type(screen.getByLabelText('Term 1 notes'), 'row draft')
  await userEvent.type(screen.getByLabelText('New form'), 'form draft')
  await userEvent.click(screen.getByRole('button', { name: 'Keep flower' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('That form was already removed.')
  await waitFor(() => expect(screen.queryByLabelText('When to use flower')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Term 1 notes')).toHaveValue('row draft')
  expect(screen.getByLabelText('New form')).toHaveValue('form draft')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('the Japanese term is a single-line field, so a term cannot hold a line break', async () => {
  renderEditor([school])
  expect((await screen.findByLabelText('Term 1 Japanese')).tagName).toBe('INPUT')
})
