import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi, beforeEach } from 'vitest'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import type { ProjectOut } from '../../types'
import { LoaderSection } from './GamePage'
import { findToast, mountToaster } from '../../test/toast'

const needsDll = (overrides: Partial<ProjectOut> = {}) =>
  project({}, { engine: 'kirikiri', needs_unencrypted_dll: true, ...overrides })

afterEach(() => vi.restoreAllMocks())

describe('LoaderSection', () => {
  it('shows on a Kirikiri project that needs a DLL, set to version.dll', () => {
    render(<LoaderSection project={needsDll()} />)
    expect(screen.getByRole('heading', { name: 'Patch loader' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loader for the patch')).toHaveValue('version_dll')
    expect(screen.getByRole('option', { name: 'version.dll (built-in)' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'KrkrPatch loader (for games that reject version.dll)' })).toBeInTheDocument()
  })

  it('is absent on a Kirikiri project that needs no DLL', () => {
    const { container } = render(<LoaderSection project={needsDll({ needs_unencrypted_dll: false })} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('shows when the method is krkrpatch even without the DLL flag', () => {
    render(<LoaderSection project={needsDll({ needs_unencrypted_dll: false, install_method: 'krkrpatch' })} />)
    expect(screen.getByLabelText('Loader for the patch')).toHaveValue('krkrpatch')
  })

  it('is absent on another engine', () => {
    const { container } = render(<LoaderSection project={needsDll({ engine: 'bgi' })} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('saves the chosen loader', async () => {
    const update = vi.spyOn(api, 'updateProject').mockResolvedValue(needsDll({ install_method: 'krkrpatch' }))
    render(<LoaderSection project={needsDll()} />)
    await userEvent.selectOptions(screen.getByLabelText('Loader for the patch'), 'krkrpatch')
    await userEvent.click(screen.getByRole('button', { name: 'Save loader' }))
    expect(update).toHaveBeenCalledWith('s', { install_method: 'krkrpatch' })
    expect(await screen.findByRole('status')).toHaveTextContent('Saved')
  })

  it('shows the server refusal', async () => {
    vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(409, { detail: 'uninstall the patch before changing the loader' }))
    render(<LoaderSection project={needsDll()} />)
    await userEvent.selectOptions(screen.getByLabelText('Loader for the patch'), 'krkrpatch')
    await userEvent.click(screen.getByRole('button', { name: 'Save loader' }))
    expect(await findToast()).toHaveTextContent('uninstall the patch before changing the loader')
  })

  it('reports unsaved changes', async () => {
    vi.spyOn(api, 'updateProject').mockResolvedValue(needsDll({ install_method: 'krkrpatch' }))
    const onDirtyChange = vi.fn()
    render(<LoaderSection project={needsDll()} onDirtyChange={onDirtyChange} />)
    await userEvent.selectOptions(screen.getByLabelText('Loader for the patch'), 'krkrpatch')
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)
    await userEvent.click(screen.getByRole('button', { name: 'Save loader' }))
    await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(false))
  })
})

beforeEach(mountToaster)
