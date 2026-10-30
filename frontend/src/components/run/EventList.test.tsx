import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ev } from '../../test/factories'
import { EventList, EVENT_STEP } from './EventList'

const many = (n: number) => Array.from({ length: n }, (_, i) => ev({ id: i + 1, message: `event ${i + 1}` }))

test('a short log shows every row and no button', () => {
  render(<EventList events={many(3)} view="verbose" />)
  expect(screen.getAllByRole('listitem')).toHaveLength(3)
  expect(screen.queryByRole('button', { name: /earlier/ })).toBeNull()
})

test('a long log shows the newest rows, and the button brings earlier ones a step at a time', async () => {
  const total = EVENT_STEP * 2 + 5
  render(<EventList events={many(total)} view="verbose" />)
  expect(screen.getAllByRole('listitem')).toHaveLength(EVENT_STEP)
  expect(screen.getByText(`event ${total}`)).toBeInTheDocument()
  expect(screen.queryByText('event 1')).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: `Show ${EVENT_STEP} earlier (${EVENT_STEP + 5} not shown)` }))
  expect(screen.getAllByRole('listitem')).toHaveLength(EVENT_STEP * 2)

  await userEvent.click(screen.getByRole('button', { name: 'Show 5 earlier (5 not shown)' }))
  expect(screen.getAllByRole('listitem')).toHaveLength(total)
  expect(screen.getByText('event 1')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /earlier/ })).toBeNull()
})
