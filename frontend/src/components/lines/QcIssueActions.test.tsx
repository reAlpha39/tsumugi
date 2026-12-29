import { beforeEach } from 'vitest'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { line } from '../../test/factories'
import { QcIssueActions, type QcIssueActionsProps } from './QcIssueActions'
import { findToast, mountToaster, toastTone } from '../../test/toast'

const MESSAGE = 'Non-ASCII punctuation: 。'

function renderActions(props: Partial<QcIssueActionsProps> = {}) {
  return render(
    <QcIssueActions
      slug="s"
      lineId={1}
      rule="JP_PUNCTUATION"
      message={MESSAGE}
      severity="warning"
      onChanged={() => {}}
      {...props}
    />,
  )
}

const fixButton = () => screen.getByRole('button', { name: 'Fix punctuation' })
const dismissButton = () => screen.getByRole('button', { name: `Dismiss: ${MESSAGE}` })

describe('QcIssueActions', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('renders Fix punctuation and Dismiss for JP_PUNCTUATION warning', () => {
    renderActions()
    expect(fixButton()).toBeInTheDocument()
    expect(dismissButton()).toBeInTheDocument()
  })

  test.each([['fixPunctuation', fixButton, 'Punctuation fixed.'], ['dismissQcIssue', dismissButton, 'Issue dismissed.']] as const)('%s says so once the server took it', async (call, button, said) => {
    vi.spyOn(api, call).mockResolvedValue(line(1))
    renderActions()
    await userEvent.click(button())
    expect(await findToast()).toHaveTextContent(said)
    expect(toastTone()).toBe('success')
  })

  test('renders Dismiss but not Fix punctuation for other warnings', () => {
    renderActions({ rule: 'BOX_OVERFLOW' })
    expect(screen.queryByRole('button', { name: 'Fix punctuation' })).not.toBeInTheDocument()
    expect(dismissButton()).toBeInTheDocument()
  })

  test('each Dismiss button is named after its issue, and still reads Dismiss', () => {
    const { container } = renderActions({ rule: 'GLOSSARY_CONSISTENCY', message: 'Uses "brother" for 兄さん' })
    const button = screen.getByRole('button', { name: 'Dismiss: Uses "brother" for 兄さん' })
    expect(button).toHaveTextContent('Dismiss')
    expect(container.querySelectorAll('button')).toHaveLength(1)
  })

  test('renders nothing for an error severity', () => {
    const { container } = renderActions({ rule: 'TAG_PRESERVATION', severity: 'error' })
    expect(container).toBeEmptyDOMElement()
  })

  test('renders nothing for JP_PUNCTUATION if severity is error', () => {
    const { container } = renderActions({ severity: 'error' })
    expect(container).toBeEmptyDOMElement()
  })

  test('disabled prop disables both buttons', () => {
    renderActions({ disabled: true })
    expect(fixButton()).toBeDisabled()
    expect(dismissButton()).toBeDisabled()
  })

  test('heldTitle says why on the button that is held, and only there', () => {
    renderActions({ dismissDisabled: true, heldTitle: 'Approve or discard your edit first' })
    expect(dismissButton()).toHaveAttribute('title', 'Approve or discard your edit first')
    expect(fixButton()).not.toHaveAttribute('title')
  })

  test('fixDisabled disables Fix only, and heldTitle says why', () => {
    renderActions({ fixDisabled: true, heldTitle: 'Save or discard your edit first' })
    expect(fixButton()).toBeDisabled()
    expect(fixButton()).toHaveAttribute('title', 'Save or discard your edit first')
    expect(dismissButton()).toBeEnabled()
  })

  test('dismissDisabled disables Dismiss only', () => {
    renderActions({ dismissDisabled: true })
    expect(dismissButton()).toBeDisabled()
    expect(fixButton()).toBeEnabled()
  })

  test('the buttons keep the secondary button size, with no dead compact classes', () => {
    renderActions()
    for (const button of [fixButton(), dismissButton()]) {
      expect(button).toHaveClass('h-8', 'px-3')
      expect(button).not.toHaveClass('h-6')
      expect(button).not.toHaveClass('px-2')
    }
  })

  test('a click on a disabled Fix calls nothing', async () => {
    const fixSpy = vi.spyOn(api, 'fixPunctuation')
    renderActions({ fixDisabled: true })
    await userEvent.click(fixButton())
    expect(fixSpy).not.toHaveBeenCalled()
  })

  test('two clicks before React re-renders call the API once (the ref guard, not disabled)', async () => {
    const fixSpy = vi.spyOn(api, 'fixPunctuation').mockReturnValue(new Promise(() => {}))
    renderActions()
    const button = fixButton()
    act(() => {
      fireEvent.click(button)
      fireEvent.click(button)
    })
    expect(fixSpy).toHaveBeenCalledTimes(1)
  })

  test('two clicks on Dismiss before React re-renders call the API once', async () => {
    const dismissSpy = vi.spyOn(api, 'dismissQcIssue').mockReturnValue(new Promise(() => {}))
    renderActions({ rule: 'BOX_OVERFLOW' })
    const button = dismissButton()
    act(() => {
      fireEvent.click(button)
      fireEvent.click(button)
    })
    expect(dismissSpy).toHaveBeenCalledTimes(1)
  })

  test('Fix reports the updated line once the call settles', async () => {
    let resolveFix!: (value: ReturnType<typeof line>) => void
    vi.spyOn(api, 'fixPunctuation').mockReturnValue(
      new Promise<ReturnType<typeof line>>((resolve) => {
        resolveFix = resolve
      }),
    )
    const onChanged = vi.fn()
    renderActions({ onChanged })

    await userEvent.click(fixButton())
    expect(onChanged).not.toHaveBeenCalled()

    const updated = line(1, { translation: 'Fixed.' })
    await act(async () => {
      resolveFix(updated)
    })
    expect(onChanged).toHaveBeenCalledWith(updated, 'fix')
  })

  test('Dismiss sends the issue key, so one glossary term can be dismissed on its own', async () => {
    const dismissSpy = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(line(1))
    renderActions({ rule: 'GLOSSARY_CONSISTENCY', issueKey: '兄さん' })
    await userEvent.click(dismissButton())
    expect(dismissSpy).toHaveBeenCalledWith('s', 1, 'GLOSSARY_CONSISTENCY', '兄さん')
  })

  test('Dismiss without a key sends none', async () => {
    const dismissSpy = vi.spyOn(api, 'dismissQcIssue').mockResolvedValue(line(1))
    renderActions({ rule: 'BOX_OVERFLOW' })
    await userEvent.click(dismissButton())
    expect(dismissSpy).toHaveBeenCalledWith('s', 1, 'BOX_OVERFLOW', undefined)
  })

  test('onBusy is true while a call is in flight and false once it has settled', async () => {
    let resolveDismiss!: (value: ReturnType<typeof line>) => void
    vi.spyOn(api, 'dismissQcIssue').mockReturnValue(
      new Promise<ReturnType<typeof line>>((resolve) => {
        resolveDismiss = resolve
      }),
    )
    const onBusy = vi.fn()
    renderActions({ rule: 'BOX_OVERFLOW', onBusy })

    await userEvent.click(dismissButton())
    expect(onBusy.mock.calls).toEqual([[true]])

    await act(async () => {
      resolveDismiss(line(1))
    })
    expect(onBusy.mock.calls).toEqual([[true], [false]])
  })

  test('onBusy goes back to false when the call fails', async () => {
    vi.spyOn(api, 'fixPunctuation').mockRejectedValue(new ApiError(500, { detail: 'boom' }))
    const onBusy = vi.fn()
    renderActions({ onBusy })

    await userEvent.click(fixButton())
    await findToast()
    expect(onBusy.mock.calls).toEqual([[true], [false]])
  })

  test('a 409 shows its detail in role="alert"', async () => {
    vi.spyOn(api, 'dismissQcIssue').mockRejectedValue(
      new ApiError(409, { detail: 'cannot dismiss error issues' }),
    )
    renderActions({ rule: 'BOX_OVERFLOW' })

    await userEvent.click(dismissButton())

    const alert = await findToast()
    expect(alert).toHaveTextContent('cannot dismiss error issues')
  })
})

beforeEach(mountToaster)
