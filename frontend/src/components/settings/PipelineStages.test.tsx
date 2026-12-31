import { beforeEach } from 'vitest'
import { render as rtlRender, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { RunnerView } from '../../types'
import { PipelineStages } from './PipelineStages'
import { findToast, mountToaster } from '../../test/toast'

// The Read-through row holds a link, so the component needs a router.
const render = (ui: ReactElement) => rtlRender(ui, { wrapper: MemoryRouter })

const local: RunnerView = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false }

test('draft runner select saves on change', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  const runner = { name: 'local', type: 'api', base_url: 'http://x/v1', model: 'm', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false } as const
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[runner]} />)
  await userEvent.selectOptions(screen.getByLabelText('Draft runner'), 'local')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local' } })
})

test('the select follows the saved project, and a failed save puts the old runner back', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({ ...project(), stage_runners: { draft: 'local' } })
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local, { ...local, name: 'other' }]} />)
  const select = screen.getByLabelText('Draft runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')
  upd.mockRejectedValue(new api.ApiError(422, { detail: 'nope' }))
  await userEvent.selectOptions(select, 'other')
  expect(await findToast()).toHaveTextContent('nope')
  expect(select).toHaveValue('local')
})

test('a stage runner that left the settings is flagged, not replaced by the first option', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Draft runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('the stage runner choices are sorted by name', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[{ ...local, name: 'zeta' }, local, { ...local, name: 'alpha' }]} />)
  const names = within(screen.getByLabelText('Draft runner')).getAllByRole('option').map((option) => option.textContent)
  expect(names).toEqual(['Choose a runner', 'alpha', 'local', 'zeta'])
})

test('an agy runner is listed by name in the stage runner choices', () => {
  const agy: RunnerView = { name: 'gemini', type: 'agy', base_url: null, model: 'gemini-3.8-flash-medium', json_mode: true, max_concurrency: 2, chunk_size: 30, timeout_s: 600, reasoning: 'default', batch: false, has_key: false }
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local, agy]} />)
  expect(within(screen.getByLabelText('Draft runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
  expect(within(screen.getByLabelText('Auto-fix runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
  expect(within(screen.getByLabelText('Review runner')).getByRole('option', { name: 'gemini' })).toBeInTheDocument()
})

const gemini: RunnerView = { ...local, name: 'gemini', type: 'agy', base_url: null }

function groups(select: HTMLElement): [string, (string | null)[]][] {
  return [...select.querySelectorAll('optgroup')].map((g) => [
    g.label,
    [...g.querySelectorAll('option')].map((o) => o.textContent),
  ])
}

test('stage runner choices are grouped by type', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local, gemini]} />)
  const select = screen.getByLabelText('Draft runner')
  expect(groups(select)).toEqual([
    ['AGY', ['gemini']],
    ['API', ['local']],
  ])
  const placeholder = within(select).getByRole('option', { name: 'Choose a runner' })
  expect(placeholder.closest('optgroup')).toBeNull()
  expect(select.firstElementChild).toBe(placeholder)
})

test('the tag follows the chosen runner', async () => {
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), stage_runners: { review: 'gemini' } })
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ review: 'local' }} runners={[local, gemini]} />)
  const review = screen.getByLabelText('Review runner')
  expect(review).toHaveAccessibleDescription('API')
  await userEvent.selectOptions(review, 'gemini')
  expect(await screen.findByText('AGY')).toBeInTheDocument()
  expect(screen.getByLabelText('Review runner')).toHaveAccessibleDescription('AGY')
})

test('no tag for an off stage', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local, gemini]} />)
  const row = screen.getByLabelText('Review runner').closest('[data-testid], div.grid') as HTMLElement
  expect(within(row).queryByText('AGY')).toBeNull()
  expect(within(row).queryByText('API')).toBeNull()
  expect(screen.getByLabelText('Review runner')).not.toHaveAttribute('aria-describedby')
})

test('no tag for a missing runner', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'gone' }} runners={[local, gemini]} />)
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
  expect(screen.getByLabelText('Draft runner')).toHaveAccessibleDescription('Missing runner')
  expect(screen.queryByText('API')).toBeNull()
  expect(screen.queryByText('AGY')).toBeNull()
})

test('the automatic acceptance sentence is no longer inside the component', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.queryByText(/Lines that come through clean/)).not.toBeInTheDocument()
})

