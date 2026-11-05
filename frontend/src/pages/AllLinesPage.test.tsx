import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import * as api from '../services/api'
import { detail, historyEntry, line } from '../test/factories'
import { renderWithDataRouter } from '../test/dataRouter'
import { mockViewport } from '../test/viewport'
import type { AutofixResult, CharacterOut, FileOut, LineOut } from '../types'
import { AllLinesPage } from './AllLinesPage'

beforeEach(() => {
  vi.spyOn(api, 'getCharacters').mockResolvedValue([])
})

async function renderPage(
  lines: LineOut[] = [line(0), line(1)],
  files: FileOut[] = [{ id: 1, relative_path: 'scenario/first.ks', lines: 2 }],
  refresh: () => void = () => {},
) {
  mockViewport(1000, 800, 64)
  vi.spyOn(api, 'getFiles').mockResolvedValue(files)
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: lines.length, items: lines })
  if (!vi.isMockFunction(api.getLineHistory)) {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({
      entries: [historyEntry()],
    })
  }

  const view = render(
    <MemoryRouter>
      <Routes>
        <Route element={<Outlet context={{ refresh }} />}>
          <Route
            index
            element={
              <div style={{ height: 800 }}>
                <AllLinesPage slug="s" initialRect={{ width: 1000, height: 800 }} />
              </div>
            }
          />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
  if (lines.length > 0) {
    await screen.findAllByText(/原文|\[\[T/)
  }
  return view
}

test('the filters are sent to the lines window, and an unset one is left out', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([{ id: 7, relative_path: 'scenario/first.ks', lines: 3 }])
  render(
    <MemoryRouter>
      <AllLinesPage slug="s" />
    </MemoryRouter>,
  )
  await screen.findByRole('option', { name: 'scenario/first.ks' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'File' }), 'scenario/first.ks')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 7, offset: 0, limit: 200 }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'Orphaned')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 7, status: 'orphaned', offset: 0, limit: 200 }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'File' }), 'All files')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { status: 'orphaned', offset: 0, limit: 200 }))
})

test('a search of #3366 reaches the lines route as q=%233366', async () => {
  const fetchMock = vi.fn((url: string) =>
    Promise.resolve(Response.json(url.includes('/lines') ? { total: 0, items: [] } : [])),
  )
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter>
      <AllLinesPage slug="s" />
    </MemoryRouter>,
  )
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search' }), '#3366')
  await waitFor(() => {
    const urls = fetchMock.mock.calls.map(([url]) => url)
    expect(urls).toContain('/api/projects/s/lines?q=%233366&offset=0&limit=200')
  })
})

test('Scripts has one search for speakers, text and line ids alongside the other filters', () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([])
  render(
    <MemoryRouter>
      <AllLinesPage slug="s" />
    </MemoryRouter>,
  )
  const searches = screen.getAllByRole('searchbox')
  expect(searches).toHaveLength(1)
  expect(searches[0]).toHaveAccessibleName('Search')
  expect(searches[0]).toHaveAttribute('placeholder', 'Search speaker, text or #id')
  expect(searches[0].compareDocumentPosition(screen.getByRole('combobox', { name: 'File' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(screen.getByText('/', { selector: 'kbd' })).toBeInTheDocument()
  expect(screen.queryByRole('searchbox', { name: 'Speaker' })).not.toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'File' })).toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'Status' })).toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'QC' })).toBeInTheDocument()
})

test('slash focuses the Scripts search from outside editable controls', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([])
  render(<MemoryRouter><AllLinesPage slug="s" /></MemoryRouter>)
  const search = screen.getByRole('searchbox', { name: 'Search' })
  await userEvent.keyboard('/')
  expect(search).toHaveFocus()
})

test('clear search replaces the shortcut hint and returns focus', async () => {
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([])
  render(<MemoryRouter><AllLinesPage slug="s" /></MemoryRouter>)
  const search = screen.getByRole('searchbox', { name: 'Search' })
  await userEvent.type(search, 'test')
  expect(screen.queryByText('/', { selector: 'kbd' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Clear search' }))
  expect(search).toHaveValue('')
  expect(search).toHaveFocus()
  expect(screen.getByText('/', { selector: 'kbd' })).toBeInTheDocument()
})

test('status filter offers Edited and sends status=reviewed without showing Reviewed', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([])
  render(
    <MemoryRouter>
      <AllLinesPage slug="s" />
    </MemoryRouter>,
  )
  const statusSelect = screen.getByRole('combobox', { name: 'Status' })
  expect(within(statusSelect).queryByRole('option', { name: 'Reviewed' })).not.toBeInTheDocument()
  expect(within(statusSelect).getByRole('option', { name: 'Edited' })).toBeInTheDocument()
  await userEvent.selectOptions(statusSelect, 'Edited')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { status: 'reviewed', offset: 0, limit: 200 }))
})

test('no Line inspector until a row is focused; then shows location and history', async () => {
  const getHistory = vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [historyEntry()],
  })
  await renderPage([line(0), line(1)])

  expect(screen.queryByRole('complementary', { name: 'Line inspector' })).not.toBeInTheDocument()

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).toHaveTextContent('scenario/first.ks, line 0, narration')
  expect(inspector).toHaveTextContent('Initial draft')
  expect(getHistory).toHaveBeenCalledWith('s', 0)
})

