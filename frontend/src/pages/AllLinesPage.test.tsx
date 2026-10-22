import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../services/api'
import { AllLinesPage } from './AllLinesPage'

test('the filters are sent to the lines window, and an unset one is left out', async () => {
  const get = vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] })
  vi.spyOn(api, 'getFiles').mockResolvedValue([{ id: 7, relative_path: 'scenario/first.ks', lines: 3 }])
  render(<AllLinesPage slug="s" />)
  await screen.findByRole('option', { name: 'scenario/first.ks' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'File' }), 'scenario/first.ks')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 7, offset: 0, limit: 200 }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'Orphaned')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { file_id: 7, status: 'orphaned', offset: 0, limit: 200 }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'File' }), 'All files')
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('s', { status: 'orphaned', offset: 0, limit: 200 }))
})