test('Draft, Auto-fix, and Review rows render', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.getByText('Draft')).toBeInTheDocument()
  expect(screen.getByText('Translates every line from the Japanese.')).toBeInTheDocument()
  expect(screen.getByLabelText('Draft runner')).toBeInTheDocument()

  expect(screen.getByText('Auto-fix')).toBeInTheDocument()
  expect(screen.getByText('Repairs the lines that QC flags. Runs once per pass.')).toBeInTheDocument()
  expect(screen.getByLabelText('Auto-fix runner')).toBeInTheDocument()

  expect(screen.getByText('Review')).toBeInTheDocument()
  expect(
    screen.getByText('Checks each draft against the Japanese and keeps, rewrites or flags it.')
  ).toBeInTheDocument()
  const reviewSelect = screen.getByLabelText('Review runner')
  expect(reviewSelect).toBeInTheDocument()
  expect(within(reviewSelect).getByRole('option', { name: 'Off, skip review' })).toBeInTheDocument()
})

test('the review row renders with "Off (skip review)" selected when stageRunners.review is absent', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).toHaveValue('')
})

test('choosing a runner for Review calls updateProject with current draft and new review runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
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
      standaloneHonorifics
      stageRunners={{ draft: 'local', review: 'reviewer' }}
      runners={[local, { ...local, name: 'reviewer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'Off, skip review')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', review: '' } })
})

test("saving one stage keeps every other stage's runner, prepare included", async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', autofix: 'fixer', prepare: 'p', review: 'reviewer' }}
      runners={[local, { ...local, name: 'fixer' }, { ...local, name: 'reviewer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'Off, skip review')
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
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'reviewer' }]}
    />
  )
  const labels = ['Draft runner', 'Auto-fix runner', 'Review runner', 'Fluency runner', 'Escalate runner']
  labels.forEach((label) => expect(screen.getByLabelText(label)).toBeEnabled())

  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'reviewer')
  labels.forEach((label) => expect(screen.getByLabelText(label)).toBeDisabled())

  resolveSave({ ...project(), stage_runners: { draft: 'local', review: 'reviewer' } })
  await waitFor(() => labels.forEach((label) => expect(screen.getByLabelText(label)).toBeEnabled()))
})

test('with no draft runner saved the Draft select shows a disabled Choose a runner placeholder', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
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
      standaloneHonorifics
      stageRunners={{ draft: 'local', review: 'gone' }}
      runners={[local]}
    />
  )
  const review = screen.getByLabelText('Review runner')
  const markId = review.getAttribute('aria-describedby')
  expect(markId).toBeTruthy()
  expect(document.getElementById(markId as string)).toHaveTextContent('Missing runner')
  expect(screen.getByLabelText('Draft runner')).not.toHaveAccessibleDescription(/Missing runner/)
  expect(screen.getByLabelText('Auto-fix runner')).not.toHaveAttribute('aria-describedby')
})

test('a known Review runner is described by its type tag only, not by a Missing runner mark', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local', review: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Review runner')).toHaveAccessibleDescription('API')
})

test('a saved review runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ review: 'gone' }} runners={[local]} />)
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
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Review runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'review save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await findToast()).toHaveTextContent('review save failed')
  expect(select).toHaveValue('local')
})

test('choosing a runner for Auto-fix calls updateProject with current draft and new autofix runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'fixer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Auto-fix runner'), 'fixer')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', autofix: 'fixer' } })
})

test('choosing Same as Draft for Auto-fix saves autofix as empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', autofix: 'fixer' }}
      runners={[local, { ...local, name: 'fixer' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Auto-fix runner'), 'Same as Draft')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', autofix: '' } })
})

test('a saved autofix runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ autofix: 'gone' }} runners={[local]} />)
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
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Auto-fix runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await findToast()).toHaveTextContent('save failed')
  expect(select).toHaveValue('local')
})

test('the Fluency row renders with "Off (skip fluency)" selected when stageRunners.fluency is absent', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByText('Fluency')).toBeInTheDocument()
  expect(screen.getByText("Polishes the English, reading each line's Japanese source.")).toBeInTheDocument()
  const select = screen.getByLabelText('Fluency runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Off, skip fluency' })).toBeInTheDocument()
  expect(within(select).getByRole('option', { name: 'local' })).toBeInTheDocument()
})