test('Alt+ArrowDown moves the pane to the next line', async () => {
  const getHistory = vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [historyEntry()],
  })
  await renderPage([line(0), line(1)])
  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  expect(await screen.findByRole('complementary', { name: 'Line inspector' })).toHaveTextContent('line 0')

  await userEvent.keyboard('{Alt>}{ArrowDown}{/Alt}')
  await waitFor(() => {
    expect(screen.getByRole('complementary', { name: 'Line inspector' })).toHaveTextContent('line 1')
  })
  expect(getHistory).toHaveBeenCalledWith('s', 1)
})

test('focusing the Search box keeps the pane on its line', async () => {
  await renderPage([line(0), line(1)])
  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  expect(await screen.findByRole('complementary', { name: 'Line inspector' })).toHaveTextContent('line 0')

  const searchBox = screen.getByRole('searchbox', { name: 'Search' })
  await userEvent.click(searchBox)
  expect(searchBox).toHaveFocus()

  const inspector = screen.getByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).toHaveTextContent('line 0')
})

test('the close button hides it; focusing a row opens it again', async () => {
  await renderPage([line(0), line(1)])
  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  expect(await screen.findByRole('complementary', { name: 'Line inspector' })).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Close inspector' }))
  expect(screen.queryByRole('complementary', { name: 'Line inspector' })).not.toBeInTheDocument()

  await userEvent.click(boxes[1])
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).toHaveTextContent('line 1')
})

test('the Line column header is gone while inspector is open and back after closing', async () => {
  await renderPage([line(0), line(1)])
  expect(screen.getByText('Line')).toBeInTheDocument()

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(screen.queryByText('Line')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Close inspector' }))
  expect(screen.getByText('Line')).toBeInTheDocument()
})

test('the page hint names the Alt+Q auto-fix shortcut', async () => {
  await renderPage([line(0)])
  expect(
    screen.getByText('Ctrl+Enter approve and next, Alt+Up / Down move, Alt+R re-translate, Alt+Q auto-fix'),
  ).toBeInTheDocument()
})

test('save and Alt+R trigger history refresh with a new copy', async () => {
  const getHistory = vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [historyEntry()],
  })
  vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t }))
  vi.spyOn(api, 'retranslateLine').mockImplementation(async (_s, id) => ({ ...line(id), translation: 'Edited' }))

  await renderPage([line(0)])
  const box = screen.getAllByRole('textbox')[0]
  await userEvent.click(box)
  await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(getHistory).toHaveBeenCalledTimes(1)

  // Type and blur
  await userEvent.type(box, 'Edited')
  await userEvent.click(document.body)
  await waitFor(() => expect(getHistory).toHaveBeenCalledTimes(2))

  // Alt+R with retranslateLine returning line with identical text 'Edited'
  box.focus()
  await userEvent.keyboard('{Alt>}r{/Alt}')
  await waitFor(() => expect(getHistory).toHaveBeenCalledTimes(3))
})

test('a filter change that makes getLines return nothing leaves the pane on its line with its history', async () => {
  const getLines = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 1, items: [line(0)] })
  if (!vi.isMockFunction(api.getLineHistory)) {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({
      entries: [historyEntry()],
    })
  }

  await renderPage([line(0)])
  const box = screen.getAllByRole('textbox')[0]
  await userEvent.click(box)
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toHaveTextContent('line 0')
  expect(inspector).toHaveTextContent('Initial draft')

  // Now change filter to one that returns 0 items
  getLines.mockResolvedValueOnce({ total: 0, items: [] })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'Orphaned')

  await screen.findByText('No lines match these filters.')
  expect(screen.getByRole('complementary', { name: 'Line inspector' })).toBeInTheDocument()
  expect(inspector).toHaveTextContent('line 0')
  expect(inspector).toHaveTextContent('Initial draft')
})

test('Review Focus 2: getLineHistory rejects, pane shows error, location, and preview', async () => {
  vi.spyOn(api, 'getLineHistory').mockRejectedValue(new Error('Network error'))
  const testLine = line(0, {
    translation: 'Draft translation',
    preview: { lines: ['Draft translation'], fits: true, chars_per_line: 60, lines_per_box: 3 },
  })
  await renderPage([testLine])

  const box = screen.getAllByRole('textbox')[0]
  await userEvent.click(box)

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).toHaveTextContent('scenario/first.ks, line 0, narration')
  expect(inspector).toHaveTextContent('Could not load the history.')
  expect(inspector).toHaveTextContent('Draft translation')
  expect(inspector).toHaveTextContent('Fits in 1 of 3 lines, longest row 17 of 60')
})

