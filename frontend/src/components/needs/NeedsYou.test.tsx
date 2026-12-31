import { beforeEach } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, useParams } from 'react-router'
import { NeedsYouPage } from '../../pages/NeedsYouPage'
import * as api from '../../services/api'
import { detail, historyEntry, line, needsCounts, project } from '../../test/factories'
import type { LastRun, ProjectOut } from '../../types'
import { findToast, mountToaster, toastTone } from '../../test/toast'

/** The page under a data router, which its leave guard needs. `/other` is a page to leave to; `/t` is another project. */
const page = (at = '/s/triage') => {
  const router = createMemoryRouter(
    [
      { path: '/:slug/triage', Component: () => <NeedsYouPage slug={useParams().slug!} /> },
      { path: '/other', element: <p>Other page</p> },
    ],
    { initialEntries: [at] },
  )
  return { ...render(<RouterProvider router={router} />), router }
}

const queue = () => screen.getByRole('region', { name: 'Queue' })

beforeEach(() => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(needsCounts(2))
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
})

const withTranslation = async (_slug: string, id: number) => detail(id, { line: line(id, { translation: 'Hi' }) })

test('Approve and next on an untouched line approves it and selects the next', async () => {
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
  const edit = vi.spyOn(api, 'editLine')
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(await within(pane).findByText(/Missing voice tag: Missing tag/)).toBeInTheDocument()
  expect(within(within(queue()).getAllByRole('listitem')[0]).getByText('Missing voice tag')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  expect(approve).toHaveBeenCalledWith('s', 1)
  expect(edit).not.toHaveBeenCalled()
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  expect(screen.getByText('1 waiting')).toBeInTheDocument()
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

test('J and K are plain letters while typing in the editor', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  await userEvent.type(box, 'jk')
  expect(api.getLineDetail).toHaveBeenCalledTimes(1)
})

test('an empty queue says so, with the accepted lines and the way to Pipeline', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getProject').mockResolvedValue(project({ accepted: 1234, needs_you: 0 }))
  page()
  expect(await screen.findByRole('heading', { level: 2, name: 'Nothing to triage' })).toBeInTheDocument()
  expect(await screen.findByText('1,234 lines accepted')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Go to Pipeline' })).toHaveAttribute('href', '/p/s/pipeline')
  expect(screen.getByRole('button', { name: 'Re-check QC' })).toBeInTheDocument()
})

test('an empty queue of a project with no accepted line shows no zero', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  const read = vi.spyOn(api, 'getProject').mockResolvedValue(project({ accepted: 0, needs_you: 0 }))
  page()
  await screen.findByRole('heading', { level: 2, name: 'Nothing to triage' })
  await act(async () => { await read.mock.results[0].value })
  expect(screen.queryByText(/accepted/)).toBeNull()
})

test('the editor shows the saved translation beside the message window', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
    detail(id, {
      line: line(id, {
        translation: 'Hi',
        preview: { lines: ['Hi'], fits: true, chars_per_line: 60, lines_per_box: 3, longest_row: 2 },
      }),
    }),
  )
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  const textbox = within(pane).getByRole('textbox', { name: 'Translation' })
  expect(textbox).toHaveValue('Hi')
  const row = textbox.closest('.grid')
  expect(row).toHaveClass('@min-[560px]:grid-cols-2')
  expect(row).toHaveClass('grid-cols-1')
  const msg = within(pane).getByTestId('message-text')
  expect(row).toContainElement(msg)
})

test('Approve and next saves an edited translation first, then approves', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const edit = vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Hello there' }))
  const approve = vi.spyOn(api, 'approveLine').mockResolvedValue(line(1, { status: 'approved' }))
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  expect(box).toHaveValue('Hi')
  await userEvent.clear(box)
  await userEvent.type(box, 'Hello there')
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  expect(edit).toHaveBeenCalledWith('s', 1, 'Hello there')
  expect(approve).toHaveBeenCalledWith('s', 1)
  expect(edit.mock.invocationCallOrder[0]).toBeLessThan(approve.mock.invocationCallOrder[0])
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
})

const qcError = { qc_status: 'error' as const, qc_issues: [{ rule: 'TAG_PRESERVATION', message: 'Missing tag [l]', severity: 'error' as const }] }

test('an edit that still has QC errors is saved but not approved', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  let saved = 'Hi'
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
    detail(id, { line: line(id, { translation: id === 1 ? saved : 'Hi', ...qcError }) }),
  )
  const edit = vi.spyOn(api, 'editLine').mockImplementation(async (_s, _id, text) => {
    saved = text
    return line(1, { translation: text, status: 'reviewed', ...qcError })
  })
  const approve = vi.spyOn(api, 'approveLine')
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  await userEvent.clear(box)
  await userEvent.type(box, 'Hello')
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  expect(edit).toHaveBeenCalledWith('s', 1, 'Hello')
  expect(approve).not.toHaveBeenCalled()
  expect(await findToast()).toHaveTextContent('ships as the original Japanese until fixed: Missing tag [l]')
  expect(toastTone()).toBe('warning')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledTimes(2)) // its issues read again
  expect(api.getLineDetail).not.toHaveBeenCalledWith('s', 2)
  expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hello')
})

test('Approve and next waits for the text to change on a QC-error line', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1, { line: line(1, { translation: 'Hi', ...qcError }) }))
  page()
  const btn = await screen.findByRole('button', { name: 'Approve and next' })
  expect(btn).toBeDisabled()
  expect(screen.getByText('Fix the QC errors to approve: until then it ships as Japanese')).toBeInTheDocument()
  const box = screen.getByRole('textbox', { name: 'Translation' })
  await userEvent.type(box, '!')
  expect(btn).toBeEnabled()
  expect(screen.queryByText('Fix the QC errors to approve: until then it ships as Japanese')).not.toBeInTheDocument()
})

test('Approve and next is disabled while the editor is blank', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1, { reasons: ['Translation is empty'] })] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  const btn = within(pane).getByRole('button', { name: 'Approve and next' })
  expect(btn).toBeDisabled()
  expect(within(pane).getByText('Not translated yet')).toBeInTheDocument()
  const box = within(pane).getByRole('textbox', { name: 'Translation' })
  expect(box).toHaveValue('')
  await userEvent.type(box, 'A')
  expect(btn).toBeEnabled()
})