test('choosing a runner for Fluency calls updateProject with the current runners and the new fluency runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', review: 'reviewer' }}
      runners={[local, { ...local, name: 'reviewer' }, { ...local, name: 'polisher' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Fluency runner'), 'polisher')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', review: 'reviewer', fluency: 'polisher' } })
})

test('choosing Off (skip fluency) saves fluency as empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', fluency: 'polisher' }}
      runners={[local, { ...local, name: 'polisher' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Fluency runner'), 'Off, skip fluency')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', fluency: '' } })
})

test('a saved fluency runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Fluency runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('a failed save on Fluency shows the error and keeps the old value', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({
    ...project(),
    stage_runners: { draft: 'local', fluency: 'local' },
  })
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Fluency runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'fluency save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await findToast()).toHaveTextContent('fluency save failed')
  expect(select).toHaveValue('local')
})

test('the Escalate row renders with "Off (skip escalation)" selected when stageRunners.escalate is absent', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByText('Escalate')).toBeInTheDocument()
  expect(
    screen.getByText(
      'Re-reads each line that still holds a flag or a QC issue, with up to 150 lines of scene before it and 50 after.'
    )
  ).toBeInTheDocument()
  expect(screen.getByText('Nothing re-checks its rewrite afterwards.')).toBeInTheDocument()
  const select = screen.getByLabelText('Escalate runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Off, skip escalation' })).toBeInTheDocument()
  expect(within(select).getByRole('option', { name: 'local' })).toBeInTheDocument()
})

test('the Escalate row has no checkbox of its own', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ escalate: 'local' }} runners={[local]} />)
  const rowOf = (label: string) => screen.getByLabelText(label).closest('.grid') as HTMLElement
  const escalateRow = rowOf('Escalate runner')
  const fluencyRow = rowOf('Fluency runner')
  expect(within(escalateRow).queryByRole('checkbox')).not.toBeInTheDocument()
  expect(within(fluencyRow).getAllByRole('checkbox')).toHaveLength(1) // control: the query does find a checkbox
})

test('choosing a runner for Escalate calls updateProject with the current runners and the new escalate runner', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', fluency: 'polisher' }}
      runners={[local, { ...local, name: 'polisher' }, { ...local, name: 'senior' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Escalate runner'), 'senior')
  expect(upd).toHaveBeenCalledWith('s', {
    stage_runners: { draft: 'local', fluency: 'polisher', escalate: 'senior' },
  })
})

test('choosing Off (skip escalation) saves escalate as empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local', escalate: 'senior' }}
      runners={[local, { ...local, name: 'senior' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Escalate runner'), 'Off, skip escalation')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', escalate: '' } })
})

test('a saved escalate runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ escalate: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Escalate runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('a saved escalate runner that is in the list does not warn', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ escalate: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Escalate runner')).toHaveValue('local')
  expect(screen.queryByText('Missing runner')).not.toBeInTheDocument()
})

test('a failed save on Escalate shows the error and keeps the old value', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValueOnce({
    ...project(),
    stage_runners: { draft: 'local', escalate: 'local' },
  })
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'other' }]}
    />
  )
  const select = screen.getByLabelText('Escalate runner')
  await userEvent.selectOptions(select, 'local')
  expect(select).toHaveValue('local')

  upd.mockRejectedValue(new api.ApiError(422, { detail: 'escalate save failed' }))
  await userEvent.selectOptions(select, 'other')
  expect(await findToast()).toHaveTextContent('escalate save failed')
  expect(select).toHaveValue('local')
})

const HONORIFICS = 'Protect standalone honorifics (Senpai, Sensei)'

test('the honorific box shows the saved value', () => {
  const { unmount } = render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByLabelText(HONORIFICS)).toBeChecked()
  unmount()

  render(
    <PipelineStages slug="s" standaloneHonorifics={false} stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByLabelText(HONORIFICS)).not.toBeChecked()
})

test('unticking and ticking the honorific box saves the new value', async () => {
  const upd = vi
    .spyOn(api, 'updateProject')
    .mockResolvedValueOnce({ ...project(), fluency_guard_standalone_honorifics: false })
    .mockResolvedValueOnce({ ...project(), fluency_guard_standalone_honorifics: true })
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const box = screen.getByLabelText(HONORIFICS)

  await userEvent.click(box)
  expect(upd).toHaveBeenLastCalledWith('s', { fluency_guard_standalone_honorifics: false })
  await waitFor(() => expect(box).not.toBeChecked())

  await userEvent.click(box)
  expect(upd).toHaveBeenLastCalledWith('s', { fluency_guard_standalone_honorifics: true })
  await waitFor(() => expect(box).toBeChecked())
})