test('Review Focus 4: orphaned row is clicked, pane opens without line N or preview', async () => {
  const getHistory = vi.spyOn(api, 'getLineHistory').mockResolvedValue({
    entries: [historyEntry({ text: 'Orphaned text' })],
  })
  const orphanedLine = line(42, {
    status: 'orphaned',
    ordinal: 42,
    line_type: 'dialogue',
    translation: 'Old text',
    preview: { lines: ['Old text'], fits: true, chars_per_line: 60, lines_per_box: 3 },
  })
  await renderPage([orphanedLine])

  // Orphaned row has no textarea, click the row (e.g. Japanese text)
  await userEvent.click(screen.getByText('原文42'))

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  // Shows file and line_type, but NOT "line 42"
  expect(inspector).toHaveTextContent('scenario/first.ks, dialogue')
  expect(inspector).not.toHaveTextContent('line 42')
  // No MessageWindow preview
  expect(screen.queryByTestId('message-text')).not.toBeInTheDocument()
  expect(inspector).not.toHaveTextContent('Fits in')
  // History is requested
  expect(getHistory).toHaveBeenCalledWith('s', 42)
  expect(inspector).toHaveTextContent('Orphaned text')
})

test('Review Focus 5: row 0 unsaved text, clicking row 1 Approve activates row 1, row 0 save resolves without overwriting row 1 in inspector', async () => {
  vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  let resolveRow0Edit!: (val: LineOut) => void
  const row0EditPromise = new Promise<LineOut>((resolve) => {
    resolveRow0Edit = resolve
  })

  vi.spyOn(api, 'editLine').mockImplementation(async (_s, id, t) => {
    if (id === 0) {
      return row0EditPromise
    }
    return { ...line(id), translation: t }
  })
  vi.spyOn(api, 'approveLine').mockImplementation(async (_s, id) => ({
    ...line(id),
    status: 'approved',
  }))

  const row0 = line(0, { translation: 'Line 0 original' })
  const row1 = line(1, { translation: 'Line 1 original' })
  await renderPage([row0, row1])

  const boxes = screen.getAllByRole('textbox')
  // Focus row 0 to activate it
  await userEvent.click(boxes[0])
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toHaveTextContent('line 0')

  // Type unsaved text in row 0
  await userEvent.type(boxes[0], ' changed')

  // Click row 1's Approve button
  const approveButtons = screen.getAllByRole('button', { name: 'Approve' })
  // row 1 has Approve button
  await userEvent.click(approveButtons[1])

  // Clicking row 1 activates row 1
  expect(inspector).toHaveTextContent('line 1')

  // Now resolve row 0's editLine
  resolveRow0Edit({ ...row0, translation: 'Line 0 original changed' })
  await waitFor(() => {
    // Inspector must STILL show row 1, not row 0!
    expect(inspector).toHaveTextContent('line 1')
  })
})

const nemuChar: CharacterOut = {
  id: 5,
  name_jp: '朝倉音夢',
  name_en: 'Asakura Nemu',
  family_en: 'Asakura',
  given_en: 'Nemu',
  speaker_en: 'Nemu',
  aliases: [],
  gender: 'female',
  notes: '',
  personality_prompt: 'Sweet and gentle',
  vndb_char_id: null,
  user_edited_fields: [],
  auto_named: false,
  lines: 10,
}

test('a row with character_id: 5 shows that character card in the pane', async () => {
  vi.spyOn(api, 'getCharacters').mockResolvedValue([nemuChar])
  await renderPage([line(0, { character_id: 5 }), line(1)])

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toHaveTextContent('Asakura Nemu')
  expect(inspector).toHaveTextContent('Edit in Settings')
})

test('a row with character_id: null shows no character card', async () => {
  vi.spyOn(api, 'getCharacters').mockResolvedValue([nemuChar])
  await renderPage([line(0, { character_id: null }), line(1)])

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).not.toHaveTextContent('Asakura Nemu')
  expect(inspector).not.toHaveTextContent('Edit in Settings')
})

test('getCharacters rejecting shows no card and the pane still works', async () => {
  vi.spyOn(api, 'getCharacters').mockRejectedValue(new Error('Network error'))
  await renderPage([line(0, { character_id: 5 }), line(1)])

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector).toBeInTheDocument()
  expect(inspector).toHaveTextContent('scenario/first.ks, line 0, narration')
  expect(inspector).not.toHaveTextContent('Asakura Nemu')
  expect(inspector).not.toHaveTextContent('Edit in Settings')
})

test('getCharacters is called once however many rows are activated', async () => {
  const getChars = vi.spyOn(api, 'getCharacters').mockResolvedValue([nemuChar])
  await renderPage([line(0, { character_id: 5 }), line(1, { character_id: 5 })])

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  await screen.findByRole('complementary', { name: 'Line inspector' })

  await userEvent.click(boxes[1])
  expect(getChars).toHaveBeenCalledTimes(1)
})

test('the inspector is 360px, flat, and its message window is the 11px pane size', async () => {
  const testLine = line(0, {
    translation: 'Draft translation',
    preview: { lines: ['Draft translation'], fits: true, chars_per_line: 60, lines_per_box: 3 },
  })
  await renderPage([testLine])
  const box = screen.getAllByRole('textbox')[0]
  await userEvent.click(box)

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(inspector.className).toContain('w-[360px]')
  expect(inspector.className).not.toContain('w-[340px]')
  const messageText = screen.getByTestId('message-text')
  expect(messageText.parentElement?.style.fontSize).toContain('min(11px,')
})

