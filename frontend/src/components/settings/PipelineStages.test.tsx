import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { RunnerView } from '../../types'
import { PipelineStages } from './PipelineStages'

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }

test('draft runner select saves on change', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  const runner = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false } as const
  render(<PipelineStages slug="s" stageRunners={{}} runners={[runner]} />)
  await userEvent.selectOptions(screen.getByLabelText('Draft runner'), 'local')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local' } })
})

test('the select follows the saved project, and a failed save puts the old runner back', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({ ...project(), stage_runners: { draft: 'local' } })
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local, { ...local, name: 'other' }]} />)
  const select = screen.getByLabelText('Draft runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')
  upd.mockRejectedValue(new api.ApiError(422, { detail: 'nope' }))
  await userEvent.selectOptions(select, 'other')
  expect(await screen.findByRole('alert')).toHaveTextContent('nope')
  expect(select).toHaveValue('local')
})

test('a stage runner that left the settings is flagged, not replaced by the first option', () => {
  render(<PipelineStages slug="s" stageRunners={{ draft: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Draft runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('an agy runner is listed by name in the stage runner choices', () => {
  const agy: RunnerView = { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, max_concurrency: 2, timeout_s: 600, has_key: false }
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local, agy]} />)
  expect(within(screen.getByLabelText('Draft runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
  expect(within(screen.getByLabelText('Auto-fix runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
  expect(within(screen.getByLabelText('Review runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
})

test('onChanged is called with the stage runners after a successful save and not after a rejection', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), stage_runners: { draft: 'local' } })
  const onChanged = vi.fn()
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local]} onChanged={onChanged} />)
  await userEvent.selectOptions(screen.getByLabelText('Draft runner'), 'local')
  expect(onChanged).toHaveBeenCalledWith({ draft: 'local' })

  onChanged.mockClear()
  upd.mockRejectedValue(new api.ApiError(422, { detail: 'nope' }))
  await userEvent.selectOptions(screen.getByLabelText('Draft runner'), 'local')
  expect(onChanged).not.toHaveBeenCalled()
})

test('the automatic acceptance sentence is no longer inside the component', () => {
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local]} />)
  expect(screen.queryByText(/Lines that come through clean/)).not.toBeInTheDocument()
})

test('Draft, Auto-fix, and Review rows render', () => {
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local]} />)
  expect(screen.getByText('Draft')).toBeInTheDocument()
  expect(
    screen.getByText('Translates every line from the Japanese. Also the default for Auto-fix and Setup.')
  ).toBeInTheDocument()
  expect(screen.getByLabelText('Draft runner')).toBeInTheDocument()

  expect(screen.getByText('Auto-fix')).toBeInTheDocument()
  expect(screen.getByText('Repairs lines that QC flags, once per run')).toBeInTheDocument()
  expect(screen.getByLabelText('Auto-fix runner')).toBeInTheDocument()

  expect(screen.getByText('Review')).toBeInTheDocument()
  expect(
    screen.getByText('Checks each draft against the Japanese; keeps, rewrites or flags it')
  ).toBeInTheDocument()
  const reviewSelect = screen.getByLabelText('Review runner')
  expect(reviewSelect).toBeInTheDocument()
  expect(within(reviewSelect).getByRole('option', { name: 'Off (skip review)' })).toBeInTheDocument()
})

test('the review row renders with "Off (skip review)" selected when stageRunners.review is absent', () => {
  render(<PipelineStages slug="s" stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).toHaveValue('')
})

test('choosing a runner for Review calls updateProject with current draft and new review runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'reviewer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'reviewer')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', review: 'reviewer' } })
})

test('choosing Off (skip review) for Review saves review as empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local', review: 'reviewer' }}
      runners={[local, { ...local, name: 'reviewer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'Off (skip review)')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', review: '' } })
})

test("saving one stage keeps every other stage's runner, prepare included", async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local', autofix: 'fixer', prepare: 'p', review: 'reviewer' }}
      runners={[local, { ...local, name: 'fixer' }, { ...local, name: 'reviewer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'Off (skip review)')
  expect(upd).toHaveBeenCalledWith('s', {
    stage_runners: { draft: 'local', autofix: 'fixer', prepare: 'p', review: '' },
  })
})

test('every runner select is disabled while a save is pending and enabled after it resolves', async () => {
  let resolveSave: (value: Awaited<ReturnType<typeof api.updateProject>>) => void = () => {}
  vi.spyOn(api, 'updateProject').mockReturnValue(
    new Promise((resolve) => {
      resolveSave = resolve
    })
  )
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'reviewer' }]}
    />
  )
  const labels = ['Draft runner', 'Auto-fix runner', 'Review runner']
  labels.forEach((label) => expect(screen.getByLabelText(label)).toBeEnabled())

  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'reviewer')
  labels.forEach((label) => expect(screen.getByLabelText(label)).toBeDisabled())

  resolveSave({ ...project(), stage_runners: { draft: 'local', review: 'reviewer' } })
  await waitFor(() => labels.forEach((label) => expect(screen.getByLabelText(label)).toBeEnabled()))
})

test('with no draft runner saved the Draft select shows a disabled Choose a runner placeholder', () => {
  render(<PipelineStages slug="s" stageRunners={{}} runners={[local]} />)
  const select = screen.getByLabelText('Draft runner')
  expect(select).toHaveValue('')
  const placeholder = within(select).getByRole('option', { name: 'Choose a runner' })
  expect(placeholder).toHaveValue('')
  expect(placeholder).toBeDisabled()
})

test('the Missing runner mark is tied to its select by aria-describedby, only while shown', () => {
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local', review: 'gone' }}
      runners={[local]}
    />
  )
  const review = screen.getByLabelText('Review runner')
  const markId = review.getAttribute('aria-describedby')
  expect(markId).toBeTruthy()
  expect(document.getElementById(markId as string)).toHaveTextContent('Missing runner')
  expect(screen.getByLabelText('Draft runner')).not.toHaveAttribute('aria-describedby')
  expect(screen.getByLabelText('Auto-fix runner')).not.toHaveAttribute('aria-describedby')
})

test('a known Review runner has no aria-describedby', () => {
  render(<PipelineStages slug="s" stageRunners={{ draft: 'local', review: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).not.toHaveAttribute('aria-describedby')
})

test('a saved review runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" stageRunners={{ review: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('a failed save on Review shows the error and keeps the old value', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({
    ...project(),
    stage_runners: { draft: 'local', review: 'local' },
  })
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Review runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'review save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await screen.findByRole('alert')).toHaveTextContent('review save failed')
  expect(select).toHaveValue('local')
})

test('choosing a runner for Auto-fix calls updateProject with current draft and new autofix runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'fixer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Auto-fix runner'), 'fixer')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', autofix: 'fixer' } })
})

test('choosing Same as draft for Auto-fix saves autofix as empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local', autofix: 'fixer' }}
      runners={[local, { ...local, name: 'fixer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Auto-fix runner'), 'Same as draft')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', autofix: '' } })
})

test('a saved autofix runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" stageRunners={{ autofix: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Auto-fix runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('a failed save on Auto-fix shows the error and keeps the old value', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({
    ...project(),
    stage_runners: { draft: 'local', autofix: 'local' },
  })
  render(
    <PipelineStages
      slug="s"
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Auto-fix runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await screen.findByRole('alert')).toHaveTextContent('save failed')
  expect(select).toHaveValue('local')
})