test('Re-translate waits for an unsaved edit, then replaces the saved text', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  let callCount = 0
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => {
    callCount++
    return detail(id, { line: line(id, { translation: callCount > 1 ? 'Fresh' : 'Hi' }) })
  })
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1, { translation: 'Fresh' }))
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  expect(box).toHaveValue('Hi')
  await userEvent.type(box, 'zzz')
  expect(box).toHaveValue('Hizzz')
  expect(screen.getByRole('button', { name: 'Re-translate' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Discard edit' }))
  expect(box).toHaveValue('Hi')
  await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Fresh'))
})

test('an orphaned line has no editor, Approve or Re-translate, and its old translation stays visible', async () => {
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
  for (const name of ['Approve and next', 'Re-translate']) {
    expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  }
  expect(within(pane).queryByRole('textbox', { name: 'Translation' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Discard translation' }))
  expect(edit).toHaveBeenCalledWith('s', 1, '')
})

test('a typed edit survives picking another row and coming back', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
    detail(id, { line: line(id, { translation: id === 1 ? 'First' : 'Second' }) }),
  )
  const edit = vi.spyOn(api, 'editLine')
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  expect(box).toHaveValue('First')
  await userEvent.clear(box)
  await userEvent.type(box, 'Hello')
  expect(box).toHaveValue('Hello')

  // Pick row 2
  const rows = within(queue()).getAllByRole('listitem')
  await userEvent.click(within(rows[1]).getByRole('button'))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Second'))

  // Pick row 1 again
  await userEvent.click(within(rows[0]).getByRole('button'))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hello'))
  expect(edit).not.toHaveBeenCalled()
})

test('a typed edit survives a chip change that keeps the line', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [{ key: 'flag', label: 'Flag', count: 9 }]),
  )
  vi.spyOn(api, 'getLines').mockImplementation((_slug, params) => {
    if (params.reason === 'flag') return Promise.resolve({ total: 9, items: [line(1)] })
    return Promise.resolve({ total: 24, items: [line(1)] })
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  await userEvent.type(box, ' extra')
  expect(box).toHaveValue('Hi extra')

  const chipsGroup = screen.getByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 9' }))
  await waitFor(() => {
    expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hi extra')
  })
})

test('a draft is dropped after Discard edit, Approve and next and Discard translation', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(needsCounts(3))
  let line1Translation = 'Hi'
  vi.spyOn(api, 'getLines').mockResolvedValue({
    total: 3,
    items: [line(1), line(2), line(3, { status: 'orphaned', translation: 'Orphan' })],
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => {
    if (id === 1) return detail(1, { line: line(1, { translation: line1Translation }) })
    if (id === 2) return detail(2, { line: line(2, { translation: 'Two' }) })
    return detail(3, { line: line(3, { status: 'orphaned', translation: 'Orphan' }) })
  })
  vi.spyOn(api, 'retranslateLine').mockImplementation(async () => {
    line1Translation = 'Fresh1'
    return line(1, { translation: 'Fresh1' })
  })
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(2, { status: 'approved' }))
  vi.spyOn(api, 'editLine').mockResolvedValue(line(3, { translation: '' }))

  page()
  // Discard the edit on line 1, then re-translate it:
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  await userEvent.type(box, ' edited')
  expect(box).toHaveValue('Hi edited')
  await userEvent.click(screen.getByRole('button', { name: 'Discard edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Fresh1'))

  // Switch to line 2, type edit, then Approve and next
  const rows = within(queue()).getAllByRole('listitem')
  await userEvent.click(within(rows[1]).getByRole('button'))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Two'))
  const box2 = screen.getByRole('textbox', { name: 'Translation' })
  await userEvent.type(box2, ' edited2')
  expect(box2).toHaveValue('Two edited2')
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))

  // Switch to line 3 (orphan)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Discard translation' })).toBeInTheDocument())
  await userEvent.click(screen.getByRole('button', { name: 'Discard translation' }))

  // Selecting line 1 again shows server's Fresh1, not the old draft
  const remainingRows = within(queue()).getAllByRole('listitem')
  await userEvent.click(within(remainingRows[0]).getByRole('button'))
  await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Fresh1'))
})

test('a failed save inside Approve and next says why', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const edit = vi.spyOn(api, 'editLine').mockRejectedValue(
    new api.ApiError(409, { detail: 're-import needed: the source no longer parses with the parser settings' }),
  )
  const approve = vi.spyOn(api, 'approveLine')
  page()
  const box = await screen.findByRole('textbox', { name: 'Translation' })
  await userEvent.type(box, ' changed')
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  expect(edit).toHaveBeenCalled()
  const alert = await findToast()
  expect(alert).toHaveTextContent('Could not approve the line.')
  expect(alert).toHaveTextContent('re-import needed: the source no longer parses with the parser settings')
  expect(approve).not.toHaveBeenCalled()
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

test('shows the history with stage, author and time', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [
      historyEntry({
        stage: 'draft',
        author: 'gpt-x',
        action: 'translated',
        note: 'Tone is too formal',
        text: 'Hi',
        created_at: new Date(Date.now() - 3 * 60_000).toISOString(),
      }),
    ],
  })
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  const list = await within(pane).findByRole('list', { name: 'History' })
  expect(within(list).getByText('Tone is too formal')).toBeInTheDocument()
  expect(list).toHaveTextContent('Draft, gpt-x, 3 minutes ago')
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
  expect(await findToast()).toHaveTextContent('Runner error: timeout')
})

test('a re-translate the server refuses shows its reason', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(409, { detail: 'no draft runner' }))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  const alert = await findToast()
  expect(alert).toHaveTextContent(`Could not re-translate line ${line(1).ordinal}.`)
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
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' })) // line 1, still in flight
  await userEvent.keyboard('j')
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' })) // line 2
  await act(async () => finish.get(2)?.())
  await act(async () => finish.get(1)?.()) // the older request answers last
  const rows = within(queue()).getAllByRole('listitem')
  expect(rows).toHaveLength(1)
  expect(rows[0]).toHaveTextContent('原文3')
  expect(screen.getByText('1 waiting')).toBeInTheDocument()
})

test('loads more when the window empties but lines remain', async () => {
  const getLines = vi
    .spyOn(api, 'getLines')
    .mockResolvedValueOnce({ total: 2, items: [line(1)] })
    .mockResolvedValue({ total: 1, items: [line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(1))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' }))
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
  expect(within(within(queue()).getAllByRole('listitem')[0]).getByText('[[T0]]')).toHaveClass('font-mono')
})

test('shows All and a chip per group present, hiding a group at 0', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [
      { key: 'flag', label: 'Flag', count: 9 },
      { key: 'tag-problem', label: 'Tag problem', count: 5 },
      { key: 'empty-translation', label: 'Empty translation', count: 0 },
    ]),
  )
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 24, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  const allBtn = within(chipsGroup).getByRole('button', { name: 'All 24' })
  const flagBtn = within(chipsGroup).getByRole('button', { name: 'Flag 9' })
  const tagBtn = within(chipsGroup).getByRole('button', { name: 'Tag problem 5' })
  expect(allBtn).toHaveAttribute('aria-pressed', 'true')
  expect(flagBtn).toHaveAttribute('aria-pressed', 'false')
  expect(tagBtn).toHaveAttribute('aria-pressed', 'false')
  expect(within(chipsGroup).queryByRole('button', { name: /Empty translation/ })).not.toBeInTheDocument()
})

