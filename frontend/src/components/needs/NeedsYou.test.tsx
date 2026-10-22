import { render, screen, waitFor, within } from '@testing-library/react'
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

test("shows the agents' notes with stage, author and time", async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockResolvedValue(
    detail(1, {
      responses: [
        {
          stage: 'qc',
          author: 'gpt-x',
          action: 'flag',
          note: 'Tone is too formal',
          created_at: new Date(Date.now() - 3 * 60_000).toISOString(),
        },
      ],
    }),
  )
  page()
  const pane = await screen.findByRole('region', { name: 'Line detail' })
  expect(await within(pane).findByText('Tone is too formal')).toBeInTheDocument()
  expect(within(pane).getByText('QC, gpt-x, 3 minutes ago')).toBeInTheDocument()
})

test('an action that fails says why', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(1)] })
  vi.spyOn(api, 'getLineDetail').mockImplementation(withTranslation)
  vi.spyOn(api, 'retranslateLine').mockRejectedValue(new api.ApiError(502, { detail: 'Runner error: timeout' }))
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Runner error: timeout')
})