test('the grid sits in the Lines card, the inspector beside it', async () => {
  await renderPage([line(0), line(1)])
  const card = screen.getByRole('region', { name: 'Lines' })
  const heading = screen.getByRole('heading', { level: 2, name: 'Scripts' })

  expect(card).toContainElement(screen.getByText('Speaker'))
  const box = screen.getAllByRole('textbox')[0]
  expect(card).toContainElement(box)
  expect(card).not.toContainElement(heading)

  await userEvent.click(box)
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })

  expect(card).not.toContainElement(inspector)
  expect(inspector).not.toContainElement(heading)
})

test('the inspector shows a QC section with messages and actions for a line with issues, and none for a clean line', async () => {
  const cleanLine = line(0, {
    translation: 'Clean translation',
    qc_status: 'clean',
    qc_issues: [],
  })
  const issueLine = line(1, {
    translation: 'Hello。',
    qc_status: 'warning',
    qc_issues: [
      {
        rule: 'JP_PUNCTUATION',
        message: 'Non-ASCII punctuation: 。',
        severity: 'warning',
      },
    ],
  })
  await renderPage([cleanLine, issueLine])

  const boxes = screen.getAllByRole('textbox')
  await userEvent.click(boxes[0])
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(within(inspector).queryByRole('heading', { name: 'QC' })).not.toBeInTheDocument()

  await userEvent.click(boxes[1])
  expect(await within(inspector).findByRole('heading', { name: 'QC' })).toBeInTheDocument()
  expect(within(inspector).getByText('Non-ASCII punctuation: 。')).toBeInTheDocument()
  expect(within(inspector).getByRole('button', { name: 'Fix punctuation' })).toBeInTheDocument()
  expect(within(inspector).getByRole('button', { name: 'Dismiss: Non-ASCII punctuation: 。' })).toBeInTheDocument()
})

test('after an action the grid row and the inspector show the returned line', async () => {
  const issueLine = line(0, {
    translation: 'Hello。',
    qc_status: 'warning',
    qc_issues: [
      {
        rule: 'JP_PUNCTUATION',
        message: 'Non-ASCII punctuation: 。',
        severity: 'warning',
      },
    ],
  })
  const fixedLine: LineOut = {
    ...issueLine,
    translation: 'Hello.',
    qc_status: 'clean',
    qc_issues: [],
  }
  vi.spyOn(api, 'fixPunctuation').mockResolvedValue(fixedLine)

  await renderPage([issueLine])
  const box = screen.getAllByRole('textbox')[0]
  await userEvent.click(box)

  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  const fixBtn = await within(inspector).findByRole('button', { name: 'Fix punctuation' })

  await userEvent.click(fixBtn)

  await waitFor(() => {
    expect(within(inspector).queryByRole('heading', { name: 'QC' })).not.toBeInTheDocument()
  })

  expect(screen.getAllByRole('textbox')[0]).toHaveValue('Hello.')
})

test('Dismiss in the inspector refreshes the nav rail', async () => {
  const warned = line(0, {
    translation: 'Hello。',
    qc_status: 'warning',
    qc_issues: [
      { rule: 'JP_PUNCTUATION', message: 'Non-ASCII punctuation: 。', severity: 'warning' },
      { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines, the box holds 3', severity: 'warning' },
    ],
  })
  vi.spyOn(api, 'dismissQcIssue').mockResolvedValue({ ...warned, qc_issues: [] })
  const refresh = vi.fn()
  await renderPage([warned], undefined, refresh)
  await userEvent.click(screen.getAllByRole('textbox')[0])
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
  expect(refresh).not.toHaveBeenCalled()

  await userEvent.click(within(inspector).getByRole('button', { name: 'Dismiss: Wraps to 4 lines, the box holds 3' }))
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1))
})

test('Fix punctuation in the inspector refreshes the nav rail', async () => {
  const warned = line(0, {
    translation: 'Hello。',
    qc_status: 'warning',
    qc_issues: [{ rule: 'JP_PUNCTUATION', message: 'Non-ASCII punctuation: 。', severity: 'warning' }],
  })
  vi.spyOn(api, 'fixPunctuation').mockResolvedValue({ ...warned, translation: 'Hello.', qc_status: 'clean', qc_issues: [] })
  const refresh = vi.fn()
  await renderPage([warned], undefined, refresh)
  await userEvent.click(screen.getAllByRole('textbox')[0])
  const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })

  await userEvent.click(within(inspector).getByRole('button', { name: 'Fix punctuation' }))
  await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1))
})

