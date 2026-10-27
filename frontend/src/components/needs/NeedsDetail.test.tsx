import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { detail, line } from '../../test/factories'
import { NeedsDetail } from './NeedsDetail'

describe('NeedsDetail Auto-fix', () => {
  const qcWarn = {
    qc_status: 'warning' as const,
    qc_issues: [{ rule: 'JP_PUNCTUATION', message: 'Fullwidth punctuation', severity: 'warning' as const }],
  }

  beforeEach(() => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  })

  test('Auto-fix button is disabled for a clean line', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', qc_status: 'clean' }) }),
    )
    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    expect(button).toBeDisabled()
  })

  test('Auto-fix button is enabled for a line with QC issues', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    expect(button).toBeEnabled()
  })

  test('Auto-fix button is disabled while another action is busy', async () => {
    let resolveRetranslate!: (val: any) => void
    const pendingRetranslate = new Promise((res) => {
      resolveRetranslate = res
    })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    vi.spyOn(api, 'retranslateLine').mockReturnValue(pendingRetranslate as any)

    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    const retranslateBtn = await screen.findByRole('button', { name: 'Re-translate' })
    const autofixBtn = screen.getByRole('button', { name: 'Auto-fix' })
    expect(autofixBtn).toBeEnabled()

    await userEvent.click(retranslateBtn)
    expect(autofixBtn).toBeDisabled()
    expect(screen.getByText('Waiting for the draft runner')).toBeInTheDocument()

    await act(async () => {
      resolveRetranslate(line(1, { translation: 'Hi again' }))
    })
  })

  test('click calls autofixLine once and shows busy label', async () => {
    let resolveAutofix!: (val: any) => void
    const pendingAutofix = new Promise((res) => {
      resolveAutofix = res
    })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    const autofix = vi.spyOn(api, 'autofixLine').mockReturnValue(pendingAutofix as any)

    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button)
    expect(autofix).toHaveBeenCalledTimes(1)
    expect(autofix).toHaveBeenCalledWith('s', 1)
    expect(screen.getByText('Waiting for the auto-fix runner')).toBeInTheDocument()
    expect(button).toBeDisabled()

    await act(async () => {
      resolveAutofix({
        line: line(1, { translation: 'Hi fixed', qc_status: 'clean' }),
        outcome: 'fixed',
        note: null,
      })
    })
  })

  test('Alt+Q calls autofixLine once', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: line(1, { translation: 'Hi fixed', qc_status: 'clean' }),
      outcome: 'fixed',
      note: null,
    })

    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).toHaveBeenCalledTimes(1)
    expect(autofix).toHaveBeenCalledWith('s', 1)
  })

  test('a kept result shows its note as a short message and changes nothing else', async () => {
    const getDetail = vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: line(1, { translation: 'Hi', ...qcWarn }),
      outcome: 'kept',
      note: 'recheck found 1 warning',
    })
    const onDone = vi.fn()
    const onRetranslated = vi.fn()
    const onDraft = vi.fn()

    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={onDone}
        onRetranslated={onRetranslated}
        draft="unsaved draft"
        onDraft={onDraft}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button)

    expect(await screen.findByText('Auto-fix kept the text: recheck found 1 warning')).toBeInTheDocument()
    // Changes nothing else:
    expect(onDone).not.toHaveBeenCalled()
    expect(onRetranslated).not.toHaveBeenCalled()
    expect(onDraft).not.toHaveBeenCalled()
    // getLineDetail should have only been called once (the initial load, not re-read)
    expect(getDetail).toHaveBeenCalledTimes(1)
  })

  test('a fixed result re-reads the line like Re-translate', async () => {
    let callCount = 0
    const getDetail = vi.spyOn(api, 'getLineDetail').mockImplementation(async () => {
      callCount++
      if (callCount === 1) {
        return detail(1, {
          line: line(1, { translation: 'Hi', ...qcWarn }),
          reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
        })
      }
      return detail(1, {
        line: line(1, { translation: 'Hi fixed', qc_status: 'clean' }),
        reasons: [],
      })
    })
    vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: line(1, { translation: 'Hi fixed', qc_status: 'clean' }),
      outcome: 'fixed',
      note: null,
    })
    const onDone = vi.fn()
    const onRetranslated = vi.fn()
    const onDraft = vi.fn()

    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={onDone}
        onRetranslated={onRetranslated}
        draft="old text"
        onDraft={onDraft}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button)

    await waitFor(() => expect(getDetail).toHaveBeenCalledTimes(2))
    expect(onDraft).toHaveBeenCalledWith(null)
    expect(onRetranslated).toHaveBeenCalledTimes(1)
    expect(onDone).not.toHaveBeenCalled()
  })

  test('shortcut hint includes Alt+Q auto-fixes', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    render(
      <NeedsDetail
        slug="s"
        lineId={1}
        onDone={vi.fn()}
        draft={null}
        onDraft={vi.fn()}
      />,
    )
    expect(
      await screen.findByText('Ctrl+Enter approves, Alt+R re-translates, Alt+Q auto-fixes'),
    ).toBeInTheDocument()
  })
})
