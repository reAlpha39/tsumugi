import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Outlet, Route, Routes } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { EngineContext, HostActionsContext } from '../../context'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { HostSettings } from '../../types'
import { GamePage } from './GamePage'
import { findToast, mountToaster } from '../../test/toast'

const dllProject = () => project({}, { engine: 'kirikiri', needs_unencrypted_dll: true })

beforeEach(() => {
  vi.spyOn(api, 'getProject').mockResolvedValue(dllProject())
  vi.spyOn(api, 'getSettings').mockResolvedValue({ runners: [], host: {} as HostSettings })
  vi.spyOn(api, 'getExtract').mockResolvedValue({ job_id: null, runner: null, mode: 'approval', approval: null })
})
afterEach(() => vi.restoreAllMocks())

it('keeps the leave guard on while either card has unsaved changes', async () => {
  mountToaster()
  const setDirty = vi.fn()
  vi.spyOn(api, 'updateProject').mockResolvedValue({ ...dllProject(), install_method: 'krkrpatch' })
  render(
    <EngineContext.Provider value="kirikiri">
      <HostActionsContext.Provider value={true}>
        <MemoryRouter initialEntries={['/p/s/settings/game']}>
          <Routes>
            <Route element={<Outlet context={{ refresh: () => {}, setDirty }} />}>
              <Route path="/p/:slug/settings/game" element={<GamePage />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </HostActionsContext.Provider>
    </EngineContext.Provider>,
  )
  await userEvent.type(await screen.findByLabelText('Game folder'), 'x')
  await waitFor(() => expect(setDirty).toHaveBeenLastCalledWith(true))

  // Change and save the loader: the unsaved game folder must still be guarded.
  await userEvent.selectOptions(screen.getByLabelText('Loader for the patch'), 'krkrpatch')
  await userEvent.click(screen.getByRole('button', { name: 'Save loader' }))
  expect(await findToast()).toHaveTextContent('Saved.')
  expect(setDirty).toHaveBeenLastCalledWith(true)
})
