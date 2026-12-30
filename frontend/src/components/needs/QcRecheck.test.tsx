import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { RecheckPreview, RecheckResult } from '../../types'
import { QcRecheck } from './QcRecheck'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const oneGlossaryLine: RecheckPreview = {
  checked: 4,
  would_send_back: 1,
  by_reason: { Glossary: 1 },
  samples: [{ line_id: 1, label: 'Glossary', reason: 'Glossary', message: 'Glossary: 兄 should be brother', translation: 'Bro' }],
}

/** Renders the button and presses it, with this preview as the server's answer. */
function open(preview: RecheckPreview) {
  vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)
  const view = render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
  fireEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))
  return view
}

describe('QcRecheck', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('a preview of 0 applies without a confirm step', async () => {
    const preview: RecheckPreview = {
      checked: 10,
      would_send_back: 0,
      by_reason: {},
      samples: [],
    }
    const result: RecheckResult = {
      checked: 10,
      sent_back: 0,
      by_reason: {},
    }
    const prevSpy = vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)
    const applySpy = vi.spyOn(api, 'applyQcRecheck').mockResolvedValue(result)
    const onApplied = vi.fn()

    render(<QcRecheck slug="s" runActive={false} onApplied={onApplied} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(prevSpy).toHaveBeenCalledWith('s')
    expect(applySpy).toHaveBeenCalledWith('s')
    expect(screen.queryByRole('button', { name: /Send back/ })).toBeNull()
    expect(await findToast()).toHaveTextContent('Re-checked 10 lines: none moved to Triage.')
    expect(toastTone()).toBe('info')
    expect(onApplied).toHaveBeenCalledTimes(1)
  })

  test('zero translated lines reads "Re-checked 0 lines" (Review Focus 4)', async () => {
    const preview: RecheckPreview = {
      checked: 0,
      would_send_back: 0,
      by_reason: {},
      samples: [],
    }
    const result: RecheckResult = {
      checked: 0,
      sent_back: 0,
      by_reason: {},
    }
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)
    vi.spyOn(api, 'applyQcRecheck').mockResolvedValue(result)

    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(await findToast()).toHaveTextContent('Re-checked 0 lines: none moved to Triage.')
  })

  test('the popup groups the failing lines by reason, most first, and says how many are not shown', async () => {
    open({
      checked: 50,
      would_send_back: 24,
      by_reason: { 'Too long for box': 1, Glossary: 23 },
      samples: [
        { line_id: 1, label: 'Too long for box', reason: 'Too long for box', message: 'Wraps to 4 lines, the box holds 3', translation: 'A long line' },
        { line_id: 2, label: 'Glossary', reason: 'Glossary', message: 'Glossary: 体育祭 should be sports festival', translation: 'The athletic meet' },
      ],
    })
    const dialog = await screen.findByRole('dialog', { name: '24 accepted lines fail QC' })

    expect(within(dialog).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Glossary', 'Too long for box'])
    const glossary = within(within(dialog).getByRole('list', { name: 'Glossary' })).getByRole('listitem')
    expect(glossary).toHaveTextContent('The athletic meet')
    expect(within(glossary).getByText('体育祭 should be sports festival')).toBeInTheDocument() // the heading already says Glossary
    expect(within(dialog).getByText('23 lines')).toBeInTheDocument()
    expect(within(dialog).getByText('and 22 more')).toBeInTheDocument()
    expect(within(dialog).getByText('1 line')).toBeInTheDocument()
    expect(within(dialog).getAllByText(/^and \d/)).toHaveLength(1) // every too-long line is shown
  })

  test('a reason whose lines all stand under another one keeps its count', async () => {
    open({
      checked: 5,
      would_send_back: 1,
      by_reason: { Glossary: 1, 'Too long for box': 1 },
      samples: [{ line_id: 1, label: 'Glossary', reason: 'Glossary', message: 'Glossary: 兄 should be brother', translation: 'Bro' }],
    })
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('heading', { name: 'Too long for box' })).toBeInTheDocument()
    expect(within(dialog).getAllByRole('list')).toHaveLength(1)
    expect(within(dialog).queryByText(/^and /)).toBeNull()
  })

  test.each(['Cancel', 'Close'])('%s closes the popup without moving a line and gives the focus back', async (name) => {
    const applySpy = vi.spyOn(api, 'applyQcRecheck')
    open(oneGlossaryLine)
    await screen.findByRole('dialog')
    await waitFor(() => expect(screen.getByRole('region', { name: 'Lines that fail QC' })).toHaveFocus())
    await userEvent.click(screen.getByRole('button', { name }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(applySpy).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Re-check QC' })).toHaveFocus()
  })

  test('a run that starts while the popup is open turns the move off', async () => {
    const view = open(oneGlossaryLine)
    await screen.findByRole('dialog')
    view.rerender(<QcRecheck slug="s" runActive={true} onApplied={() => {}} />)
    expect(screen.getByRole('button', { name: 'Move 1 line to Triage' })).toBeDisabled()
  })

  test('Re-check QC asks for one preview even when clicked twice before React re-renders', () => {
    const prevSpy = vi.spyOn(api, 'previewQcRecheck').mockReturnValue(new Promise(() => {}))

    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    const button = screen.getByRole('button', { name: 'Re-check QC' })
    act(() => {
      fireEvent.click(button)
      fireEvent.click(button)
    })

    expect(prevSpy).toHaveBeenCalledTimes(1)
  })

  test('the move calls apply once even on a double click and then onApplied', async () => {
    const preview: RecheckPreview = {
      checked: 10,
      would_send_back: 2,
      by_reason: { 'Too long for box': 2 },
      samples: [{ line_id: 1, label: 'Too long for box', reason: 'Too long for box', message: 'Wraps to 4 lines', translation: 'Text' }],
    }
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)

    let resolveApply!: (res: RecheckResult) => void
    const applyPromise = new Promise<RecheckResult>((resolve) => {
      resolveApply = resolve
    })
    const applySpy = vi.spyOn(api, 'applyQcRecheck').mockReturnValue(applyPromise)
    const onApplied = vi.fn()

    render(<QcRecheck slug="s" runActive={false} onApplied={onApplied} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    // Both clicks land before React re-renders, so only the ref guard (not `disabled`) can stop the second.
    const sendBackBtn = screen.getByRole('button', { name: 'Move 2 lines to Triage' })
    act(() => {
      fireEvent.click(sendBackBtn)
      fireEvent.click(sendBackBtn)
    })

    expect(applySpy).toHaveBeenCalledTimes(1)
    expect(onApplied).not.toHaveBeenCalled()

    await act(async () => {
      resolveApply({ checked: 10, sent_back: 2, by_reason: { 'Too long for box': 2 } })
    })

    expect(onApplied).toHaveBeenCalledTimes(1)
    expect(await findToast()).toHaveTextContent('Moved 2 lines to Triage.')
    expect(toastTone()).toBe('success')
  })

  test('a preview of 0 followed by an apply that moved lines says how many, not "none moved"', async () => {
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({ checked: 10, would_send_back: 0, by_reason: {}, samples: [] })
    vi.spyOn(api, 'applyQcRecheck').mockResolvedValue({ checked: 10, sent_back: 3, by_reason: { Glossary: 3 } })

    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(await findToast()).toHaveTextContent('Moved 3 lines to Triage.')
    expect(screen.queryByText(/none moved/)).toBeNull()
  })

  test('one line checked reads "1 line", not "1 lines"', async () => {
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({ checked: 1, would_send_back: 0, by_reason: {}, samples: [] })
    vi.spyOn(api, 'applyQcRecheck').mockResolvedValue({ checked: 1, sent_back: 0, by_reason: {} })

    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(await findToast()).toHaveTextContent('Re-checked 1 line: none moved to Triage.')
  })

  test('a preview of 1 reads "1 line" in the heading and on the button', async () => {
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({
      checked: 4,
      would_send_back: 1,
      by_reason: { Glossary: 1 },
      samples: [],
    })

    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(screen.getByRole('dialog', { name: '1 accepted line fails QC' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Move 1 line to Triage' })).toBeInTheDocument()
  })

  test('disabled while runActive', () => {
    render(<QcRecheck slug="s" runActive={true} onApplied={() => {}} />)
    const btn = screen.getByRole('button', { name: 'Re-check QC' })
    expect(btn).toBeDisabled()
    expect(btn).toHaveAttribute('title', 'A run is in progress')
  })

  test('a 409 from preview or apply shows its text', async () => {
    vi.spyOn(api, 'previewQcRecheck').mockRejectedValue(
      new api.ApiError(409, { detail: 'a run is in progress; wait for it to finish' }),
    )

    const { rerender } = render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(await findToast()).toHaveTextContent('a run is in progress; wait for it to finish')

    // Part B: apply 409
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue({
      checked: 5,
      would_send_back: 1,
      by_reason: { Glossary: 1 },
      samples: [],
    })
    vi.spyOn(api, 'applyQcRecheck').mockRejectedValue(
      new api.ApiError(409, { detail: 'a run is in progress; wait for it to finish' }),
    )

    rerender(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))
    await userEvent.click(screen.getByRole('button', { name: 'Move 1 line to Triage' }))

    expect(await findToast()).toHaveTextContent('a run is in progress; wait for it to finish')
  })

  test('Re-check QC spins while its preview is out', async () => {
    let finish: (value: RecheckPreview) => void = () => {}
    vi.spyOn(api, 'previewQcRecheck').mockReturnValue(new Promise((resolve) => (finish = resolve)))
    render(<QcRecheck slug="s" runActive={false} onApplied={() => {}} />)
    const button = screen.getByRole('button', { name: 'Re-check QC' })
    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-busy', 'true')
    await act(async () => finish({ checked: 1, would_send_back: 0, by_reason: {}, samples: [] }))
    expect(button).toHaveAttribute('aria-busy', 'false')
  })
})

beforeEach(mountToaster)
