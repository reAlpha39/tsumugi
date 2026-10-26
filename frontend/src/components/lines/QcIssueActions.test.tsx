import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { ApiError } from '../../services/api'
import { line } from '../../test/factories'
import { QcIssueActions } from './QcIssueActions'

describe('QcIssueActions', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('renders Fix punctuation and Dismiss for JP_PUNCTUATION warning', () => {
    render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="JP_PUNCTUATION"
        severity="warning"
        onChanged={() => {}}
      />,
    )
    expect(screen.getByRole('button', { name: 'Fix punctuation' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dismiss' })).toBeInTheDocument()
  })

  test('renders Dismiss but not Fix punctuation for other warnings', () => {
    render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="BOX_OVERFLOW"
        severity="warning"
        onChanged={() => {}}
      />,
    )
    expect(screen.queryByRole('button', { name: 'Fix punctuation' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dismiss' })).toBeInTheDocument()
  })

  test('renders nothing for an error severity', () => {
    const { container } = render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="TAG_PRESERVATION"
        severity="error"
        onChanged={() => {}}
      />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  test('renders nothing for JP_PUNCTUATION if severity is error', () => {
    const { container } = render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="JP_PUNCTUATION"
        severity="error"
        onChanged={() => {}}
      />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  test('disabled prop disables both buttons', () => {
    render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="JP_PUNCTUATION"
        severity="warning"
        disabled={true}
        onChanged={() => {}}
      />,
    )
    expect(screen.getByRole('button', { name: 'Fix punctuation' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Dismiss' })).toBeDisabled()
  })

  test('double click calls API once while call is in flight', async () => {
    let resolveFix!: (value: ReturnType<typeof line>) => void
    const fixPromise = new Promise<ReturnType<typeof line>>((resolve) => {
      resolveFix = resolve
    })
    const fixSpy = vi.spyOn(api, 'fixPunctuation').mockReturnValue(fixPromise)
    const onChanged = vi.fn()

    render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="JP_PUNCTUATION"
        severity="warning"
        onChanged={onChanged}
      />,
    )

    const fixBtn = screen.getByRole('button', { name: 'Fix punctuation' })
    await userEvent.click(fixBtn)
    await userEvent.click(fixBtn)

    expect(fixSpy).toHaveBeenCalledTimes(1)

    const updated = line(1, { translation: 'Fixed.' })
    await act(async () => {
      resolveFix(updated)
    })
    await vi.waitFor(() => expect(onChanged).toHaveBeenCalledWith(updated, 'fix'))
  })

  test('a 409 shows its detail in role="alert"', async () => {
    vi.spyOn(api, 'dismissQcIssue').mockRejectedValue(
      new ApiError(409, { detail: 'cannot dismiss error issues' }),
    )

    render(
      <QcIssueActions
        slug="s"
        lineId={1}
        rule="BOX_OVERFLOW"
        severity="warning"
        onChanged={() => {}}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('cannot dismiss error issues')
  })
})
