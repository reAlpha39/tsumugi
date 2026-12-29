import { beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { MemoryRouter } from 'react-router'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { findToast, mountToaster } from '../../test/toast'
import type { RunnerView } from '../../types'
import { PipelineStages } from './PipelineStages'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false }
const codex: RunnerView = { ...local, name: 'sol', type: 'codex', base_url: null }
const agy: RunnerView = { ...codex, name: 'hydrogen', type: 'agy' }

const USES = 'Uses the Review runner'
const NEEDS = 'Needs a Review runner'

function renderStages(props: Partial<ComponentProps<typeof PipelineStages>> = {}) {
  return render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ review: 'sol' }} runners={[local, codex, agy]} {...props} />,
    { wrapper: MemoryRouter },
  )
}
const toggle = () => screen.getByRole('switch', { name: 'Read-through' })
const row = () => within(toggle().closest('.grid') as HTMLElement)
/** Off for a click but never natively disabled, which would drop the keyboard focus. */
const expectBlocked = (blocked: boolean) => {
  expect(toggle()).not.toHaveAttribute('disabled')
  if (blocked) expect(toggle()).toHaveAttribute('aria-disabled', 'true')
  else expect(toggle()).not.toHaveAttribute('aria-disabled')
}

beforeEach(mountToaster)

test('the row says what the stage does and links to the routes with their count', () => {
  renderStages({ routeCount: 3 })
  expect(row().getByText('Reads each route once in story order, in place of Review, Re-review and Escalate.')).toBeInTheDocument()
  expect(row().getByRole('link', { name: 'Routes (3)' })).toHaveAttribute('href', '/p/s/reference?tab=routes')
})

test('with no routes the link still counts them', () => {
  renderStages({ routeCount: 0 })
  expect(row().getByRole('link', { name: 'Routes (0)' })).toBeInTheDocument()
})

test.each(['sol', 'local', 'hydrogen'])('with %s for Review the switch saves each change', async (review) => {
  const upd = vi
    .spyOn(api, 'updateProject')
    .mockResolvedValueOnce(project({}, { route_review: true }))
    .mockResolvedValueOnce(project({}, { route_review: false }))
  renderStages({ stageRunners: { review } })
  expect(toggle()).not.toBeChecked()
  expect(toggle()).toHaveAccessibleDescription(USES)

  await userEvent.click(toggle())
  expect(upd).toHaveBeenLastCalledWith('s', { route_review: true })
  await waitFor(() => expect(toggle()).toBeChecked())

  await userEvent.click(toggle())
  expect(upd).toHaveBeenLastCalledWith('s', { route_review: false })
  await waitFor(() => expect(toggle()).not.toBeChecked())
})

test.each([
  ['off', ''],
  ['a runner that left the settings', 'gone'],
])('with Review %s the switch cannot be turned on and says what it needs', async (_, review) => {
  const upd = vi.spyOn(api, 'updateProject')
  renderStages({ stageRunners: { review } })
  expectBlocked(true)
  await userEvent.click(toggle())
  expect(upd).not.toHaveBeenCalled()
  expect(toggle()).toHaveAccessibleDescription(NEEDS)
  expect(row().getByText(NEEDS)).toHaveClass('text-muted')
  expect(row().queryByText(USES)).not.toBeInTheDocument()
})

test('a switch left on without a Review runner is flagged, can still be turned off and keeps the focus', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}, { route_review: false }))
  renderStages({ routeReview: true, stageRunners: { review: '' } })
  expect(toggle()).toBeChecked()
  expectBlocked(false)
  expect(row().getByText(NEEDS)).toHaveClass('text-crimson')
  expect(row().getByText(NEEDS).querySelector('svg')).toBeInTheDocument()

  await userEvent.click(toggle())
  expect(upd).toHaveBeenCalledWith('s', { route_review: false })
  await waitFor(() => expect(toggle()).not.toBeChecked())
  expectBlocked(true)
  expect(toggle()).toHaveFocus()
  expect(row().getByText(NEEDS)).toHaveClass('text-muted')
})

test('the switch follows a Review runner chosen on this page', async () => {
  vi.spyOn(api, 'updateProject')
    .mockResolvedValueOnce(project({}, { stage_runners: { review: 'sol' } }))
    .mockResolvedValueOnce(project({}, { stage_runners: { review: '' } }))
  renderStages({ stageRunners: { review: '' } })
  expectBlocked(true)

  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'sol')
  await waitFor(() => expectBlocked(false))
  expect(row().getByText(USES)).toBeInTheDocument()

  await userEvent.selectOptions(screen.getByLabelText('Review runner'), '')
  await waitFor(() => expect(row().getByText(NEEDS)).toBeInTheDocument())
  await waitFor(() => expectBlocked(true))
})

test('while a save is pending the switch takes no second change and keeps the focus', async () => {
  let resolveSave: (value: Awaited<ReturnType<typeof api.updateProject>>) => void = () => {}
  const upd = vi.spyOn(api, 'updateProject').mockReturnValue(new Promise((resolve) => { resolveSave = resolve }))
  renderStages()
  await userEvent.click(toggle())
  expectBlocked(true)
  expect(screen.getByLabelText('Review runner')).toBeDisabled()
  await userEvent.click(toggle())
  expect(upd).toHaveBeenCalledTimes(1)

  resolveSave(project({}, { route_review: true }))
  await waitFor(() => expectBlocked(false))
  expect(toggle()).toBeChecked()
  expect(toggle()).toHaveFocus()
})

test('a failed save shows the error and keeps the old value', async () => {
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'switch save failed' }))
  renderStages()
  await userEvent.click(toggle())
  expect(await findToast()).toHaveTextContent('switch save failed')
  expect(toggle()).not.toBeChecked()
  expectBlocked(false)
})
