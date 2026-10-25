import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { NeedsYouPage } from '../../pages/NeedsYouPage'
import * as api from '../../services/api'
import { detail, line, project } from '../../test/factories'

const page = () =>
  render(
    <MemoryRouter>
      <NeedsYouPage slug="s" />
    </MemoryRouter>,
  )

beforeEach(() => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
})

const withTranslation = async (_slug: string, id: number) => detail(id, { line: line(id, { translation: 'Hi' }) })

test('approve as is removes the line and selects the next', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({
    total: 2,
    items: [line(1, { reasons: ['Missing voice tag'] }), line(2, { reasons: ['Flag'] })],
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
    detail(id, {
      line: line(id, { translation: 'Hi' }),
      reasons: [{ kind: 'qc', label: 'Missing voice tag', message: 'Missing tag [voice storage="s01"]' }],
    }),
  )
  const approve = vi.spyOn(api, 'approveLine').mockResolvedValue({ ...line(1), status: 'approved' })
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(await within(pane).findByText(/Missing voice tag: Missing tag/)).toBeInTheDocument()
  expect(within(screen.getAllByRole('listitem')[0]).getByText('Missing voice tag')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Approve as is' }))
  expect(approve).toHaveBeenCalledWith('s', 1)
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  expect(screen.getByText('1 line the agents left for you')).toBeInTheDocument()
})

test('J and K move selection', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
  page()
  await screen.findAllByRole('listitem')
  await userEvent.keyboard('j')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  await userEvent.keyboard('k')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 1))
})

test('J and K are plain letters while typing in the edit box', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Translation' }), 'jk')
  expect(api.getLineDetail).toHaveBeenCalledTimes(1)
})

test('empty queue shows the plain message', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ accepted: 6, needs_you: 0 }))
  page()
  expect(await screen.findByText('Nothing needs you. 6 lines accepted.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Go to Run' })).toHaveAttribute('href', '/p/s/run')
})

test('edit saves the text, then moves on', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue(line(1))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  const box = screen.getByRole('textbox', { name: 'Translation' })
  expect(box).toHaveValue('Hi')
  await userEvent.clear(box)
  await userEvent.type(box, 'Hello there')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(edit).toHaveBeenCalledWith('s', 1, 'Hello there')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
})

const qcError = { qc_status: 'error' as const, qc_issues: [{ rule: 'TAG_PRESERVATION', message: 'Missing tag [l]', severity: 'error' as const }] }

test('there is no Approve for a line with QC errors: it would ship as the original Japanese', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1, { line: line(1, { translation: 'Hi', ...qcError }) }))
  page()
  expect(await screen.findByRole('button', { name: 'Edit' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Approve as is' })).not.toBeInTheDocument()
  expect(screen.getByText(/Fix the QC errors to approve/)).toBeInTheDocument()
})

test('a save that still has QC errors keeps the line and shows its issues', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id, { line: line(id, { translation: 'Hi', ...qcError }) }))
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Hello', status: 'reviewed', ...qcError }))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  const box = screen.getByRole('textbox', { name: 'Translation' })
  await userEvent.clear(box)
  await userEvent.type(box, 'Hello')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(edit).toHaveBeenCalledWith('s', 1, 'Hello')
  expect(await screen.findByRole('alert')).toHaveTextContent('ships as the original Japanese until fixed: Missing tag [l]')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledTimes(2)) // its issues read again
  expect(api.getLineDetail).not.toHaveBeenCalledWith('s', 2)
  expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hello')
})

test('there is no Approve for a line without a translation', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1, { reasons: ['Translation is empty'] })] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
  page()
  expect(await screen.findByRole('button', { name: 'Edit' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Approve as is' })).not.toBeInTheDocument()
  expect(screen.getByText('Not translated yet')).toBeInTheDocument()
})

test('re-translate reloads the detail and the queue', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const retranslate = vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  expect(retranslate).toHaveBeenCalledWith('s', 1)
  await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledTimes(2))
  await waitFor(() => expect(api.getLines).toHaveBeenCalledTimes(2))
})

test('an orphaned line can only be discarded, and its old translation stays visible', async () => {
  const orphan = line(1, { status: 'orphaned', ordinal: -1, translation: 'Old words', reasons: ['Orphaned'] })
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [orphan] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(
    detail(1, {
      line: orphan,
      reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Its source line disappeared on re-import.' }],
    }),
  )
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue({ ...orphan, translation: null })
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(await within(pane).findByText('Old words')).toBeInTheDocument()
  for (const name of ['Approve as is', 'Edit', 'Re-translate']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  }
  await userEvent.click(screen.getByRole('button', { name: 'Discard translation' }))
  expect(edit).toHaveBeenCalledWith('s', 1, '')
})

test('shows the history with stage, author and time', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [
      {
        stage: 'draft',
        author: 'gpt-x',
        action: 'translated',
        note: 'Tone is too formal',
        text: 'Hi',
        created_at: new Date(Date.now() - 3 * 60_000).toISOString(),
      },
    ],
  })
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(await within(pane).findByText('Tone is too formal')).toBeInTheDocument()
  expect(within(pane).getByText('Draft, gpt-x, 3 minutes ago')).toBeInTheDocument()
})

test('re-translate fetches the history again', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
  const history = vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  await waitFor(() => expect(history).toHaveBeenCalledTimes(2))
  expect(history).toHaveBeenLastCalledWith('s', 1)
})

test('an action that fails says why', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(502, { detail: 'Runner error: timeout' }))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Runner error: timeout')
})

test('a re-translate the server refuses shows its reason', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(409, { detail: 'no draft runner' }))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Could not re-translate the line.')
  expect(alert).toHaveTextContent('no draft runner')
})

test('actions that finish out of order leave neither line in the queue', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 3, items: [line(1), line(2), line(3)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const finish = new Map<number, () => void>()
  vi.spyOn(api, 'approveLine').mockImplementation(
    (_s, id) => new Promise((resolve) => finish.set(id, () => resolve(line(id)))),
  )
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Approve as is' })) // line 1, still in flight
  await userEvent.keyboard('j')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  await userEvent.click(await screen.findByRole('button', { name: 'Approve as is' })) // line 2
  await act(async () => finish.get(2)?.())
  await act(async () => finish.get(1)?.()) // the older request answers last
  const rows = screen.getAllByRole('listitem')
  expect(rows).toHaveLength(1)
  expect(rows[0]).toHaveTextContent('原文3')
  expect(screen.getByText('1 line the agents left for you')).toBeInTheDocument()
})

test('loads more when the window empties but lines remain', async () => {
  const getLines = vi
    .spyOn(api, 'getLines')
    .mockResolvedValueOnce({ total: 2, items: [line(1)] })
    .mockResolvedValue({ total: 1, items: [line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(1))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Approve as is' }))
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  expect(getLines).toHaveBeenCalledTimes(2)
})

test('placeholders in the source show as chips', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1, { source: 'a[[T0]]b' })] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
    detail(id, { line: line(id, { source: 'a[[T0]]b' }) }),
  )
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(within(pane).getByText('[[T0]]')).toHaveClass('font-mono')
  expect(within(screen.getAllByRole('listitem')[0]).getByText('[[T0]]')).toHaveClass('font-mono')
})