describe('the inspector\'s Auto-fix button', () => {
  const warn = (id: number, overrides: Partial<LineOut> = {}) =>
    line(id, { translation: `EN${id}`, qc_status: 'warning', ...overrides })
  const fixed = (id: number) => warn(id, { translation: `Fixed EN${id}`, qc_status: 'clean' })

  /** The page with line 0 flagged and its inspector open; the button is the one in the pane. */
  async function openFlagged(refresh: () => void = () => {}) {
    await renderPage([warn(0), line(1)], undefined, refresh)
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const pane = await screen.findByRole('complementary', { name: 'Line inspector' })
    return { pane, button: () => within(pane).getByRole('button', { name: 'Auto-fix' }) }
  }

  const pending = () => {
    let settle!: (res: AutofixResult) => void
    const promise = new Promise<AutofixResult>((res) => {
      settle = res
    })
    return { promise, settle }
  }

  test('a click fixes the line, puts the new text in the grid row and refreshes the rail', async () => {
    const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: fixed(0), outcome: 'fixed', note: null })
    const refresh = vi.fn()
    const { button } = await openFlagged(refresh)
    expect(button()).toBeEnabled()

    await userEvent.click(button())
    expect(autofix).toHaveBeenCalledTimes(1)
    expect(autofix).toHaveBeenCalledWith('s', 0)
    expect(await screen.findByDisplayValue('Fixed EN0')).toBeInTheDocument()
    expect(refresh).toHaveBeenCalledTimes(1)
    // The pane follows the line: it is clean now, so there is nothing left to fix.
    await waitFor(() => expect(button()).toBeDisabled())
    expect(button()).toHaveAttribute('title', 'Nothing to fix: no open QC issue')
  })

  test('a double click calls the API once', async () => {
    const autofix = vi.spyOn(api, 'autofixLine').mockReturnValue(pending().promise)
    const { button } = await openFlagged()
    await userEvent.dblClick(button())
    expect(autofix).toHaveBeenCalledTimes(1)
  })

  test('while the call is pending the button is disabled and the wait is said', async () => {
    const run = pending()
    vi.spyOn(api, 'autofixLine').mockReturnValue(run.promise)
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    expect(button()).toBeDisabled()
    expect(button()).not.toHaveAttribute('title')
    expect(within(pane).getByText('Waiting for the auto-fix runner')).toBeInTheDocument()

    await act(async () => run.settle({ line: fixed(0), outcome: 'fixed', note: null }))
    expect(within(pane).queryByText('Waiting for the auto-fix runner')).toBeNull()
  })

  test('a click while an Alt+Q for the same line is pending calls nothing more', async () => {
    const run = pending()
    const autofix = vi.spyOn(api, 'autofixLine').mockReturnValue(run.promise)
    const { pane, button } = await openFlagged()
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(button()).toBeDisabled())
    expect(within(pane).getByText('Waiting for the auto-fix runner')).toBeInTheDocument()

    await userEvent.click(button())
    expect(autofix).toHaveBeenCalledTimes(1)
    await act(async () => run.settle({ line: warn(0), outcome: 'kept', note: null }))
    await waitFor(() => expect(button()).toBeEnabled())
  })

  test('an Alt+Q while the click for the same line is pending calls nothing more', async () => {
    const run = pending()
    const autofix = vi.spyOn(api, 'autofixLine').mockReturnValue(run.promise)
    const { button } = await openFlagged()
    await userEvent.click(button())
    screen.getAllByRole('textbox')[0].focus()
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).toHaveBeenCalledTimes(1)
    await act(async () => run.settle({ line: warn(0), outcome: 'kept', note: null }))
  })

  test('a call pending for another line leaves this line\'s button enabled', async () => {
    const run = pending()
    const autofix = vi.spyOn(api, 'autofixLine').mockReturnValueOnce(run.promise).mockResolvedValue({
      line: fixed(1),
      outcome: 'fixed',
      note: null,
    })
    await renderPage([warn(0), warn(1)])
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const pane = await screen.findByRole('complementary', { name: 'Line inspector' })
    const button = () => within(pane).getByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button())
    expect(button()).toBeDisabled()

    await userEvent.click(screen.getAllByRole('textbox')[1])
    await waitFor(() => expect(pane).toHaveTextContent('line 1'))
    expect(button()).toBeEnabled()
    await userEvent.click(button())
    expect(autofix).toHaveBeenCalledTimes(2)
    expect(autofix).toHaveBeenLastCalledWith('s', 1)
    await act(async () => run.settle({ line: warn(0), outcome: 'kept', note: null }))
  })

  const gridBanners = () => within(screen.getByRole('region', { name: 'Lines' }))

  test('a kept result is said in the pane under the button, quietly, and not in the grid banner', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    const { pane, button } = await openFlagged()
    await userEvent.click(button())

    const status = await within(pane).findByRole('status')
    expect(status).toHaveTextContent('Auto-fix: nothing better')
    expect(status).toHaveClass('text-muted')
    expect(screen.getAllByRole('status')).toHaveLength(1)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(gridBanners().queryByRole('status')).toBeNull()
    expect(button()).toBeEnabled()
  })

  test('a failed call shows the error in the pane, not in the grid banner, and frees the line', async () => {
    vi.spyOn(api, 'autofixLine').mockRejectedValue(new api.ApiError(502, { detail: 'runner down' }))
    const { pane, button } = await openFlagged()
    await userEvent.click(button())

    const alert = await within(pane).findByRole('alert')
    expect(alert).toHaveTextContent('Could not auto-fix the line. runner down')
    expect(alert).toHaveClass('text-crimson')
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(gridBanners().queryByRole('alert')).toBeNull()
    expect(button()).toBeEnabled()
  })

  test('the next click clears the pane message, and a new result takes its place', async () => {
    const second = pending()
    const autofix = vi
      .spyOn(api, 'autofixLine')
      .mockRejectedValueOnce(new api.ApiError(502, { detail: 'runner down' }))
      .mockReturnValueOnce(second.promise)
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await within(pane).findByRole('alert')

    await userEvent.click(button())
    expect(autofix).toHaveBeenCalledTimes(2)
    expect(within(pane).queryByRole('alert')).toBeNull()
    await act(async () => second.settle({ line: warn(0), outcome: 'kept', note: 'second try' }))
    expect(await within(pane).findByRole('status')).toHaveTextContent('Auto-fix: second try')
    expect(within(pane).queryByRole('alert')).toBeNull()
  })

  test('a fixed result needs no message', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: fixed(0), outcome: 'fixed', note: null })
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await screen.findByDisplayValue('Fixed EN0')
    expect(within(pane).queryByRole('status')).toBeNull()
    expect(within(pane).queryByRole('alert')).toBeNull()
  })

  test.each([
    ['kept', () => vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' }), 'status'],
    ['failed', () => vi.spyOn(api, 'autofixLine').mockRejectedValue(new api.ApiError(502, { detail: 'runner down' })), 'alert'],
  ] as const)('a %s message is gone once another line is selected, and not back on returning', async (_outcome, mock, role) => {
    mock()
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await within(pane).findByRole(role)

    await userEvent.click(screen.getAllByRole('textbox')[1])
    await waitFor(() => expect(pane).toHaveTextContent('line 1'))
    expect(within(pane).queryByRole(role)).toBeNull()

    await userEvent.click(screen.getAllByRole('textbox')[0])
    await waitFor(() => expect(pane).toHaveTextContent('line 0'))
    expect(within(pane).queryByRole(role)).toBeNull()
  })

  test('a result that arrives after another line was selected is not shown on that line', async () => {
    const run = pending()
    vi.spyOn(api, 'autofixLine').mockReturnValue(run.promise)
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await userEvent.click(screen.getAllByRole('textbox')[1])
    await waitFor(() => expect(pane).toHaveTextContent('line 1'))

    await act(async () => run.settle({ line: warn(0), outcome: 'kept', note: 'late' }))
    expect(within(pane).queryByRole('status')).toBeNull()
    expect(screen.queryByText('Auto-fix: late')).toBeNull()
  })

  test('a pane message is gone once the inspector is closed, and not back on opening the same row again', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await within(pane).findByRole('status')

    await userEvent.click(within(pane).getByRole('button', { name: 'Close inspector' }))
    expect(screen.queryByRole('complementary', { name: 'Line inspector' })).toBeNull()
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const reopened = await screen.findByRole('complementary', { name: 'Line inspector' })
    expect(within(reopened).queryByRole('status')).toBeNull()
  })

  test('a result that lands while the inspector is closed is not shown when it opens again', async () => {
    const run = pending()
    vi.spyOn(api, 'autofixLine').mockReturnValue(run.promise)
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await userEvent.click(within(pane).getByRole('button', { name: 'Close inspector' }))
    await act(async () => run.settle({ line: warn(0), outcome: 'kept', note: 'late' }))

    await userEvent.click(screen.getAllByRole('textbox')[0])
    const reopened = await screen.findByRole('complementary', { name: 'Line inspector' })
    expect(within(reopened).queryByRole('status')).toBeNull()
    expect(screen.queryByText('Auto-fix: late')).toBeNull()
  })

  test('an earlier line\'s late result does not wipe the note shown for the line now selected', async () => {
    const first = pending()
    vi.spyOn(api, 'autofixLine')
      .mockReturnValueOnce(first.promise)
      .mockResolvedValueOnce({ line: warn(1), outcome: 'kept', note: 'second line' })
    await renderPage([warn(0), warn(1)])
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const pane = await screen.findByRole('complementary', { name: 'Line inspector' })
    await userEvent.click(within(pane).getByRole('button', { name: 'Auto-fix' }))

    await userEvent.click(screen.getAllByRole('textbox')[1])
    await waitFor(() => expect(pane).toHaveTextContent('line 1'))
    await userEvent.click(within(pane).getByRole('button', { name: 'Auto-fix' }))
    expect(await within(pane).findByRole('status')).toHaveTextContent('Auto-fix: second line')

    await act(async () => first.settle({ line: warn(0), outcome: 'kept', note: 'first line' }))
    expect(within(pane).getByRole('status')).toHaveTextContent('Auto-fix: second line')
    expect(screen.queryByText('Auto-fix: first line')).toBeNull()
  })

  test('a new Alt+Q on the line clears the pane message at its start, and its failure shows only in the grid', async () => {
    vi.spyOn(api, 'autofixLine')
      .mockResolvedValueOnce({ line: warn(0), outcome: 'kept', note: 'first' })
      .mockRejectedValueOnce(new api.ApiError(502, { detail: 'runner down' }))
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    expect(await within(pane).findByRole('status')).toHaveTextContent('Auto-fix: first')

    screen.getAllByRole('textbox')[0].focus()
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(await gridBanners().findByRole('alert')).toHaveTextContent('runner down')
    expect(within(pane).queryByText('Auto-fix: first')).toBeNull()
    expect(within(pane).queryByRole('status')).toBeNull()
    expect(within(pane).queryByRole('alert')).toBeNull()
  })

  test('the pane message is gone when the line is changed by another action', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    vi.spyOn(api, 'retranslateLine').mockResolvedValue(warn(0, { translation: 'Again EN0' }))
    const { pane, button } = await openFlagged()
    await userEvent.click(button())
    await within(pane).findByRole('status')

    screen.getAllByRole('textbox')[0].focus()
    await userEvent.keyboard('{Alt>}r{/Alt}')
    await screen.findByDisplayValue('Again EN0')
    expect(within(pane).queryByRole('status')).toBeNull()
  })

  test('the pane message is gone when the pane itself changes the line (Dismiss)', async () => {
    const issue = { rule: 'BOX_OVERFLOW', message: 'Wraps to 4 lines, the box holds 3', severity: 'warning' as const }
    vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: warn(0, { qc_issues: [issue] }),
      outcome: 'kept',
      note: 'nothing better',
    })
    vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(warn(0, { qc_status: 'clean', qc_issues: [] }))
    await renderPage([warn(0, { qc_issues: [issue] }), line(1)])
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const pane = await screen.findByRole('complementary', { name: 'Line inspector' })
    await userEvent.click(within(pane).getByRole('button', { name: 'Auto-fix' }))
    await within(pane).findByRole('status')

    await userEvent.click(within(pane).getByRole('button', { name: `Dismiss: ${issue.message}` }))
    await waitFor(() => expect(within(pane).queryByRole('status')).toBeNull())
  })

  test('Alt+Q still says its result in the grid banner, not in the pane', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    const { pane } = await openFlagged()
    await userEvent.keyboard('{Alt>}q{/Alt}')

    expect(await gridBanners().findByRole('status')).toHaveTextContent('Auto-fix: nothing better')
    expect(within(pane).queryByRole('status')).toBeNull()
  })

  test('a failed Alt+Q shows the grid alert, not a pane alert', async () => {
    vi.spyOn(api, 'autofixLine').mockRejectedValue(new api.ApiError(502, { detail: 'runner down' }))
    const { pane } = await openFlagged()
    await userEvent.keyboard('{Alt>}q{/Alt}')

    expect(await gridBanners().findByRole('alert')).toHaveTextContent('runner down')
    expect(within(pane).queryByRole('alert')).toBeNull()
  })

  test('the grid notice of an Alt+Q is gone once another line is selected', async () => {
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: warn(0), outcome: 'kept', note: 'nothing better' })
    const { pane } = await openFlagged()
    // Focus rests on a button, so leaving the row saves nothing and clears no banner by itself.
    screen.getAllByRole('button', { name: 'Approve' })[0].focus()
    await userEvent.keyboard('{Alt>}q{/Alt}')
    await gridBanners().findByRole('status')

    await userEvent.click(screen.getByText('原文1'))
    await waitFor(() => expect(pane).toHaveTextContent('line 1'))
    expect(screen.queryByRole('status')).toBeNull()
  })

  test('a line with no QC issue has the button disabled, and a click calls nothing', async () => {
    const autofix = vi.spyOn(api, 'autofixLine')
    await renderPage([line(0, { translation: 'EN0' }), line(1)])
    await userEvent.click(screen.getAllByRole('textbox')[0])
    const pane = await screen.findByRole('complementary', { name: 'Line inspector' })
    const button = within(pane).getByRole('button', { name: 'Auto-fix' })
    expect(button).toBeDisabled()
    await userEvent.click(button)
    expect(autofix).not.toHaveBeenCalled()
  })
})