test('a chip asks for its reason only', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [
      { key: 'flag', label: 'Flag', count: 9 },
      { key: 'tag-problem', label: 'Tag problem', count: 5 },
      { key: 'empty-translation', label: 'Empty translation', count: 0 },
    ]),
  )
  const getLines = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 24, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  const flagBtn = within(chipsGroup).getByRole('button', { name: 'Flag 9' })
  await userEvent.click(flagBtn)
  expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true, reason: 'flag' })
  expect(flagBtn).toHaveAttribute('aria-pressed', 'true')
  const allBtn = within(chipsGroup).getByRole('button', { name: 'All 24' })
  await userEvent.click(allBtn)
  expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true })
})

test('a chip change keeps the selected line when it is still listed', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [{ key: 'flag', label: 'Flag', count: 9 }]),
  )
  vi.spyOn(api, 'getLines')
    .mockResolvedValueOnce({ total: 3, items: [line(1), line(2), line(3)] })
    .mockResolvedValueOnce({ total: 2, items: [line(2), line(3)] })
  const detailSpy = vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  await userEvent.keyboard('j')
  await waitFor(() => expect(detailSpy).toHaveBeenLastCalledWith('s', 2))
  detailSpy.mockClear()
  const chipsGroup = screen.getByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 9' }))
  await waitFor(() => {
    const rows = within(queue()).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
  })
  expect(detailSpy).not.toHaveBeenCalledWith('s', 1)
  expect(detailSpy).not.toHaveBeenCalledWith('s', 3)
  const rows = within(queue()).getAllByRole('listitem')
  expect(within(rows[0]).getByRole('button')).toHaveAttribute('aria-current', 'true')
})

test('a chip change selects the first line when previous selection is not in the list', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [{ key: 'flag', label: 'Flag', count: 9 }]),
  )
  vi.spyOn(api, 'getLines')
    .mockResolvedValueOnce({ total: 3, items: [line(1), line(2), line(3)] })
    .mockResolvedValueOnce({ total: 1, items: [line(1)] })
  const detailSpy = vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  await userEvent.keyboard('j')
  await userEvent.keyboard('j')
  await waitFor(() => expect(detailSpy).toHaveBeenLastCalledWith('s', 3))
  const chipsGroup = screen.getByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 9' }))
  await waitFor(() => expect(detailSpy).toHaveBeenLastCalledWith('s', 1))
})

test('Approve moves to the next line of the filtered list', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [{ key: 'flag', label: 'Flag', count: 2 }]),
  )
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(2), line(3)] })
  const detailSpy = vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(2))
  page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 2' }))
  await screen.findByRole('region', { name: 'Line detail' })
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  await waitFor(() => expect(detailSpy).toHaveBeenLastCalledWith('s', 3))
  expect(screen.getByText('1 waiting')).toBeInTheDocument()
})

test('the counts are read again after a line leaves', async () => {
  const countsSpy = vi.spyOn(api, 'getNeedsCounts')
    .mockResolvedValueOnce(needsCounts(9, [{ key: 'flag', label: 'Flag', count: 9 }]))
    .mockResolvedValueOnce(needsCounts(8, [{ key: 'flag', label: 'Flag', count: 8 }]))
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(1))
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  expect(await screen.findByRole('button', { name: 'Flag 9' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))
  expect(await screen.findByRole('button', { name: 'Flag 8' })).toBeInTheDocument()
  expect(countsSpy).toHaveBeenCalledTimes(2)
})

test('the counts are read again after a re-translate', async () => {
  const countsSpy = vi.spyOn(api, 'getNeedsCounts')
    .mockResolvedValueOnce(needsCounts(9, [{ key: 'flag', label: 'Flag', count: 9 }]))
    .mockResolvedValueOnce(needsCounts(8, [{ key: 'flag', label: 'Flag', count: 8 }]))
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  expect(await screen.findByRole('button', { name: 'Flag 9' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
  expect(await screen.findByRole('button', { name: 'Flag 8' })).toBeInTheDocument()
  expect(countsSpy).toHaveBeenCalledTimes(2)
})

describe('glossary lines by term', () => {
  const glossary = { key: 'glossary', label: 'Glossary', count: 3 }
  const nii = { term: '兄さん', count: 2, entry_id: 7, target: 'Nii-san', category: 'person' as const }
  const engawa = { term: '縁側', count: 1, entry_id: null, target: null, category: null }
  const fiance = { term: '許嫁', count: 1, entry_id: 8, target: 'fiancé', category: 'concept' as const }
  const term = () => screen.getByRole('combobox', { name: 'Term' })
  const show = (at?: string) => {
    vi.spyOn(api, 'getNeedsCounts').mockResolvedValue({ ...needsCounts(4, [glossary, { key: 'flag', label: 'Flag', count: 1 }]), terms: [nii, engawa, fiance] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const getLines = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    return { ...page(at), getLines }
  }

  test('the Glossary chip offers its terms, the biggest first, and the other chips do not', async () => {
    show()
    await screen.findByRole('button', { name: 'Glossary 3' })
    expect(screen.queryByRole('combobox', { name: 'Term' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Glossary 3' }))
    expect(within(term()).getAllByRole('option').map((o) => o.textContent)).toEqual(['All terms', '2 兄さん: Nii-san', '1 縁側', '1 許嫁: fiancé'])
    await userEvent.click(screen.getByRole('button', { name: 'Flag 1' }))
    expect(screen.queryByRole('combobox', { name: 'Term' })).not.toBeInTheDocument()
  })

  test('a term asks for its lines only and stands in the address; All terms and another chip let it go', async () => {
    const { getLines, router } = show()
    await userEvent.click(await screen.findByRole('button', { name: 'Glossary 3' }))
    await userEvent.selectOptions(term(), '兄さん')
    expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true, reason: 'glossary', term: '兄さん' })
    expect(new URLSearchParams(router.state.location.search).get('term')).toBe('兄さん')
    await userEvent.selectOptions(term(), 'All terms')
    expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true, reason: 'glossary' })
    await userEvent.selectOptions(term(), '兄さん')
    await userEvent.click(screen.getByRole('button', { name: 'Flag 1' }))
    expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true, reason: 'flag' })
    expect(router.state.location.search).toBe('?reason=flag')
  })

  test('the address opens the page on its term, so Back from the glossary keeps the place', async () => {
    const { getLines } = show('/s/triage?reason=glossary&term=兄さん')
    await waitFor(() => expect(term()).toHaveValue('兄さん'))
    expect(getLines.mock.calls.every(([, params]) => params.term === '兄さん')).toBe(true)
  })

  test('a term whose lines are done falls back to all terms, still under Glossary', async () => {
    const { getLines } = show('/s/triage?reason=glossary&term=昔')
    await waitFor(() => expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true, reason: 'glossary' }))
    expect(term()).toHaveValue('')
    expect(screen.getByRole('button', { name: 'Glossary 3' })).toHaveAttribute('aria-pressed', 'true')
  })

  test('a reason the address got wrong falls back to All, though its lines cannot be read', async () => {
    const { getLines } = show('/s/triage?reason=nope')
    getLines.mockImplementation((_slug, params) =>
      params.reason ? Promise.reject(new api.ApiError(422, 'unknown reason')) : Promise.resolve({ total: 1, items: [line(1)] }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'All 4' })).toHaveAttribute('aria-pressed', 'true'))
    expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true })
  })

  test('a glossary reason links to its entry on the tab that lists it, and one with no entry does not', async () => {
    show()
    const reason = (key: string) => ({ kind: 'qc' as const, label: 'Glossary', message: `Glossary: ${key} should be X`, rule: 'GLOSSARY_CONSISTENCY', key, severity: 'warning' as const })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id, { reasons: [reason('兄さん'), reason('縁側'), reason('許嫁')] }))
    expect(await screen.findByRole('link', { name: 'Open in Glossary: 許嫁' })).toHaveAttribute('href', '/p/s/reference?tab=glossary&item=e8')
    expect(screen.getByRole('link', { name: 'Open in Characters: 兄さん' })).toHaveAttribute('href', '/p/s/reference?tab=characters&item=e7')
    expect(screen.queryByRole('link', { name: /縁側/ })).not.toBeInTheDocument()
  })
})