test('the honorific box is disabled while the Fluency row is Off and enabled once a runner is chosen', async () => {
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), stage_runners: { fluency: 'local' } })
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText(HONORIFICS)).toBeDisabled()

  await userEvent.selectOptions(screen.getByLabelText('Fluency runner'), 'local')
  await waitFor(() => expect(screen.getByLabelText(HONORIFICS)).toBeEnabled())
})

test('the honorific box is disabled again when Fluency is turned off', async () => {
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), stage_runners: { fluency: '' } })
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText(HONORIFICS)).toBeEnabled()

  await userEvent.selectOptions(screen.getByLabelText('Fluency runner'), 'Off, skip fluency')
  await waitFor(() => expect(screen.getByLabelText(HONORIFICS)).toBeDisabled())
})

test('the honorific box and every select are disabled while the box is saving', async () => {
  let resolveSave: (value: Awaited<ReturnType<typeof api.updateProject>>) => void = () => {}
  vi.spyOn(api, 'updateProject').mockReturnValue(
    new Promise((resolve) => {
      resolveSave = resolve
    })
  )
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const box = screen.getByLabelText(HONORIFICS)

  await userEvent.click(box)
  expect(box).toBeDisabled()
  expect(box).toBeChecked() // still the saved value, not an optimistic one
  expect(screen.getByLabelText('Fluency runner')).toBeDisabled()

  resolveSave({ ...project(), stage_runners: { fluency: 'local' }, fluency_guard_standalone_honorifics: false })
  await waitFor(() => expect(box).toBeEnabled())
  expect(box).not.toBeChecked()
})

test('the honorific box is disabled while a runner choice is saving', async () => {
  let resolveSave: (value: Awaited<ReturnType<typeof api.updateProject>>) => void = () => {}
  vi.spyOn(api, 'updateProject').mockReturnValue(
    new Promise((resolve) => {
      resolveSave = resolve
    })
  )
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)

  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'local')
  expect(screen.getByLabelText(HONORIFICS)).toBeDisabled()

  resolveSave({ ...project(), stage_runners: { fluency: 'local', review: 'local' } })
  await waitFor(() => expect(screen.getByLabelText(HONORIFICS)).toBeEnabled())
})

test('a failed save of the honorific box shows the error and leaves the box as it was', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'box save failed' }))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const box = screen.getByLabelText(HONORIFICS)

  await userEvent.click(box)
  expect(await findToast()).toHaveTextContent('box save failed')
  expect(upd).toHaveBeenCalledWith('s', { fluency_guard_standalone_honorifics: false })
  expect(box).toBeChecked()
  expect(box).toBeEnabled()
})

test('a failed save of ticking the honorific box leaves it unticked', async () => {
  vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(500, { detail: 'down' }))
  render(<PipelineStages slug="s" standaloneHonorifics={false} stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const box = screen.getByLabelText(HONORIFICS)

  await userEvent.click(box)
  expect(await findToast()).toHaveTextContent('down')
  expect(box).not.toBeChecked()
})

test('the honorific box failure toast stays after a later save', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockRejectedValueOnce(new api.ApiError(422, { detail: 'box save failed' }))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  await userEvent.click(screen.getByLabelText(HONORIFICS))
  expect(await findToast()).toBeInTheDocument()

  upd.mockResolvedValue({ ...project(), stage_runners: { fluency: 'local', review: 'local' } })
  await userEvent.selectOptions(screen.getByLabelText('Review runner'), 'local')
  await waitFor(() => expect(upd).toHaveBeenCalledTimes(2))
  expect(await screen.findByText('Saved.')).toBeInTheDocument()
  expect(screen.getByText('box save failed')).toBeInTheDocument()
})

test('stage rows stack inside a narrow container', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  const rows = screen.getAllByTestId('stage-name').map((el) => el.closest('.grid'))
  const container = rows[0]!.closest('[class*="@container"]')
  expect(container).not.toBeNull()
  expect(container).toHaveClass('@container')
  for (const row of rows) {
    expect(row).toHaveClass('@max-[720px]:grid-cols-1')
  }
  expect(screen.getByLabelText(HONORIFICS).closest('.grid')).toBe(screen.getByLabelText('Fluency runner').closest('.grid'))
})

