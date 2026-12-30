import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { detail, line } from '../../test/factories'
import type { LineOut } from '../../types'
import { NeedsDetail } from './NeedsDetail'
import { findToast, mountToaster, toastTone } from '../../test/toast'

describe('NeedsDetail Auto-fix', () => {
  const qcWarn = {
    qc_status: 'warning' as const,
    qc_issues: [{ rule: 'JP_PUNCTUATION', message: 'Fullwidth punctuation', severity: 'warning' as const }],
  }

  const qcReasons = [{ kind: 'qc' as const, label: 'Punctuation', message: 'Fullwidth punctuation' }]
  const renderDetail = () =>
    render(<NeedsDetail slug="s" lineId={1} onDone={vi.fn()} draft={null} onDraft={vi.fn()} />)

  beforeEach(() => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  })

  test('wraps the detail title and header', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1, { line: line(1, { file_path: 'scenario/longfilename.ks' }) }))
    renderDetail()
    const title = await screen.findByRole('heading', { level: 2, name: /scenario\/longfilename.ks/ })
    expect(title).toHaveClass('wrap-anywhere')
    expect(title).not.toHaveClass('truncate')
    expect(title.parentElement?.parentElement).toHaveClass('flex-wrap')
    const subtitle = title.nextElementSibling
    expect(subtitle).toHaveClass('wrap-anywhere')
    expect(subtitle).not.toHaveClass('truncate')
  })

  test('only the clicked button spins while its request is out', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1, { line: line(1, { translation: 'Hi', qc_status: 'clean' }) }))
    let finish: (value: unknown) => void = () => {}
    vi.spyOn(api, 'approveLine').mockReturnValue(new Promise((resolve) => (finish = resolve)) as never)
    renderDetail()
    const approve = await screen.findByRole('button', { name: 'Approve and next' })
    expect(screen.queryByTestId('button-spinner')).toBeNull()

    fireEvent.click(approve)
    expect(await screen.findByTestId('button-spinner')).toBeInTheDocument()
    expect(approve).toContainElement(screen.getByTestId('button-spinner'))
    expect(approve).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('button', { name: 'Re-translate' })).toHaveAttribute('aria-busy', 'false')

    await act(async () => finish(line(1)))
    expect(screen.queryByTestId('button-spinner')).toBeNull()
  })

  test('a reason whose message repeats its label shows the label once', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Glossary', message: 'Glossary: いっくん should be Ikkun' }],
      }),
    )
    renderDetail()
    const reason = (await screen.findByText(/いっくん should be Ikkun/)).closest('li')
    expect(reason).toHaveTextContent(/^Glossary: いっくん should be Ikkun$/)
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
        draft={null}
        onDraft={onDraft}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button)

    expect(await findToast()).toHaveTextContent('Line 1: Auto-fix: recheck found 1 warning')
    // Changes nothing else:
    expect(onDone).not.toHaveBeenCalled()
    expect(onRetranslated).not.toHaveBeenCalled()
    expect(onDraft).not.toHaveBeenCalled()
    // It only re-reads, so the History pane can show the backend's "Flagged" entry
    await waitFor(() => expect(getDetail).toHaveBeenCalledTimes(2))
  })

  test('a kept result re-reads the History pane', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, {
        line: line(1, { translation: 'Hi', ...qcWarn }),
        reasons: [{ kind: 'qc', label: 'Punctuation', message: 'Fullwidth punctuation' }],
      }),
    )
    const history = vi.mocked(api.getLineHistory)
    vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: line(1, { translation: 'Hi', ...qcWarn }),
      outcome: 'kept',
      note: 'Kept the old text. Still open: Fullwidth punctuation',
    })
    renderDetail()
    await userEvent.click(await screen.findByRole('button', { name: 'Auto-fix' }))
    await screen.findByText(/^Line 1: Auto-fix: /)
    await waitFor(() => expect(history).toHaveBeenCalledTimes(2))
  })

  test.each([
    ['a note', 'recheck found 1 warning', 'Auto-fix: recheck found 1 warning'],
    ['no note', null, 'Auto-fix kept the old text.'],
    ['an empty note', '', 'Auto-fix kept the old text.'],
  ])('a kept result with %s reads %j as an info toast, never "null"', async (_name, note, expected) => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', ...qcWarn }), reasons: qcReasons }),
    )
    vi.spyOn(api, 'autofixLine').mockResolvedValue({ line: line(1, { translation: 'Hi', ...qcWarn }), outcome: 'kept', note })
    renderDetail()
    await userEvent.click(await screen.findByRole('button', { name: 'Auto-fix' }))
    expect(await findToast()).toHaveTextContent(`Line 1: ${expected}`)
    expect(toastTone()).toBe('info')
  })

  test('Alt+Q on a clean line does nothing', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', qc_status: 'clean' }) }),
    )
    const autofix = vi.spyOn(api, 'autofixLine')
    renderDetail()
    await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).not.toHaveBeenCalled()
  })

  test('a held Alt+Q (a repeating keydown) after a kept result calls autofixLine no further times', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', ...qcWarn }), reasons: qcReasons }),
    )
    const autofix = vi.spyOn(api, 'autofixLine').mockResolvedValue({
      line: line(1, { translation: 'Hi', ...qcWarn }),
      outcome: 'kept',
      note: 'nothing better',
    })
    renderDetail()
    await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.keyboard('{Alt>}q{/Alt}')
    await screen.findByRole('status')
    expect(autofix).toHaveBeenCalledTimes(1)

    const notPrevented = fireEvent.keyDown(window, { altKey: true, code: 'KeyQ', key: 'q', repeat: true })
    expect(notPrevented).toBe(false) // the key is still swallowed
    expect(autofix).toHaveBeenCalledTimes(1)
  })

  test('Alt+Q on an orphaned line does nothing', async () => {
    const orphan = line(1, { status: 'orphaned', translation: 'Old', ...qcWarn })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: orphan, reasons: [{ kind: 'orphaned', label: 'Orphaned', message: 'Disappeared' }] }),
    )
    const autofix = vi.spyOn(api, 'autofixLine')
    renderDetail()
    await screen.findByRole('button', { name: 'Discard translation' })
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).not.toHaveBeenCalled()
  })

  test('Alt+Q while another action is in flight does nothing', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', ...qcWarn }), reasons: qcReasons }),
    )
    let resolveRetranslate!: (val: LineOut) => void
    vi.spyOn(api, 'retranslateLine').mockReturnValue(
      new Promise<LineOut>((res) => {
        resolveRetranslate = res
      }),
    )
    const autofix = vi.spyOn(api, 'autofixLine')
    renderDetail()
    await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
    expect(screen.getByText('Waiting for the draft runner')).toBeInTheDocument()
    await userEvent.keyboard('{Alt>}q{/Alt}')
    expect(autofix).not.toHaveBeenCalled()

    await act(async () => {
      resolveRetranslate(line(1, { translation: 'Hi again' }))
    })
  })

  test('the disabled Auto-fix button on a clean line says why', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', qc_status: 'clean' }) }),
    )
    renderDetail()
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('title', 'Nothing to fix: no open QC issue')
  })

  test('Auto-fix names its key when it is enabled, and has no title while another action is busy', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(
      detail(1, { line: line(1, { translation: 'Hi', ...qcWarn }), reasons: qcReasons }),
    )
    let resolveRetranslate!: (val: LineOut) => void
    vi.spyOn(api, 'retranslateLine').mockReturnValue(
      new Promise<LineOut>((res) => {
        resolveRetranslate = res
      }),
    )
    renderDetail()
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    expect(button).toBeEnabled()
    expect(button).toHaveAttribute('title', 'Alt+Q')

    await userEvent.click(screen.getByRole('button', { name: 'Re-translate' }))
    expect(button).toBeDisabled()
    expect(button).not.toHaveAttribute('title')

    await act(async () => {
      resolveRetranslate(line(1, { translation: 'Hi again' }))
    })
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
        draft={null}
        onDraft={onDraft}
      />,
    )
    const button = await screen.findByRole('button', { name: 'Auto-fix' })
    await userEvent.click(button)

    await waitFor(() => expect(getDetail).toHaveBeenCalledTimes(2))
    expect(onRetranslated).toHaveBeenCalledTimes(1)
    expect(onDone).not.toHaveBeenCalled()
  })

  test('does not show shortcut hints in the action bar', async () => {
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
    await screen.findByRole('button', { name: 'Auto-fix' })
    expect(screen.queryByText('Ctrl+Enter approves, Alt+R re-translates, Alt+Q auto-fixes')).toBeNull()
  })
})