test('a group that empties falls back to All, and stays there', async () => {
  vi.spyOn(api, 'getNeedsCounts')
    .mockResolvedValueOnce(needsCounts(1, [{ key: 'flag', label: 'Flag', count: 1 }]))
    .mockResolvedValueOnce(needsCounts(5, [{ key: 'tag-problem', label: 'Tag problem', count: 5 }]))
    .mockResolvedValueOnce(needsCounts(6, [{ key: 'flag', label: 'Flag', count: 1 }, { key: 'tag-problem', label: 'Tag problem', count: 5 }]))

  const getLines = vi.spyOn(api, 'getLines').mockImplementation((_slug, params) => {
    if (params.reason === 'flag') return Promise.resolve({ total: 1, items: [line(1, { reasons: ['Flag'] })] })
    return Promise.resolve({ total: 5, items: [line(2)] })
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'approveLine').mockResolvedValue(line(1))

  page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 1' }))
  await screen.findByRole('region', { name: 'Line detail' })

  // Approve last line in Flag group
  await userEvent.click(screen.getByRole('button', { name: 'Approve and next' }))

  // Second counts has no Flag chip; falls back to All
  await waitFor(() => {
    expect(getLines).toHaveBeenLastCalledWith('s', { needs_you: true })
  })
  const allBtn = await screen.findByRole('button', { name: 'All 5' })
  expect(allBtn).toHaveAttribute('aria-pressed', 'true')
  expect(within(queue()).getByText('原文2')).toBeInTheDocument()
  expect(screen.queryByText(/Nothing to triage/)).not.toBeInTheDocument()

  // Trigger a third counts answer that has Flag again
  // (e.g. re-translate line 2 bumps countReads)
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(2))
  await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
  await screen.findByRole('button', { name: 'Flag 1' })
  expect(screen.getByRole('button', { name: 'All 6' })).toHaveAttribute('aria-pressed', 'true')
})

test('the slower reply of an earlier chip does not replace the later one', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [
      { key: 'flag', label: 'Flag', count: 9 },
      { key: 'tag-problem', label: 'Tag problem', count: 5 },
    ]),
  )
  let resolveFlag!: (val: { total: number; items: any[] }) => void
  let resolveTag!: (val: { total: number; items: any[] }) => void
  const flagPromise = new Promise<{ total: number; items: any[] }>((res) => { resolveFlag = res })
  const tagPromise = new Promise<{ total: number; items: any[] }>((res) => { resolveTag = res })

  vi.spyOn(api, 'getLines').mockImplementation((_slug, params) => {
    if (params.reason === 'flag') return flagPromise
    if (params.reason === 'tag-problem') return tagPromise
    return Promise.resolve({ total: 24, items: [line(1)] })
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)

  page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 9' }))
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Tag problem 5' }))

  await act(async () => {
    resolveTag({ total: 5, items: [line(20, { source: 'Tag line' })] })
  })
  await act(async () => {
    resolveFlag({ total: 9, items: [line(10, { source: 'Flag line' })] })
  })

  expect(screen.getByText('Tag line')).toBeInTheDocument()
  expect(screen.queryByText('Flag line')).not.toBeInTheDocument()
})

test('counts that fail leave All only and say so', async () => {
  vi.spyOn(api, 'getNeedsCounts').mockRejectedValue(new Error('Network error'))
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
  const detailSpy = vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  page()
  await screen.findByRole('region', { name: 'Queue' })
  expect(screen.getByText('Could not load the reason counts.')).toBeInTheDocument()
  const chipsGroup = screen.getByRole('group', { name: 'Filter by reason' })
  const buttons = within(chipsGroup).getAllByRole('button')
  expect(buttons).toHaveLength(1)
  expect(buttons[0]).toHaveTextContent('All 2')
  const rows = within(queue()).getAllByRole('listitem')
  await userEvent.click(within(rows[1]).getByRole('button'))
  await waitFor(() => expect(detailSpy).toHaveBeenLastCalledWith('s', 2))
})

