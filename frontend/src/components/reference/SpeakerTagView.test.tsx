import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { LinesPage } from '../../types'
import { SpeakerTagView } from './SpeakerTagView'

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

function show() {
  const onEdit = vi.fn()
  render(<MemoryRouter><SpeakerTagView slug="s" tag="客" lines={1020} error={null} onEdit={onEdit} /></MemoryRouter>)
  return onEdit
}

test('the heading label is Speaker tag with Edit only', async () => {
  const onEdit = show()
  expect(screen.getByText('Speaker tag', { selector: 'dt' })).toBeInTheDocument()
  expect(screen.getByText('客')).toHaveAttribute('lang', 'ja')
  expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Edit'])
  expect([...document.querySelectorAll('dl dt')].map((d) => d.textContent)).toEqual(['Speaker tag', 'Lines'])
  expect(screen.getByText('Lines', { selector: 'dt' }).nextElementSibling).toHaveTextContent('1,020 lines')
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(onEdit).toHaveBeenCalled()
})

test('Lines asks /lines with speaker=<tag>', () => {
  show()
  expect(api.getLines).toHaveBeenCalledWith('s', expect.objectContaining({ speaker: '客' }))
})
