import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import { project } from '../../test/factories'
import { findToast, mountToaster, toastTone } from '../../test/toast'
import { SaveRow, useProjectSave } from './projectSave'

const row = (state: Partial<React.ComponentProps<typeof SaveRow>['state']>, note: string | null) =>
  render(<SaveRow label="Save" state={{ busy: false, saved: false, error: null, ...state } as React.ComponentProps<typeof SaveRow>['state']} onSave={() => {}} note={note} />)

test('what a save still needs stays beside the button once it is saved', () => {
  row({ saved: true }, 'Import again below.')
  expect(screen.getByRole('status')).toHaveTextContent('Import again below.')
  expect(screen.getByRole('status')).toHaveClass('text-muted')
})

test.each([[{ saved: true }, null], [{ saved: false }, 'Import again below.']])('%j with note %s shows nothing beside the button', (state, note) => {
  row(state, note)
  expect(screen.queryByRole('status')).toBeNull()
})

function Probe() {
  const { save } = useProjectSave()
  return <button onClick={() => void save(() => api.updateProject('s', {}))}>go</button>
}

test('a save answers with a toast, for a success and for a refusal', async () => {
  mountToaster()
  vi.spyOn(api, 'updateProject').mockResolvedValueOnce(project()).mockRejectedValueOnce(new api.ApiError(422, { detail: 'No.' }))
  render(<Probe />)
  await userEvent.click(screen.getByText('go'))
  expect(await findToast()).toHaveTextContent('Saved.')
  expect(toastTone()).toBe('success')
  await userEvent.click(screen.getByText('go'))
  expect(await screen.findByText('No.')).toBeInTheDocument()
  expect(toastTone()).toBe('error')
})