test('the header counts the whole queue while a chip filters', async () => {
  const countsSpy = vi.spyOn(api, 'getNeedsCounts').mockResolvedValue(
    needsCounts(24, [{ key: 'flag', label: 'Flag', count: 9 }]),
  )
  vi.spyOn(api, 'getLines').mockImplementation((_slug, params) => {
    if (params.reason === 'flag') return Promise.resolve({ total: 9, items: [line(1)] })
    return Promise.resolve({ total: 24, items: [line(1)] })
  })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  const { unmount } = page()
  const chipsGroup = await screen.findByRole('group', { name: 'Filter by reason' })
  await userEvent.click(within(chipsGroup).getByRole('button', { name: 'Flag 9' }))
  expect(await screen.findByText('9 waiting')).toBeInTheDocument()
  expect(screen.queryByText(/the agents could not settle/)).toBeNull()

  unmount()
  countsSpy.mockResolvedValue(needsCounts(1))
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  page()
  expect(await screen.findByText('1 waiting')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Triage' })).toBeInTheDocument()
  expect(screen.queryByText(/the agents could not settle/)).toBeNull()
})

test('a reload keeps the queue scroll region', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
  page()
  await screen.findByRole('region', { name: 'Line detail' })
  const regionBefore = queue()
  await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
  await waitFor(() => expect(api.retranslateLine).toHaveBeenCalled())
  const regionAfter = queue()
  expect(regionBefore).toBe(regionAfter)
})

describe('the detail card', () => {
  test('header shows file_path, line ordinal and capitalized line_type, Dialogue with speaker, reason Pill, or orphan file only', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { file_path: 'scenario/first.ks', ordinal: 1, line_type: 'narration' }),
        reasons: [
          { kind: 'flag', label: 'Flag', message: 'Flagged line' },
          { kind: 'qc', label: 'Missing voice tag', message: 'Missing tag' },
        ],
      }),
    )
    const { unmount } = page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    expect(within(pane).getByRole('heading', { level: 2, name: 'scenario/first.ks, line 1' })).toBeInTheDocument()
    expect(within(pane).getByText('Narration')).toBeInTheDocument()
    const headerPill = within(pane).getByText('Flag')
    expect(headerPill).toBeInTheDocument()
    unmount()

    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { file_path: 'scenario/first.ks', ordinal: 1, line_type: 'dialogue', speaker_raw: '愛乃亜' }),
        reasons: [],
      }),
    )
    const render2 = page()
    const pane2 = await screen.findByRole('region', { name: 'Line detail' })
    expect(within(pane2).getByText('Dialogue, 愛乃亜')).toBeInTheDocument()
    expect(within(pane2).queryByText('Flag')).not.toBeInTheDocument()
    render2.unmount()

    const orphan = line(1, { status: 'orphaned', ordinal: -1, file_path: 'scenario/orphan.ks' })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: orphan,
        reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Disappeared' }],
      }),
    )
    page()
    const pane3 = await screen.findByRole('region', { name: 'Line detail' })
    expect(within(pane3).getByRole('heading', { level: 2, name: 'scenario/orphan.ks' })).toBeInTheDocument()
  })

  test('body region has tabindex="0", class @container, contains headings/groups, not buttons, and a failure shows as a toast outside the pane', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi' }),
        reasons: [
          { kind: 'qc', label: 'Missing voice tag', message: 'Tag error' },
          { kind: 'flag', label: 'Flag', message: 'Need check' },
        ],
      }),
    )
    vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(500, { detail: 'Server exploded' }))

    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })

    const body = within(pane).getByRole('region', { name: 'Detail body' })
    expect(body).toHaveAttribute('tabindex', '0')
    expect(body.className).toContain('@container')

    expect(within(body).getByRole('heading', { name: "Why it's here" })).toBeInTheDocument()
    expect(within(body).getByRole('group', { name: 'Context' })).toBeInTheDocument()
    expect(within(body).getByRole('heading', { name: 'History' })).toBeInTheDocument()
    expect(await within(body).findByText('No history yet')).toBeInTheDocument()

    expect(within(body).queryByRole('button', { name: 'Approve and next' })).not.toBeInTheDocument()
    expect(within(body).queryByRole('button', { name: 'Re-translate' })).not.toBeInTheDocument()

    const voiceLi = within(body).getByText(/Missing voice tag: Tag error/).closest('li')
    expect(voiceLi).toHaveClass('border-crimson')
    const flagLi = within(body).getByText(/Flag: Need check/).closest('li')
    expect(flagLi).toHaveClass('border-ochre')

    await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
    const alert = await findToast()
    expect(alert).toHaveTextContent('Server exploded')
    expect(pane.contains(alert)).toBe(false)
  })

  test('a reload (re-translate) keeps the same body element (toBe)', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))

    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    const bodyBefore = within(pane).getByRole('region', { name: 'Detail body' })
    await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
    await waitFor(() => expect(api.retranslateLine).toHaveBeenCalled())
    const bodyAfter = within(pane).getByRole('region', { name: 'Detail body' })
    expect(bodyBefore).toBe(bodyAfter)
  })
})

