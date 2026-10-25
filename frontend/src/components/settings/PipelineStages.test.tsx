import { render, screen } from '@testing-library/react'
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
  expect(screen.getByRole('option', { name: 'gemini' })).toBeInTheDocument()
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