describe('NeedsDetail with an unsaved edit', () => {
  const warned = {
    qc_status: 'warning' as const,
    qc_issues: [{ rule: 'JP_PUNCTUATION', message: 'Fullwidth punctuation', severity: 'warning' as const }],
  }
  const reasons = [
    { kind: 'qc' as const, label: 'Punctuation', message: 'Fullwidth punctuation', rule: 'JP_PUNCTUATION', key: '', severity: 'warning' as const },
  ]
  const HELD = 'Approve or discard your edit first'
  const props = { slug: 's', lineId: 1, onDone: vi.fn() }

  beforeEach(() => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
    vi.spyOn(api, 'previewLine').mockResolvedValue({ ...line(1).preview, lines: ['Mine'] })
    vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1, { line: line(1, { translation: 'Hi', ...warned }), reasons }))
  })

  test('holds everything that would replace the text or drop the line, and says why', async () => {
    render(<NeedsDetail {...props} draft="Mine" onDraft={vi.fn()} />)
    for (const name of ['Re-translate', 'Auto-fix', 'Fix punctuation', 'Dismiss: Fullwidth punctuation']) {
      const button = await screen.findByRole('button', { name })
      expect(button).toBeDisabled()
      expect(button).toHaveAttribute('title', HELD)
    }
    expect(screen.getByRole('button', { name: 'Approve and next' })).toBeEnabled()
  })

  test('Alt+R and Alt+Q in the box do not replace it', async () => {
    const retranslate = vi.spyOn(api, 'retranslateLine')
    const autofix = vi.spyOn(api, 'autofixLine')
    render(<NeedsDetail {...props} draft="Mine" onDraft={vi.fn()} />)
    const box = await screen.findByRole('textbox', { name: 'Translation' })
    fireEvent.keyDown(box, { code: 'KeyR', altKey: true })
    fireEvent.keyDown(box, { code: 'KeyQ', altKey: true })
    expect(retranslate).not.toHaveBeenCalled()
    expect(autofix).not.toHaveBeenCalled()
  })

  test('is marked, and Discard edit drops it', async () => {
    const onDraft = vi.fn()
    const { rerender } = render(<NeedsDetail {...props} draft="Mine" onDraft={onDraft} />)
    expect(await screen.findByText(/^Unsaved edit/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Discard edit' }))
    expect(onDraft).toHaveBeenCalledWith(null)
    rerender(<NeedsDetail {...props} draft={null} onDraft={onDraft} />)
    expect(screen.queryByText(/^Unsaved edit/)).toBeNull()
  })

  test('typing the saved text back is no edit', async () => {
    const onDraft = vi.fn()
    render(<NeedsDetail {...props} draft="Hi!" onDraft={onDraft} />)
    fireEvent.change(await screen.findByRole('textbox', { name: 'Translation' }), { target: { value: 'Hi' } })
    expect(onDraft).toHaveBeenCalledWith(null)
  })

  test('the game window follows it', async () => {
    render(<NeedsDetail {...props} draft="Mine" onDraft={vi.fn()} />)
    await waitFor(() => expect(api.previewLine).toHaveBeenCalledWith('s', 1, 'Mine'))
    expect(await screen.findByText('Mine', { selector: ':not(textarea)' })).toBeInTheDocument()
  })

  test('approving saves it, approves and says so once', async () => {
    const onDraft = vi.fn()
    const onDone = vi.fn()
    vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Mine', qc_status: 'clean' }))
    vi.spyOn(api, 'approveLine').mockResolvedValue(line(1, { translation: 'Mine', status: 'approved' }))
    render(<NeedsDetail {...props} onDone={onDone} draft="Mine" onDraft={onDraft} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' }))
    expect(await findToast()).toHaveTextContent('Line approved.')
    expect(toastTone()).toBe('success')
    expect(onDraft).toHaveBeenCalledWith(null)
    expect(onDone).toHaveBeenCalledWith(1)
  })

  test('saved but still with QC errors: a warning, no approval, and the edit is no longer unsaved', async () => {
    const onDraft = vi.fn()
    const issue = { rule: 'X', message: 'Tag lost', severity: 'error' as const }
    vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Mine', qc_status: 'error', qc_issues: [issue] }))
    const approve = vi.spyOn(api, 'approveLine')
    render(<NeedsDetail {...props} draft="Mine" onDraft={onDraft} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' }))
    expect(await findToast()).toHaveTextContent('Line 1 is saved, but QC still finds errors, so it ships as the original Japanese until fixed: Tag lost')
    expect(toastTone()).toBe('warning')
    expect(onDraft).toHaveBeenCalledWith(null)
    expect(approve).not.toHaveBeenCalled()
  })

  test('saved but the approve fails: the box keeps the saved text', async () => {
    vi.spyOn(api, 'editLine').mockResolvedValue(line(1, { translation: 'Mine', qc_status: 'clean' }))
    vi.spyOn(api, 'approveLine').mockRejectedValue(new Error('boom'))
    function Host() {
      const [draft, setDraft] = useState<string | null>('Mine')
      return <NeedsDetail {...props} draft={draft} onDraft={setDraft} />
    }
    render(<Host />)
    await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' }))
    expect(await findToast()).toHaveTextContent('Could not approve the line.')
    expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Mine')
    expect(screen.queryByText(/^Unsaved edit/)).toBeNull()
  })

  test('the box cannot be typed in while a call that replaces its text is out', async () => {
    let finish!: (value: LineOut) => void
    vi.spyOn(api, 'retranslateLine').mockReturnValue(new Promise<LineOut>((resolve) => (finish = resolve)))
    render(<NeedsDetail {...props} draft={null} onDraft={vi.fn()} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Re-translate' }))
    expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveAttribute('readonly')
    await act(async () => finish(line(1, { translation: 'Hello' })))
    expect(screen.getByRole('textbox', { name: 'Translation' })).not.toHaveAttribute('readonly')
    expect(await findToast()).toHaveTextContent(`Line ${line(1).ordinal} re-translated.`)
  })
})

describe('NeedsDetail switching lines', () => {
  const deferred = <T,>() => {
    let resolve!: (value: T) => void
    const promise = new Promise<T>((res) => (resolve = res))
    return { promise, resolve }
  }
  const draw = (id: number, path: string) =>
    detail(id, { line: line(id, { file_path: path, translation: `Hi ${id}`, qc_status: 'clean' }) })
  const props = { slug: 's', onDone: vi.fn(), onDraft: vi.fn() }

  beforeEach(() => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  })

  test('the approve, re-translate and auto-fix keys do nothing while the next line is still loading', async () => {
    const next = deferred<ReturnType<typeof draw>>()
    vi.spyOn(api, 'getLineDetail').mockImplementation((_s, id) =>
      id === 1 ? Promise.resolve(draw(1, 'a.ks')) : next.promise,
    )
    const approve = vi.spyOn(api, 'approveLine')
    const retranslate = vi.spyOn(api, 'retranslateLine')
    const autofix = vi.spyOn(api, 'autofixLine')
    const { rerender } = render(<NeedsDetail {...props} lineId={1} draft={null} />)
    await screen.findByRole('heading', { level: 2, name: 'a.ks, line 1' })

    rerender(<NeedsDetail {...props} lineId={2} draft={null} />)
    fireEvent.keyDown(window, { code: 'Enter', ctrlKey: true })
    fireEvent.keyDown(window, { code: 'KeyR', altKey: true })
    fireEvent.keyDown(window, { code: 'KeyQ', altKey: true })
    expect(approve).not.toHaveBeenCalled()
    expect(retranslate).not.toHaveBeenCalled()
    expect(autofix).not.toHaveBeenCalled()

    approve.mockResolvedValue(line(2, { status: 'approved' }))
    await act(async () => next.resolve(draw(2, 'b.ks')))
    await screen.findByRole('heading', { level: 2, name: 'b.ks, line 2' })
    fireEvent.keyDown(window, { code: 'Enter', ctrlKey: true })
    await waitFor(() => expect(approve).toHaveBeenCalledWith('s', 2))
    expect(approve).not.toHaveBeenCalledWith('s', 1)
  })

  test('keeps the previous line on screen, busy and inert, until the next one arrives', async () => {
    const next = deferred<ReturnType<typeof draw>>()
    vi.spyOn(api, 'getLineDetail').mockImplementation((_s, id) =>
      id === 1 ? Promise.resolve(draw(1, 'a.ks')) : next.promise,
    )
    const { rerender } = render(<NeedsDetail {...props} lineId={1} draft={null} />)
    await screen.findByRole('heading', { level: 2, name: 'a.ks, line 1' })

    rerender(<NeedsDetail {...props} lineId={2} draft="typed for two" />)
    const pane = screen.getByRole('region', { name: 'Line detail' })
    expect(screen.getByRole('heading', { level: 2, name: 'a.ks, line 1' })).toBeInTheDocument()
    expect(pane).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hi 1')
    expect(screen.getByRole('button', { name: 'Approve and next' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Re-translate' })).toBeDisabled()

    await act(async () => next.resolve(draw(2, 'b.ks')))
    expect(await screen.findByRole('heading', { level: 2, name: 'b.ks, line 2' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Line detail' })).toHaveAttribute('aria-busy', 'false')
    expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('typed for two')
    expect(screen.getByRole('button', { name: 'Approve and next' })).toBeEnabled()
  })

  test('an error or message from the previous line does not carry over', async () => {
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => draw(id, `f${id}.ks`))
    vi.spyOn(api, 'approveLine').mockRejectedValue(new Error('boom'))
    const { rerender } = render(<NeedsDetail {...props} lineId={1} draft={null} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Approve and next' }))
    expect(await findToast()).toBeInTheDocument()

    rerender(<NeedsDetail {...props} lineId={2} draft={null} />)
    await screen.findByRole('heading', { level: 2, name: 'f2.ks, line 2' })
    expect(screen.getAllByRole('alert')).toHaveLength(1) // only the toast, nothing in the new line's detail
  })

  test('a failed load of the next line says so instead of showing the previous one as current', async () => {
    vi.spyOn(api, 'getLineDetail').mockImplementation((_s, id) =>
      id === 1 ? Promise.resolve(draw(1, 'a.ks')) : Promise.reject(new Error('nope')),
    )
    const { rerender } = render(<NeedsDetail {...props} lineId={1} draft={null} />)
    await screen.findByRole('heading', { level: 2, name: 'a.ks, line 1' })
    rerender(<NeedsDetail {...props} lineId={2} draft={null} />)
    expect(await screen.findByText('Could not load the line.')).toBeInTheDocument()
  })
})

describe('NeedsDetail keeps the keyboard in the line', () => {
  const body = () => screen.getByRole('region', { name: 'Detail body' })
  const button = (name: string) => screen.findByRole('button', { name })

  beforeEach(() => {
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_s, id) => detail(id, { line: line(id, { translation: `Hi ${id}`, qc_status: 'clean' }) }))
    vi.spyOn(api, 'approveLine').mockResolvedValue(line(1, { status: 'approved' }))
  })

  /** Moves to line 2 when line 1 is done, as the page does. */
  function Queue() {
    const [id, setId] = useState(1)
    return (
      <>
        <button type="button" onClick={() => setId(2)}>Other line</button>
        <NeedsDetail slug="s" lineId={id} onDone={() => setId(2)} draft={null} onDraft={vi.fn()} />
      </>
    )
  }

  test('Approve and next lands on the next line, not on its Approve button, so a held Enter approves one line', async () => {
    render(<Queue />)
    ;(await button('Approve and next')).focus()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hi 2'))
    expect(body()).toHaveFocus()
  })

  test('Ctrl+Enter from the editor stays in the editor', async () => {
    render(<Queue />)
    const box = await screen.findByRole('textbox', { name: 'Translation' })
    await userEvent.click(box)
    fireEvent.keyDown(box, { code: 'Enter', ctrlKey: true })
    await waitFor(() => expect(box).toHaveValue('Hi 2'))
    expect(box).toHaveFocus()
  })

  test('a line picked elsewhere leaves the focus where it was', async () => {
    render(<Queue />)
    await button('Approve and next')
    await userEvent.click(screen.getByRole('button', { name: 'Other line' }))
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Translation' })).toHaveValue('Hi 2'))
    expect(screen.getByRole('button', { name: 'Other line' })).toHaveFocus()
  })

  test('the first line does not take the focus', async () => {
    render(<Queue />)
    await button('Approve and next')
    expect(document.body).toHaveFocus()
  })

  test('a failed Approve gives the button back', async () => {
    vi.spyOn(api, 'approveLine').mockRejectedValue(new Error('boom'))
    render(<Queue />)
    const approve = await button('Approve and next')
    approve.focus()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(approve).toBeEnabled())
    expect(approve).toHaveFocus()
  })
})

describe('NeedsDetail History read', () => {
  test('starts with the line detail, not after it, and reads once', async () => {
    let answer: (value: ReturnType<typeof detail>) => void = () => undefined
    vi.spyOn(api, 'getLineDetail').mockReturnValue(new Promise((resolve) => (answer = resolve)))
    const history = vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
    render(<NeedsDetail slug="s" lineId={1} onDone={vi.fn()} draft={null} onDraft={vi.fn()} />)
    expect(history).toHaveBeenCalledWith('s', 1)
    await act(async () => answer(detail(1)))
    expect(await screen.findByText('No history yet')).toBeInTheDocument()
    expect(history).toHaveBeenCalledTimes(1)
  })

  test('the next line reads its history while its detail is still pending', async () => {
    const get = vi.spyOn(api, 'getLineDetail').mockResolvedValue(detail(1))
    const history = vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
    const props = { slug: 's', onDone: vi.fn(), draft: null, onDraft: vi.fn() }
    const { rerender } = render(<NeedsDetail {...props} lineId={1} />)
    await screen.findByText('No history yet')
    get.mockReturnValue(new Promise(() => undefined))
    rerender(<NeedsDetail {...props} lineId={2} />)
    expect(history).toHaveBeenLastCalledWith('s', 2)
  })
})

beforeEach(mountToaster)
