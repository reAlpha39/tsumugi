import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ApiError } from '../../services/api'
import * as api from '../../services/api'
import { ImportPanel } from './ImportPanel'

test('asks encryption question then re-posts', async () => {
  const imp = vi
    .spyOn(api, 'importProject')
    .mockRejectedValueOnce(new ApiError(409, { detail: 'needs_encryption_answer' }))
    .mockResolvedValueOnce({ kept: 0, moved: 0, new: 7, orphaned: 0, needs_unencrypted_dll: true })
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  await userEvent.click(await screen.findByLabelText(/uses encrypted archives/i))
  await userEvent.click(screen.getByRole('button', { name: /continue/i }))
  expect(imp).toHaveBeenLastCalledWith('s', true)
  expect(await screen.findByText(/new 7/i)).toBeInTheDocument()
  expect(screen.getByText(/version\.dll will be installed/)).toBeInTheDocument()
})

test('parse error shows file and line, and reports the failure', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(
    new ApiError(422, { detail: 'parse_error', file: 'a.ks', line: 2, reason: 'unclosed tag' }),
  )
  const onFailed = vi.fn()
  render(<ImportPanel slug="s" onFailed={onFailed} />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('a.ks:2 unclosed tag')).toBeInTheDocument()
  expect(onFailed).toHaveBeenCalledTimes(1)
})

test('encrypted archive error shows the backend message', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(
    new ApiError(409, { detail: 'encrypted', message: 'The game is encrypted. Extract it first.' }),
  )
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('The game is encrypted. Extract it first.')).toBeInTheDocument()
})

test('other errors show the detail text, never raw JSON', async () => {
  vi.spyOn(api, 'importProject').mockRejectedValue(new ApiError(424, { detail: 'KirikiriTools is missing' }))
  render(<ImportPanel slug="s" />)
  await userEvent.click(screen.getByRole('button', { name: /import/i }))
  expect(await screen.findByText('KirikiriTools is missing')).toBeInTheDocument()
})

test('autoStart imports once on mount and reports the summary', async () => {
  const summary = { kept: 1, moved: 2, new: 3, orphaned: 4, needs_unencrypted_dll: false }
  const imp = vi.spyOn(api, 'importProject').mockResolvedValue(summary)
  const onImported = vi.fn()
  render(<ImportPanel slug="s" autoStart onImported={onImported} />)
  expect(await screen.findByText('Kept 1, moved 2, new 3, orphaned 4')).toBeInTheDocument()
  expect(imp).toHaveBeenCalledTimes(1)
  expect(imp).toHaveBeenCalledWith('s', undefined)
  expect(onImported).toHaveBeenCalledWith(summary)
})