describe('Ctrl+Enter and Alt+R keyboard shortcuts', () => {
  test('the line behind the Re-check QC popup takes no shortcut', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({ checked: 2, would_send_back: 1, by_reason: { Glossary: 1 }, samples: [] })
    const approve = vi.spyOn(api, 'approveLine').mockResolvedValue({ ...line(1), status: 'approved' })
    const retranslate = vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))
    await screen.findByRole('dialog')

    await userEvent.keyboard('j{Control>}{Enter}{/Control}{Alt>}r{/Alt}')
    expect(approve).not.toHaveBeenCalled()
    expect(retranslate).not.toHaveBeenCalled()
    expect(api.getLineDetail).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(approve).toHaveBeenCalledWith('s', 1)
  })

  test('Ctrl+Enter approves the selected line and moves on', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const approve = vi.spyOn(api, 'approveLine').mockResolvedValue({ ...line(1), status: 'approved' })
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(approve).toHaveBeenCalledWith('s', 1)
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
  })

  test('Ctrl+Enter inside the editor saves the typed text, then approves', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const edit = vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Hello' }))
    const approve = vi.spyOn(api, 'approveLine').mockResolvedValue({ ...line(1), status: 'approved' })
    page()
    const box = await screen.findByRole('textbox', { name: 'Translation' })
    await userEvent.clear(box)
    await userEvent.type(box, 'Hello')
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(edit).toHaveBeenCalledWith('s', 1, 'Hello')
    expect(approve).toHaveBeenCalledWith('s', 1)
  })

  test('Alt+R re-translates the selected line', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const retranslate = vi.spyOn(api, 'retranslateLine').mockResolvedValue(line(1))
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Alt>}r{/Alt}')
    expect(retranslate).toHaveBeenCalledWith('s', 1)
    await waitFor(() => expect(api.getLineDetail).toHaveBeenCalledTimes(2))
  })

  test('Ctrl+Enter pressed twice approves once', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    let resolveApprove!: (val: any) => void
    const pending = new Promise((resolve) => {
      resolveApprove = resolve
    })
    const approve = vi.spyOn(api, 'approveLine').mockImplementation(() => pending as any)
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Control>}{Enter}{Enter}{/Control}')
    expect(approve).toHaveBeenCalledTimes(1)
    await act(async () => {
      resolveApprove({ ...line(1), status: 'approved' })
    })
  })

  test('the keys do nothing when the button is disabled, while busy, or for an orphan', async () => {
    const approve = vi.spyOn(api, 'approveLine')
    const edit = vi.spyOn(api, 'editLine')
    const retranslate = vi.spyOn(api, 'retranslateLine')

    // 1. Unedited QC error line
    vi.spyOn(api, 'getLines').mockResolvedValue({
      total: 1,
      items: [line(1, { translation: 'Hi', qc_status: 'error', qc_issues: [{ code: 'c', message: 'err' }] })],
    })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', qc_status: 'error', qc_issues: [{ code: 'c', message: 'err' }] }),
      }),
    )
    const render1 = page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(approve).not.toHaveBeenCalled()
    expect(edit).not.toHaveBeenCalled()
    render1.unmount()

    // 2. Line without translation
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(2, { translation: '' })] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(2, { line: line(2, { translation: '' }) }))
    const render2 = page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(approve).not.toHaveBeenCalled()
    render2.unmount()

    // 3. Orphan
    const orphan = line(3, { status: 'orphaned', ordinal: -1, file_path: 'scenario/orphan.ks' })
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [orphan] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(3, { line: orphan, reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Disappeared' }] }),
    )
    const render3 = page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    await userEvent.keyboard('{Alt>}r{/Alt}')
    expect(approve).not.toHaveBeenCalled()
    expect(retranslate).not.toHaveBeenCalled()
    expect(edit).not.toHaveBeenCalled()
    render3.unmount()

    // 4. While re-translate is pending
    let resolveRetranslate!: (val: any) => void
    const retranslatePending = new Promise((resolve) => {
      resolveRetranslate = resolve
    })
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(4)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    retranslate.mockImplementation(() => retranslatePending as any)
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.keyboard('{Alt>}r{/Alt}')
    expect(retranslate).toHaveBeenCalledWith('s', 4)
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(approve).not.toHaveBeenCalled()
    await act(async () => {
      resolveRetranslate(line(4))
    })
  })

  test('the detail pane shows no key hint', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const { unmount } = page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })


    const hintText = 'Ctrl+Enter approves, Alt+R re-translates, Alt+Q auto-fixes'
    expect(within(pane).queryByText(hintText)).not.toBeInTheDocument()

    unmount()

    const orphan = line(3, { status: 'orphaned', ordinal: -1 })
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [orphan] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(3, { line: orphan, reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Disappeared' }] }),
    )
    page()
    await screen.findByRole('region', { name: 'Line detail' })
    expect(screen.queryByText(hintText)).not.toBeInTheDocument()
  })

  test('a drafted line with a Too long for box reason shows Dismiss, clicking it calls dismissQcIssue and reads queue and counts again', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({
      total: 1,
      items: [line(1, { status: 'drafted', translation: 'Long line text' })],
    })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
      detail(id, {
        line: line(id, { status: 'drafted', translation: 'Long line text', qc_status: 'warning' }),
        reasons: [
          {
            kind: 'qc',
            label: 'Too long for box',
            message: 'Wraps to 4 lines, the box holds 3',
            rule: 'BOX_OVERFLOW',
            key: '',
            severity: 'warning',
          },
        ],
      }),
    )
    const dismissSpy = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(
      line(1, { status: 'drafted', translation: 'Long line text', qc_status: 'clean', qc_issues: [] }),
    )

    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    const dismissBtn = await within(pane).findByRole('button', { name: 'Dismiss: Wraps to 4 lines, the box holds 3' })
    expect(dismissBtn).toBeInTheDocument()

    const initialLinesCalls = vi.mocked(api.getLines).mock.calls.length
    const initialCountsCalls = vi.mocked(api.getNeedsCounts).mock.calls.length

    await userEvent.click(dismissBtn)

    expect(dismissSpy).toHaveBeenCalledWith('s', 1, 'BOX_OVERFLOW', '')
    await waitFor(() => {
      expect(api.getLines).toHaveBeenCalledTimes(initialLinesCalls + 1)
      expect(api.getNeedsCounts).toHaveBeenCalledTimes(initialCountsCalls + 1)
    })
  })

  test('Fix is disabled while the editor holds unsaved text', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({
      total: 1,
      items: [line(1, { status: 'drafted', translation: 'Hello。' })],
    })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
      detail(id, {
        line: line(id, { status: 'drafted', translation: 'Hello。', qc_status: 'warning' }),
        reasons: [
          {
            kind: 'qc',
            label: 'Punctuation',
            message: 'Non-ASCII punctuation: 。',
            rule: 'JP_PUNCTUATION',
            key: '',
            severity: 'warning',
          },
        ],
      }),
    )

    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    const fixBtn = await within(pane).findByRole('button', { name: 'Fix punctuation' })
    expect(fixBtn).toBeEnabled()

    const editor = within(pane).getByRole('textbox', { name: 'Translation' })
    await userEvent.type(editor, ' unsaved edit')

    expect(fixBtn).toBeDisabled()
  })

  test('the panel is present when the queue is empty and when it is not', async () => {
    // 1. Not empty
    vi.spyOn(api, 'getLines').mockResolvedValue({
      total: 1,
      items: [line(1, { status: 'drafted', translation: 'Hello' })],
    })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
    const { unmount } = page()
    expect(await screen.findByRole('button', { name: 'Re-check QC' })).toBeInTheDocument()
    unmount()

    // 2. Empty
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
    page()
    expect(await screen.findByRole('button', { name: 'Re-check QC' })).toBeInTheDocument()
  })

  test('after apply the queue is read again', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({
      total: 1,
      items: [line(1, { status: 'drafted', translation: 'Hello' })],
    })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({
      checked: 10,
      would_send_back: 0,
      by_reason: {},
      samples: [],
    })
    vi.spyOn(api, 'applyQcRecheck').mockResolvedValue({
      checked: 10,
      sent_back: 0,
      by_reason: {},
    })

    page()
    const recheckBtn = await screen.findByRole('button', { name: 'Re-check QC' })
    const initialLinesCalls = vi.mocked(api.getLines).mock.calls.length
    const initialCountsCalls = vi.mocked(api.getNeedsCounts).mock.calls.length
    const initialProjectCalls = vi.mocked(api.getProject).mock.calls.length

    await userEvent.click(recheckBtn)

    await waitFor(() => {
      expect(api.getLines).toHaveBeenCalledTimes(initialLinesCalls + 1)
      expect(api.getNeedsCounts).toHaveBeenCalledTimes(initialCountsCalls + 1)
      expect(api.getProject).toHaveBeenCalledTimes(initialProjectCalls + 1)
    })
  })
})

