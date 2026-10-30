import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '../../services/api'
import { detail, line, spotItem } from '../../test/factories'
import { SpotCheckDetail } from './SpotCheckDetail'

describe('SpotCheckDetail', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'getLineDetail').mockImplementation(async (_slug, id) => detail(id))
    vi.spyOn(api, 'getLineHistory').mockResolvedValue({ entries: [] })
  })

  it('renders header with title, speaker subtitle, and verdict pill', async () => {
    const item = spotItem(1, null, {
      line: line(1, {
        file_path: 'scenario/first.ks',
        ordinal: 42,
        line_type: 'dialogue',
        speaker_raw: 'Kotori',
      }),
    })

    const { rerender } = render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    const pane = await screen.findByRole('region', { name: 'Line detail' })
    expect(within(pane).getByRole('heading', { level: 3, name: 'scenario/first.ks, line 42' })).toBeInTheDocument()
    expect(within(pane).getByText('Dialogue, Kotori')).toBeInTheDocument()
    expect(within(pane).getByText('To check')).toBeInTheDocument()

    // Verdict 'good'
    rerender(
      <SpotCheckDetail
        slug="dc5"
        item={{ ...item, verdict: 'good' }}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )
    const header = pane.firstElementChild as HTMLElement
    expect(within(header).getByText('Looks good')).toBeInTheDocument()

    // Verdict 'back'
    rerender(
      <SpotCheckDetail
        slug="dc5"
        item={{ ...item, verdict: 'back' }}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )
    expect(within(header).getByText('Sent back')).toBeInTheDocument()
  })

  it('wraps the detail title and header', async () => {
    render(<SpotCheckDetail slug="dc5" item={spotItem(1)} busy={false} error={null} onVerdict={vi.fn()} />)
    const pane = await screen.findByRole('region', { name: 'Line detail' })
    const title = within(pane).getAllByRole('heading', { level: 3 })[0]
    expect(title).toHaveClass('wrap-anywhere')
    expect(title).not.toHaveClass('truncate')
    expect(title.parentElement?.parentElement).toHaveClass('flex-wrap')
    const subtitle = title.nextElementSibling
    expect(subtitle).toHaveClass('wrap-anywhere')
    expect(subtitle).not.toHaveClass('truncate')
  })

  it('renders context lines loaded from getLineDetail in ContextGrid', async () => {
    vi.spyOn(api, 'getLineDetail').mockResolvedValue({
      ...detail(1),
      before: [{ id: 10, speaker_raw: 'BeforeSpk', source: '前', translation: 'Prev line' }],
      after: [{ id: 11, speaker_raw: 'AfterSpk', source: '次', translation: 'Next line' }],
    })

    const item = spotItem(1)
    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    const contextGroup = await screen.findByRole('group', { name: 'Context' })
    expect(within(contextGroup).getByText('BeforeSpk')).toBeInTheDocument()
    expect(within(contextGroup).getByText('Prev line')).toBeInTheDocument()
    expect(within(contextGroup).getByText('AfterSpk')).toBeInTheDocument()
    expect(within(contextGroup).getByText('Next line')).toBeInTheDocument()
  })

  it('clicking Looks good calls onVerdict("good", null)', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    const goodBtn = await screen.findByRole('button', { name: 'Looks good' })
    expect(screen.queryByText('G looks good, S sends back')).toBeNull()
    await userEvent.click(goodBtn)

    expect(onVerdict).toHaveBeenCalledTimes(1)
    expect(onVerdict).toHaveBeenCalledWith('good', null)
  })

  it('typing wrong name then clicking Send back calls onVerdict("back", "wrong name")', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    const input = await screen.findByLabelText('Reason for sending back (optional)')
    await userEvent.type(input, 'wrong name')

    const backBtn = screen.getByRole('button', { name: 'Send back' })
    await userEvent.click(backBtn)

    expect(onVerdict).toHaveBeenCalledTimes(1)
    expect(onVerdict).toHaveBeenCalledWith('back', 'wrong name')
  })

  it('typing g and s into the reason input calls nothing', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    const input = await screen.findByLabelText('Reason for sending back (optional)')
    await userEvent.click(input)
    await userEvent.type(input, 'gs')

    expect(onVerdict).not.toHaveBeenCalled()
    expect(input).toHaveValue('gs')
  })

  it('pressing g with no focus calls it once', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    await screen.findByRole('button', { name: 'Looks good' })
    await userEvent.keyboard('g')

    expect(onVerdict).toHaveBeenCalledTimes(1)
    expect(onVerdict).toHaveBeenCalledWith('good', null)
  })

  it('pressing s with no focus calls onVerdict("back", reason or null)', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    await screen.findByRole('button', { name: 'Send back' })
    await userEvent.keyboard('s')

    expect(onVerdict).toHaveBeenCalledTimes(1)
    expect(onVerdict).toHaveBeenCalledWith('back', null)
  })

  it('pressing g while busy calls nothing', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={true}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    await screen.findByRole('button', { name: 'Looks good' })
    await userEvent.keyboard('g')

    expect(onVerdict).not.toHaveBeenCalled()
  })

  it('pressing keys with ctrl/alt/meta held calls nothing', async () => {
    const onVerdict = vi.fn()
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={onVerdict}
      />,
    )

    await screen.findByRole('button', { name: 'Looks good' })
    await userEvent.keyboard('{Control>}g{/Control}')
    await userEvent.keyboard('{Alt>}g{/Alt}')
    await userEvent.keyboard('{Meta>}g{/Meta}')

    expect(onVerdict).not.toHaveBeenCalled()
  })

  it('for item.verdict === "good" the Looks good button is disabled and Send back is enabled', async () => {
    const item = spotItem(1, 'good')

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    const goodBtn = await screen.findByRole('button', { name: 'Looks good' })
    const backBtn = screen.getByRole('button', { name: 'Send back' })

    expect(goodBtn).toBeDisabled()
    expect(backBtn).toBeEnabled()
  })

  it('for item.verdict === "back" the Send back button is disabled and Looks good is enabled', async () => {
    const item = spotItem(1, 'back')

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    const goodBtn = await screen.findByRole('button', { name: 'Looks good' })
    const backBtn = screen.getByRole('button', { name: 'Send back' })

    expect(goodBtn).toBeEnabled()
    expect(backBtn).toBeDisabled()
  })

  it('an error string is shown in an alert', async () => {
    const item = spotItem(1)

    render(
      <SpotCheckDetail
        slug="dc5"
        item={item}
        busy={false}
        error="Line has already changed"
        onVerdict={vi.fn()}
      />,
    )

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Line has already changed')
  })

  it('resets reason when the line changes', async () => {
    const item1 = spotItem(1, null, { reason: 'Initial reason' })
    const item2 = spotItem(2, null, { reason: null })

    const { rerender } = render(
      <SpotCheckDetail
        slug="dc5"
        item={item1}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    const input = await screen.findByLabelText('Reason for sending back (optional)')
    expect(input).toHaveValue('Initial reason')

    rerender(
      <SpotCheckDetail
        slug="dc5"
        item={item2}
        busy={false}
        error={null}
        onVerdict={vi.fn()}
      />,
    )

    await waitFor(() => {
      expect(input).toHaveValue('')
    })
  })
})
