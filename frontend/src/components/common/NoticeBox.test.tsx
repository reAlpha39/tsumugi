import { render, screen } from '@testing-library/react'
import { NoticeBox } from './NoticeBox'

test('a notice is a note, an error is an alert', () => {
  render(<><NoticeBox>Works on the host.</NoticeBox><NoticeBox tone="error">Could not load.</NoticeBox></>)
  expect(screen.getByRole('note')).toHaveTextContent('Works on the host.')
  expect(screen.getByRole('alert')).toHaveTextContent('Could not load.')
})

test('an action sits in the box', () => {
  render(<NoticeBox tone="error" action={<button type="button">Retry</button>}>Could not load.</NoticeBox>)
  expect(screen.getByRole('alert')).toContainElement(screen.getByRole('button', { name: 'Retry' }))
})