describe('Re-check QC on the page', () => {
  const lastRun = (status: LastRun['status']): LastRun => ({
    id: 1,
    status,
    created_at: '2026-10-22T00:00:00Z',
    finished_at: null,
  })
  const oneLine = () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
  }

  test.each([
    ['running', true],
    ['queued', true],
    ['paused', true],
    ['done', false],
  ] as const)('a last run that is %s makes the button disabled: %s', async (status, disabled) => {
    oneLine()
    vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { last_run: lastRun(status) }))
    page()
    const button = await screen.findByRole('button', { name: 'Re-check QC' })
    await waitFor(() =>
      disabled ? expect(button).toBeDisabled() : expect(api.getProject).toHaveBeenCalled(),
    )
    if (!disabled) expect(button).toBeEnabled()
  })

  test('no run at all leaves the button enabled', async () => {
    oneLine()
    page()
    expect(await screen.findByRole('button', { name: 'Re-check QC' })).toBeEnabled()
  })

  test('while a run is active the project is read every 5 seconds and the button enables when the run ends', async () => {
    vi.useFakeTimers()
    try {
      oneLine()
      const read = vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { last_run: lastRun('running') }))
      page()
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0)
      })
      const button = screen.getByRole('button', { name: 'Re-check QC' })
      expect(button).toBeDisabled()
      const readsAtStart = read.mock.calls.length

      await act(async () => {
        await vi.advanceTimersByTimeAsync(4_900)
      })
      expect(read).toHaveBeenCalledTimes(readsAtStart)
      expect(button).toBeDisabled()

      read.mockResolvedValue(project({}, { last_run: lastRun('done') }))
      await act(async () => {
        await vi.advanceTimersByTimeAsync(200)
      })
      expect(read).toHaveBeenCalledTimes(readsAtStart + 1)
      expect(button).toBeEnabled()

      // The poll stops once the run is over.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(20_000)
      })
      expect(read).toHaveBeenCalledTimes(readsAtStart + 1)
    } finally {
      vi.useRealTimers()
    }
  })

  test('the poll stops when the page is left', async () => {
    vi.useFakeTimers()
    try {
      oneLine()
      const read = vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { last_run: lastRun('running') }))
      const { unmount } = page()
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0)
      })
      const readsAtUnmount = read.mock.calls.length
      unmount()
      await act(async () => {
        await vi.advanceTimersByTimeAsync(20_000)
      })
      expect(read).toHaveBeenCalledTimes(readsAtUnmount)
    } finally {
      vi.useRealTimers()
    }
  })

  test('a project read that arrives after a change of project is ignored', async () => {
    oneLine()
    let resolveOld!: (value: ProjectOut) => void
    vi.spyOn(api, 'getProject').mockImplementation((slug) =>
      slug === 's'
        ? new Promise((resolve) => {
            resolveOld = resolve
          })
        : Promise.resolve(project({}, { last_run: lastRun('done') })),
    )
    const view = page()
    await screen.findByRole('button', { name: 'Re-check QC' })

    await act(() => view.router.navigate('/t/triage'))
    await waitFor(() => expect(api.getProject).toHaveBeenCalledWith('t'))
    await act(async () => {
      resolveOld(project({}, { last_run: lastRun('running') }))
    })

    expect(screen.getByRole('button', { name: 'Re-check QC' })).toBeEnabled()
  })

  test('a project read that fails leaves the button enabled and shows no QC note', async () => {
    oneLine()
    vi.spyOn(api, 'getProject').mockRejectedValue(new Error('network'))
    page()
    expect(await screen.findByRole('button', { name: 'Re-check QC' })).toBeEnabled()
    expect(api.getProject).toHaveBeenCalled()
    expect(screen.queryByText(/QC sent|QC note/)).toBeNull()
  })

  test('a preview on screen does not survive a change of project', async () => {
    oneLine()
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({
      checked: 10,
      would_send_back: 2,
      by_reason: { Glossary: 2 },
      samples: [],
    })
    const applySpy = vi.spyOn(api, 'applyQcRecheck')
    const view = page()
    await userEvent.click(await screen.findByRole('button', { name: 'Re-check QC' }))
    expect(await screen.findByRole('button', { name: 'Move 2 lines to Triage' })).toBeInTheDocument()

    await act(() => view.router.navigate('/t/triage'))
    await waitFor(() => expect(api.getProject).toHaveBeenCalledWith('t'))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(applySpy).not.toHaveBeenCalled()
  })
})

describe('leaving Triage', () => {
  const open = async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
    const view = page()
    return { ...view, box: await screen.findByRole('textbox', { name: 'Translation' }) }
  }

  test('with an unsaved edit it asks first: Stay keeps the text, Discard leaves', async () => {
    const { router, box } = await open()
    await userEvent.type(box, ' more')
    await act(() => router.navigate('/other'))
    expect(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
    expect(box).toHaveValue('Hi more')
    await act(() => router.navigate('/other'))
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(await screen.findByText('Other page')).toBeInTheDocument()
  })

  test('without one it just leaves', async () => {
    const { router, box } = await open()
    await userEvent.type(box, 'x')
    await userEvent.type(box, '{Backspace}') // the saved text again: nothing to lose
    await act(() => router.navigate('/other'))
    expect(await screen.findByText('Other page')).toBeInTheDocument()
  })
})