test('the Reference card is not nested inside the Stages card', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  const stagesCard = screen.getByRole('heading', { name: 'Stages' }).closest('section')
  const referenceCard = screen.getByRole('heading', { name: 'Reference' }).closest('section')
  expect(stagesCard).not.toBeNull()
  expect(referenceCard).not.toBeNull()
  expect(stagesCard!.contains(referenceCard!)).toBe(false)
  expect(referenceCard!.contains(stagesCard!)).toBe(false)
})

test('the Reference row draws no rule under its heading', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.getByLabelText('Reference runner').closest('.grid')).not.toHaveClass('border-t')
  expect(screen.getByLabelText('Fallback runner').closest('.grid')).toHaveClass('border-t')
})

test('the Fallback row follows Judge with the filter copy, a meta line and "Off (no fallback)" by default', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByText('Fallback')).toBeInTheDocument()
  expect(
    screen.getByText(
      'Takes over in two cases, in a run or on Reference: the runner was blocked by a prompt filter, or it failed after its retries. Put it on another provider, so the same block does not stop it too.'
    )
  ).toBeInTheDocument()
  const select = screen.getByLabelText('Fallback runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Off, no fallback' })).toBeInTheDocument()
  expect(screen.getByText('Lines it answers say so in their note and History.')).toBeInTheDocument()
  const names = screen.getAllByTestId('stage-name').map((el) => el.textContent)
  expect(names[names.length - 4]).toBe('Fallback')
  expect(names[names.length - 5]).toBe('Judge')
})

test('choosing a runner for Fallback saves stage_runners.fallback, and Off saves an empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ draft: 'local' }}
      runners={[local, { ...local, name: 'deepseek' }]}
    />
  )
  await userEvent.selectOptions(screen.getByLabelText('Fallback runner'), 'deepseek')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', fallback: 'deepseek' } })
})

test('shows the quota choice beside the Fallback runner and saves a change', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ fallback: 'deepseek' }}
      runners={[local]}
      quotaAction="ask"
      quotaMaxWaitMin={60}
    />
  )
  expect(screen.getByRole('radio', { name: 'Ask me' })).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: 'Wait' }))
  expect(update).toHaveBeenCalledWith('s', { quota_action: 'wait' })
})

test('saves Wait at most on blur and refuses a number outside 5 to 360', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ fallback: 'deepseek' }}
      runners={[local]}
      quotaAction="ask"
      quotaMaxWaitMin={60}
    />
  )
  const field = screen.getByLabelText('Wait at most')
  await userEvent.clear(field)
  await userEvent.type(field, '360')
  await userEvent.tab()
  expect(update).toHaveBeenCalledWith('s', { quota_max_wait_min: 360 })

  update.mockClear()
  await userEvent.clear(field)
  await userEvent.type(field, '4')
  await userEvent.tab()
  expect(update).not.toHaveBeenCalled()
  expect(screen.getByText('Enter a number from 5 to 360.')).toBeInTheDocument()
})

test('blurring an unchanged wait does not save', async () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fallback: 'local' }} runners={[local]} quotaMaxWaitMin={60} />)
  await userEvent.click(screen.getByLabelText('Wait at most'))
  await userEvent.tab()
  expect(update).not.toHaveBeenCalled()
})

test('clicking another setting while a changed wait saves still works', async () => {
  const update = vi.spyOn(api, 'updateProject').mockImplementation((_slug, body) =>
    'quota_max_wait_min' in body ? new Promise(() => {}) : Promise.resolve(project({})))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fallback: 'local' }} runners={[local]} quotaMaxWaitMin={60} />)
  const field = screen.getByLabelText('Wait at most')
  await userEvent.clear(field)
  await userEvent.type(field, '90')
  await userEvent.click(screen.getByRole('radio', { name: 'Wait' }))
  expect(update).toHaveBeenCalledWith('s', { quota_max_wait_min: 90 })
  expect(update).toHaveBeenCalledWith('s', { quota_action: 'wait' })
})

