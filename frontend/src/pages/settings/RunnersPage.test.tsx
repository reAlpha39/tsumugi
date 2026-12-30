import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import * as api from '../../services/api'
import { renderWithDataRouter } from '../../test/dataRouter'
import { project } from '../../test/factories'
import type { HostSettings, RunnerView } from '../../types'
import { settingsRoute } from './settingsRoute'
// Loaded with the test file: an on-demand import inside a test can outlast findBy on a busy machine.
import './RunnersPage'

const make = (name: string): RunnerView => ({
  name, type: 'api', base_url: 'http://x/v1', model: `m-${name}`, json_mode: true, structured_output: false,
  max_concurrency: 2, chunk_size: 30, timeout_s: 120, reasoning: 'default', batch: false, has_key: false,
})

function show(runners: RunnerView[], section = 'runners') {
  vi.spyOn(api, 'getProject').mockResolvedValue({ ...project(), stage_runners: { draft: 'b' } })
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners, host: {} as HostSettings })
  return renderWithDataRouter(
    <Routes><Route path="/p/:slug">{settingsRoute}</Route></Routes>,
    `/p/s/settings/${section}`,
  )
}

test('Runners holds the table, with the pills of the open project, and the CLI runners', async () => {
  show([make('a'), make('b')])
  expect(await screen.findByRole('heading', { level: 2, name: 'Runners' })).toBeInTheDocument()
  const row = (name: string) => screen.getByRole('button', { name: `Edit ${name}` }).closest('tr') as HTMLElement
  await screen.findByRole('table')
  expect(within(row('b')).getByText('Draft')).toBeInTheDocument()
  expect(within(row('a')).queryByText('Draft')).toBeNull()
  expect(screen.getByRole('region', { name: 'CLI runners' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Draft runner')).toBeNull()
})

test('Pipeline keeps the stages and has no runner table', async () => {
  show([make('a')], 'pipeline')
  expect(await screen.findByLabelText('Draft runner')).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Pipeline' })).toBeInTheDocument()
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.queryByRole('heading', { name: 'CLI runners' })).toBeNull()
})

test('an edited popup asks before the page is left', async () => {
  const { router } = show([make('a')])
  await userEvent.click(await screen.findByRole('button', { name: 'Edit a' }))
  await userEvent.type(within(screen.getByRole('dialog')).getByLabelText('Name'), 'x')
  void router.navigate('/p/s/settings/pipeline')
  expect(await screen.findByRole('alertdialog', { name: 'Discard unsaved changes?' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/p/s/settings/runners')
})

test('a runner saved on Runners is in the stage dropdowns of Pipeline', async () => {
  const { router } = show([make('a')])
  await screen.findByRole('table')
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [make('a'), make('new')], host: {} as HostSettings })
  void router.navigate('/p/s/settings/pipeline')
  expect(within(await screen.findByLabelText('Draft runner')).getByRole('option', { name: 'new' })).toBeInTheDocument()
})