describe('QC actions in the detail', () => {
  const boxReason = {
    kind: 'qc' as const,
    label: 'Too long for box',
    message: 'Wraps to 4 lines, the box holds 3',
    rule: 'BOX_OVERFLOW',
    key: '',
    severity: 'warning' as const,
  }
  const punctuationReason = {
    kind: 'qc' as const,
    label: 'Punctuation',
    message: 'Non-ASCII punctuation: 。',
    rule: 'JP_PUNCTUATION',
    key: '',
    severity: 'warning' as const,
  }
  const glossaryReason = {
    kind: 'qc' as const,
    label: 'Glossary',
    message: 'Uses "brother" for 兄さん',
    rule: 'GLOSSARY_CONSISTENCY',
    key: '兄さん',
    severity: 'warning' as const,
  }
  const warnedLine = (id: number) => line(id, { status: 'drafted', translation: 'Hi', qc_status: 'warning' })
  const showLines = (reasons: (typeof boxReason)[], overrides: Partial<ReturnType<typeof line>> = {}) => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) =>
      detail(id, { line: { ...warnedLine(id), ...overrides }, reasons }),
    )
  }

  test('while Dismiss is in flight Approve and Re-translate and both shortcuts do nothing', async () => {
    showLines([boxReason])
    let resolveDismiss!: (value: ReturnType<typeof line>) => void
    vi.spyOn(api, 'dismissQcIssue').mockReturnValue(
      new Promise((resolve) => {
        resolveDismiss = resolve
      }),
    )
    const approve = vi.spyOn(api, 'approveLine')
    const retranslate = vi.spyOn(api, 'retranslateLine')
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })

    await userEvent.click(await within(pane).findByRole('button', { name: /^Dismiss/ }))

    expect(within(pane).getByRole('button', { name: 'Approve and next' })).toBeDisabled()
    expect(within(pane).getByRole('button', { name: 'Re-translate' })).toBeDisabled()
    await userEvent.keyboard('{Alt>}r{/Alt}')
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    expect(retranslate).not.toHaveBeenCalled()
    expect(approve).not.toHaveBeenCalled()

    await act(async () => {
      resolveDismiss(warnedLine(1))
    })
    await waitFor(() => expect(within(pane).getByRole('button', { name: 'Re-translate' })).toBeEnabled())
  })

  test('while Fix is in flight the other issue cannot be dismissed', async () => {
    showLines([punctuationReason, boxReason])
    vi.spyOn(api, 'fixPunctuation').mockReturnValue(new Promise(() => {}))
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })

    await userEvent.click(await within(pane).findByRole('button', { name: 'Fix punctuation' }))

    expect(within(pane).getByRole('button', { name: `Dismiss: ${boxReason.message}` })).toBeDisabled()
    expect(within(pane).getByRole('button', { name: `Dismiss: ${punctuationReason.message}` })).toBeDisabled()
  })

  test('an unsaved edit holds Fix and Dismiss with a reason, and discarding it frees both', async () => {
    showLines([punctuationReason])
    const dismiss = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(warnedLine(1))
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    await userEvent.type(await within(pane).findByRole('textbox', { name: 'Translation' }), ' more')

    const fix = within(pane).getByRole('button', { name: 'Fix punctuation' })
    expect(fix).toBeDisabled()
    expect(fix).toHaveAttribute('title', 'Approve or discard your edit first')
    const dismissButton = within(pane).getByRole('button', { name: `Dismiss: ${punctuationReason.message}` })
    expect(dismissButton).toBeDisabled()
    expect(dismissButton).toHaveAttribute('title', 'Approve or discard your edit first')

    await userEvent.click(within(pane).getByRole('button', { name: 'Discard edit' }))
    expect(fix).toBeEnabled()
    await userEvent.click(dismissButton)
    expect(dismiss).toHaveBeenCalledWith('s', 1, 'JP_PUNCTUATION', '')
  })

  test('Fix has no tooltip while it is enabled', async () => {
    showLines([punctuationReason])
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    expect(await within(pane).findByRole('button', { name: 'Fix punctuation' })).not.toHaveAttribute('title')
  })

  test('each Dismiss is named after its issue and a glossary issue sends its key', async () => {
    showLines([boxReason, glossaryReason])
    const dismiss = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(warnedLine(1))
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })

    expect(await within(pane).findAllByRole('button', { name: /^Dismiss/ })).toHaveLength(2)
    await userEvent.click(within(pane).getByRole('button', { name: `Dismiss: ${glossaryReason.message}` }))

    expect(dismiss).toHaveBeenCalledWith('s', 1, 'GLOSSARY_CONSISTENCY', '兄さん')
  })

  test('an orphaned line that kept QC issues shows no actions', async () => {
    const orphan = line(3, { status: 'orphaned', ordinal: -1, translation: 'Hi', qc_status: 'warning' })
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [orphan] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(3, {
        line: orphan,
        reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Disappeared' }, punctuationReason, boxReason],
      }),
    )
    page()
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    expect(await within(pane).findByText(/Wraps to 4 lines/)).toBeInTheDocument()
    expect(within(pane).queryByRole('button', { name: /^Dismiss/ })).not.toBeInTheDocument()
    expect(within(pane).queryByRole('button', { name: 'Fix punctuation' })).not.toBeInTheDocument()
  })
})

describe('switching without a blink', () => {
  test('selecting another row keeps the previous line on screen until the next detail arrives', async () => {
    vi.spyOn(api, 'getLines').mockResolvedValue({ total: 2, items: [line(1), line(2)] })
    let finish!: (value: ReturnType<typeof detail>) => void
    vi.spyOn(api, 'getLineDetail').mockImplementation((_s, id) =>
      id === 1
        ? Promise.resolve(detail(1, { line: line(1, { file_path: 'a.ks' }) }))
        : new Promise((resolve) => (finish = resolve)),
    )
    page()
    await screen.findByRole('heading', { level: 2, name: 'a.ks, line 1' })

    await userEvent.keyboard('j')
    await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith('s', 2))
    expect(screen.getByRole('heading', { level: 2, name: 'a.ks, line 1' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Line detail' })).toHaveAttribute('aria-busy', 'true')

    await act(async () => finish(detail(2, { line: line(2, { file_path: 'b.ks' }) })))
    expect(await screen.findByRole('heading', { level: 2, name: 'b.ks, line 2' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Line detail' })).toHaveAttribute('aria-busy', 'false')
  })

  test('the Re-check QC result survives the queue running empty', async () => {
    const reads = vi.spyOn(api, 'getLines')
    reads.mockResolvedValueOnce({ total: 1, items: [line(1)] }).mockResolvedValue({ total: 0, items: [] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id))
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({ checked: 10, would_send_back: 0, by_reason: {}, samples: [] })
    vi.spyOn(api, 'applyQcRecheck').mockResolvedValue({ checked: 10, sent_back: 0, by_reason: {} } as never)
    page()
    await userEvent.click(await screen.findByRole('button', { name: 'Re-check QC' }))
    expect(await screen.findByText(/Nothing to triage/)).toBeInTheDocument()
    expect(screen.getByText(/none moved to Triage/)).toBeInTheDocument()
  })
})

beforeEach(mountToaster)