describe('opening a line from a link (?line=<id>)', () => {
  const FILES: FileOut[] = [
    { id: 1, relative_path: 'scenario/first.ks', lines: 300 },
    { id: 2, relative_path: 'scenario/second.ks', lines: 5 },
  ]

  // jsdom has no scrolling: scrollTo moves scrollTop and says so, as a browser does.
  beforeEach(() => {
    Object.defineProperty(Element.prototype, 'scrollTo', {
      configurable: true,
      writable: true,
      value(this: Element, options?: ScrollToOptions) {
        Object.defineProperty(this, 'scrollTop', { configurable: true, value: options?.top ?? 0 })
        this.dispatchEvent(new Event('scroll'))
      },
    })
  })
  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'scrollTo')
  })

  /** The window as the server answers it: file 1 holds ids 0 to 299, ordered by id. */
  function serve() {
    const every = Array.from({ length: 300 }, (_, i) => line(i))
    const get = vi.spyOn(api, 'getLines').mockImplementation((_, params = {}) => {
      const rows = params.file_id === 2 ? [line(900, { file_id: 2, file_path: 'scenario/second.ks' })] : every
      const { offset = 0, limit = 200 } = params
      return Promise.resolve({ total: rows.length, items: rows.slice(offset, offset + limit) })
    })
    vi.spyOn(api, 'getFiles').mockResolvedValue(FILES)
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [historyEntry()] })
    return get
  }

  function renderAt(url: string) {
    mockViewport(1000, 800, 64)
    vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(300 * 64) // the grid's 300 rows, to scroll within
    return render(
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route
            index
            element={
              <div style={{ height: 800 }}>
                <AllLinesPage slug="s" initialRect={{ width: 1000, height: 800 }} />
              </div>
            }
          />
        </Routes>
      </MemoryRouter>,
    )
  }

  test('looks the line up, filters to its file, opens the inspector and scrolls the grid to it', async () => {
    const get = serve()
    const lookup = vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(250, { line: line(250), position: 250 }))
    renderAt('/?line=250')

    const inspector = await screen.findByRole('complementary', { name: 'Line inspector' })
    expect(inspector).toHaveTextContent('scenario/first.ks, line 250, narration')
    expect(lookup).toHaveBeenCalledWith('s', 250)
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'File' })).toHaveValue('1'))
    // Row 250 is in page 1, which is only read once the grid has scrolled there.
    await waitFor(() => expect(get).toHaveBeenCalledWith('s', { file_id: 1, offset: 200, limit: 200 }))
    expect(await screen.findByText('原文250')).toBeInTheDocument()
    expect(screen.queryByText('原文0')).not.toBeInTheDocument()
  })

  test('another file or status filter that would hide the line is cleared, and an orphan opens the Orphaned filter', async () => {
    const get = serve()
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(900, { line: line(900, { file_id: 2, file_path: 'scenario/second.ks', status: 'orphaned' }), position: 0 }),
    )
    renderAt('/?line=900')

    await screen.findByRole('complementary', { name: 'Line inspector' })
    await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 2, status: 'orphaned', offset: 0, limit: 200 }))
    expect(screen.getByRole('combobox', { name: 'Status' })).toHaveValue('orphaned')
  })

  test('a non-numeric id shows a notice, looks nothing up, and leaves the page usable', async () => {
    serve()
    const lookup = vi.spyOn(api, 'getLineDetail')
    renderAt('/?line=abc')

    expect(await screen.findByText('原文0')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('"abc" is not a line number')
    expect(lookup).not.toHaveBeenCalled()
    expect(screen.queryByRole('complementary', { name: 'Line inspector' })).not.toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('textbox')[0]) // still a working grid
    expect(await screen.findByRole('complementary', { name: 'Line inspector' })).toHaveTextContent('line 0')
  })

  test('an id the server does not know shows a notice, and the page stays usable', async () => {
    serve()
    vi.spyOn(api, 'getLineDetail').mockRejectedValue(new api.ApiError(404, { detail: 'line not found' }))
    renderAt('/?line=99999')

    expect(await screen.findByText('原文0')).toBeInTheDocument()
    expect(await screen.findByRole('alert')).toHaveTextContent('Line #99999 was not found')
    expect(screen.queryByRole('complementary', { name: 'Line inspector' })).not.toBeInTheDocument()
  })

  test('another failure of the lookup says it could not open the line', async () => {
    serve()
    vi.spyOn(api, 'getLineDetail').mockRejectedValue(new api.ApiError(500, null))
    renderAt('/?line=7')

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not open line #7')
    expect(await screen.findByText('原文0')).toBeInTheDocument()
  })

  test('an id too big for the server is refused here, with the notice and no lookup', async () => {
    serve()
    const lookup = vi.spyOn(api, 'getLineDetail')
    renderAt('/?line=99999999999999999999')

    expect(await screen.findByText('原文0')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('"99999999999999999999" is not a line number')
    expect(lookup).not.toHaveBeenCalled()
  })

  test('an empty ?line= is no param: no notice, no lookup', async () => {
    serve()
    const lookup = vi.spyOn(api, 'getLineDetail')
    renderAt('/?line=')

    expect(await screen.findByText('原文0')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(lookup).not.toHaveBeenCalled()
  })

  test('a typed search does not come back after a link opens a line on the mounted page', async () => {
    const get = serve()
    vi.spyOn(api, 'getLineDetail').mockImplementation((_, id) => Promise.resolve(detail(id, { line: line(id), position: id })))
    mockViewport(1000, 800, 64)
    const { router } = renderWithDataRouter(
      <div style={{ height: 800 }}>
        <AllLinesPage slug="s" initialRect={{ width: 1000, height: 800 }} />
      </div>,
      '/lines?line=1',
    )
    await screen.findByRole('complementary', { name: 'Line inspector' })
    const search = screen.getByRole('searchbox', { name: 'Search' })
    await userEvent.type(search, 'foo')
    await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 1, q: 'foo', offset: 0, limit: 200 }))

    await act(() => router.navigate('/lines'))
    await act(() => router.navigate('/lines?line=2'))

    await waitFor(() => expect(screen.getByRole('complementary', { name: 'Line inspector' })).toHaveTextContent('line 2'))
    await waitFor(() => expect(search).toHaveValue(''))
    await new Promise((resolve) => setTimeout(resolve, 400)) // past the box's 300 ms debounce
    expect(search).toHaveValue('')
    expect(get).toHaveBeenLastCalledWith('s', { file_id: 1, offset: 0, limit: 200 })
  })

  test('without ?line the page shows no notice and looks nothing up', async () => {
    serve()
    const lookup = vi.spyOn(api, 'getLineDetail')
    renderAt('/')

    expect(await screen.findByText('原文0')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(lookup).not.toHaveBeenCalled()
  })
})