test('without a Fallback runner only Wait applies', () => {
  const update = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{}}
      runners={[local]}
      quotaAction="fallback"
      quotaMaxWaitMin={60}
    />
  )
  expect(screen.getByRole('radio', { name: 'Use the fallback' })).toBeDisabled()
  expect(screen.getByRole('radio', { name: 'Ask me' })).toBeDisabled()
  expect(screen.getByText('Set a Fallback runner to use it')).toBeInTheDocument()
  expect(update).not.toHaveBeenCalled()
})

test('a saved fallback runner missing from the runners list warns', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fallback: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Fallback runner')).toHaveValue('gone')
  expect(screen.getByText('Missing runner')).toBeInTheDocument()
})

test('stage rows read in pipeline order', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  const names = screen.getAllByTestId('stage-name').map((el) => el.textContent)
  expect(names).toEqual(['Draft', 'Review', 'Fluency', 'QC', 'Auto-fix', 'Read-through', 'Re-review', 'Escalate', 'Judge', 'Fallback', 'Reference', 'Context', 'Link routes'])
})

test('a stage row carries no number and no on or off label', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.queryByText(/^\d\d$/)).not.toBeInTheDocument()
  expect(screen.queryByText('On')).not.toBeInTheDocument()
  expect(screen.queryByText('Off')).not.toBeInTheDocument()
})

test('a stage row has no status rule down its left edge', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  const row = screen.getAllByTestId('stage-name')[0].closest('.grid') as HTMLElement
  expect(row.className).not.toMatch(/border-l-/)
})

test('the banner appears only while Fluency is set and Review is not', () => {
  const { rerender } = render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByRole('status')).toHaveTextContent(/Review is off while Fluency is on/)
  rerender(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ fluency: 'local', review: 'local' }}
      runners={[local]}
    />
  )
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
  rerender(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('the banner link focuses the Review select', async () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  const link = within(screen.getByRole('status')).getByRole('button', { name: 'Choose a Review runner' })
  await userEvent.click(link)
  expect(screen.getByLabelText('Review runner')).toHaveFocus()
})

test('the Review select is marked while the banner is up and not after', () => {
  const { rerender } = render(
    <PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />
  )
  expect(screen.getByLabelText('Review runner')).toHaveClass('border-ochre')
  rerender(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      stageRunners={{ fluency: 'local', review: 'local' }}
      runners={[local]}
    />
  )
  expect(screen.getByLabelText('Review runner')).toHaveClass('border-field')
})

test('descriptions state what each stage does, and the honorifics box sits on its own line', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  expect(screen.getByText('Translates every line from the Japanese.')).toBeInTheDocument()
  expect(screen.queryByText(/default for Auto-fix and Reference/)).not.toBeInTheDocument()
  expect(screen.getByText(/Takes over in two cases, in a run or on Reference/)).toBeInTheDocument()
  const box = screen.getByRole('checkbox', { name: /Protect standalone honorifics/ })
  expect(box.closest('label')?.parentElement).toHaveClass('text-muted')
})

test('the Reference select defaults to Same as Draft when prepare is unset', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Reference runner')).toHaveValue('')
  expect(within(screen.getByLabelText('Reference runner')).getByRole('option', { name: 'Same as Draft' })).toBeInTheDocument()
})

test('the Reference section is a card titled Reference holding its one row', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  const card = screen.getByRole('region', { name: 'Reference' })
  expect(within(card).getByRole('heading', { level: 3, name: 'Reference' })).toBeInTheDocument()
  expect(within(card).getByLabelText('Reference runner')).toBeInTheDocument()
})

test('choosing a Reference runner writes stage_runners.prepare', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local, { ...local, name: 'careful' }]} />)
  await userEvent.selectOptions(screen.getByLabelText('Reference runner'), 'careful')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', prepare: 'careful' } })
})

test('Context slot saves stage_runners.context and offers Same as Reference', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local, { ...local, name: 'careful' }]} />)
  const select = screen.getByLabelText('Context runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Same as Reference' })).toBeInTheDocument()
  expect(select.closest('section')).toBe(screen.getByRole('region', { name: 'Reference' }))
  await userEvent.selectOptions(select, 'careful')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', context: 'careful' } })
})

test('the Link routes row names the Routes page', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.getByText('Finds which routes another route must read first, for the Routes page.')).toBeInTheDocument()
})

