import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { QcRecheckRecord, RecheckPreview, RecheckResult } from '../../types'
import { QcRecheck } from './QcRecheck'

describe('QcRecheck', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('no record shows no note', () => {
    render(<QcRecheck slug="s" record={null} runActive={false} onApplied={() => {}} />)
    expect(screen.queryByText(/QC sent/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Re-check QC' })).toBeInTheDocument()
  })

  test('a record shows the note with 1 line and 2 lines pluralised', () => {
    const record1: QcRecheckRecord = {
      at: new Date(Date.now() - 120_000).toISOString(),
      cause: 'Re-check QC',
      checked: 10,
      sent_back: 1,
      by_reason: { Glossary: 1 },
    }
    const { rerender } = render(<QcRecheck slug="s" record={record1} runActive={false} onApplied={() => {}} />)
    expect(screen.getByText(/QC sent 1 line back, 2 minutes ago, after Re-check QC: Glossary 1/)).toBeInTheDocument()

    const record2: QcRecheckRecord = {
      at: new Date(Date.now() - 120_000).toISOString(),
      cause: 'box settings',
      checked: 10,
      sent_back: 2,
      by_reason: { 'Too long for box': 2 },
    }
    rerender(<QcRecheck slug="s" record={record2} runActive={false} onApplied={() => {}} />)
    expect(screen.getByText(/QC sent 2 lines back, 2 minutes ago, after box settings: Too long for box 2/)).toBeInTheDocument()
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

    render(<QcRecheck slug="s" record={null} runActive={false} onApplied={onApplied} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(prevSpy).toHaveBeenCalledWith('s')
    expect(applySpy).toHaveBeenCalledWith('s')
    expect(screen.queryByRole('button', { name: /Send back/ })).toBeNull()
    expect(screen.getByText('Re-checked 10 lines: none sent back')).toBeInTheDocument()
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

    render(<QcRecheck slug="s" record={null} runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(screen.getByText('Re-checked 0 lines: none sent back')).toBeInTheDocument()
  })

  test('a preview of N shows reasons, samples and the confirm, and Cancel never calls apply', async () => {
    const preview: RecheckPreview = {
      checked: 15,
      would_send_back: 2,
      by_reason: { 'Too long for box': 2 },
      samples: [
        { line_id: 42, label: 'Too long for box', message: 'Wraps to 4 lines', translation: 'Long dialogue line' },
      ],
    }
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)
    const applySpy = vi.spyOn(api, 'applyQcRecheck')

    render(<QcRecheck slug="s" record={null} runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(screen.getByText(/Too long for box: 2/)).toBeInTheDocument()
    expect(screen.getByText(/#42/)).toBeInTheDocument()
    expect(screen.getByText(/Long dialogue line/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Send back 2 lines/ })).toBeInTheDocument()

    const cancelBtn = screen.getByRole('button', { name: 'Cancel' })
    await userEvent.click(cancelBtn)

    expect(applySpy).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: /Send back/ })).toBeNull()
  })

  test('Send back calls apply once even on a double click and then onApplied', async () => {
    const preview: RecheckPreview = {
      checked: 10,
      would_send_back: 2,
      by_reason: { 'Too long for box': 2 },
      samples: [{ line_id: 1, label: 'Too long for box', message: 'Wraps to 4 lines', translation: 'Text' }],
    }
    vi.spyOn(api, 'previewQcRecheck').mockResolvedValue(preview)

    let resolveApply!: (res: RecheckResult) => void
    const applyPromise = new Promise<RecheckResult>((resolve) => {
      resolveApply = resolve
    })
    const applySpy = vi.spyOn(api, 'applyQcRecheck').mockReturnValue(applyPromise)
    const onApplied = vi.fn()

    render(<QcRecheck slug="s" record={null} runActive={false} onApplied={onApplied} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    const sendBackBtn = screen.getByRole('button', { name: /Send back 2 lines/ })
    await userEvent.click(sendBackBtn)
    await userEvent.click(sendBackBtn)

    expect(applySpy).toHaveBeenCalledTimes(1)
    expect(onApplied).not.toHaveBeenCalled()

    await act(async () => {
      resolveApply({ checked: 10, sent_back: 2, by_reason: { 'Too long for box': 2 } })
    })

    expect(onApplied).toHaveBeenCalledTimes(1)
    expect(screen.getByText(/sent back 2/)).toBeInTheDocument()
  })

  test('disabled while runActive', () => {
    render(<QcRecheck slug="s" record={null} runActive={true} onApplied={() => {}} />)
    const btn = screen.getByRole('button', { name: 'Re-check QC' })
    expect(btn).toBeDisabled()
    expect(btn).toHaveAttribute('title', 'A run is in progress')
  })

  test('a 409 from preview or apply shows its text', async () => {
    vi.spyOn(api, 'previewQcRecheck').mockRejectedValue(
      new api.ApiError(409, { detail: 'a run is in progress; wait for it to finish' }),
    )

    const { rerender } = render(<QcRecheck slug="s" record={null} runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))

    expect(screen.getByRole('alert')).toHaveTextContent('a run is in progress; wait for it to finish')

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

    rerender(<QcRecheck slug="s" record={null} runActive={false} onApplied={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Re-check QC' }))
    await userEvent.click(screen.getByRole('button', { name: /Send back 1 line/ }))

    expect(screen.getByRole('alert')).toHaveTextContent('a run is in progress; wait for it to finish')
  })
})