test('Link routes slot saves stage_runners.reading_order and offers Same as Reference', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local, { ...local, name: 'careful' }]} />)
  const select = screen.getByLabelText('Link routes runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Same as Reference' })).toBeInTheDocument()
  expect(select.closest('section')).toBe(screen.getByRole('region', { name: 'Reference' }))
  await userEvent.selectOptions(select, 'careful')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', reading_order: 'careful' } })
})

test('the Context row says what the stage does', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{}} runners={[local]} />)
  expect(screen.getByText("Writes the Context line at the top of the style guide, which tells every prompt what the game is about.")).toBeInTheDocument()
})

test('a context runner missing from the runners list is flagged', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ context: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Context runner')).toHaveValue('gone')
})

test('a prepare runner missing from the runners list is flagged like any other', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ prepare: 'gone' }} runners={[local]} />)
  expect(screen.getByLabelText('Reference runner')).toHaveValue('gone')
  expect(screen.getAllByText('Missing runner').length).toBeGreaterThan(0)
})

test('the Judge row says what it rules on, starts Off and has no fallback', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local', fallback: 'local' }} runners={[local]} />)
  expect(
    screen.getByText('Rules once on term questions from Review, Fluency, Read-through and Escalate, and on Reference proposals. A failed call goes once to the Fallback, but not for Read-through.')
  ).toBeInTheDocument()
  const select = screen.getByLabelText('Judge runner')
  expect(select).toHaveValue('')
  expect(within(select).getByRole('option', { name: 'Off, new forms wait for you' })).toBeInTheDocument()
})

test('choosing a Judge runner saves stage_runners.judge and Off saves an empty string', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local', judge: 'senior' }} runners={[local, { ...local, name: 'senior' }]} />)
  await userEvent.selectOptions(screen.getByLabelText('Judge runner'), 'Off, new forms wait for you')
  expect(upd).toHaveBeenLastCalledWith('s', { stage_runners: { draft: 'local', judge: '' } })
})

test('choosing a runner for the Judge saves it as stage_runners.judge', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue(project({}))
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ draft: 'local' }} runners={[local, { ...local, name: 'senior' }]} />)
  await userEvent.selectOptions(screen.getByLabelText('Judge runner'), 'senior')
  expect(upd).toHaveBeenCalledWith('s', { stage_runners: { draft: 'local', judge: 'senior' } })
})

const RESTORE_CHECK = 'Verify re-review restores'

test('re-review check checkbox saves the option', async () => {
  const upd = vi
    .spyOn(api, 'updateProject')
    .mockResolvedValue({ ...project(), check_rereview_restores: false })
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      checkRereviewRestores
      stageRunners={{ escalate: 'local' }}
      runners={[local]}
    />
  )
  const box = screen.getByLabelText(RESTORE_CHECK)
  expect(box).toBeChecked()
  expect(box).toBeEnabled()

  await userEvent.click(box)
  expect(upd).toHaveBeenLastCalledWith('s', { check_rereview_restores: false })
  await waitFor(() => expect(box).not.toBeChecked())
})

test('re-review check checkbox is disabled with a hint when there is no Escalate runner', () => {
  render(
    <PipelineStages
      slug="s"
      standaloneHonorifics
      checkRereviewRestores
      stageRunners={{ fluency: 'local' }}
      runners={[local]}
    />
  )
  expect(screen.getByLabelText(RESTORE_CHECK)).toBeDisabled()
  expect(screen.getByText('Set an Escalate runner to use this.')).toBeInTheDocument()
})

beforeEach(mountToaster)

test('saves the Escalate lines per call', async () => {
  const upd = vi.spyOn(api, 'updateProject').mockResolvedValue({ ...project(), escalate_group_size: 3 })
  render(<PipelineStages slug="s" standaloneHonorifics escalateGroupSize={5} stageRunners={{ escalate: 'local' }} runners={[local]} />)
  const select = screen.getByLabelText('Escalate lines per call')
  expect(select).toHaveValue('5')
  await userEvent.selectOptions(select, '3')
  expect(upd).toHaveBeenLastCalledWith('s', { escalate_group_size: 3 })
  await waitFor(() => expect(select).toHaveValue('3'))
})

test('disables Escalate lines per call when Escalate is Off', () => {
  render(<PipelineStages slug="s" standaloneHonorifics stageRunners={{ fluency: 'local' }} runners={[local]} />)
  expect(screen.getByLabelText('Escalate lines per call')).toBeDisabled()
})
