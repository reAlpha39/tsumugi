import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RunViewSwitch } from './RunViewSwitch'

test('the pressed button follows the view and a click asks for the other', async () => {
  const onChange = vi.fn()
  const { rerender } = render(<RunViewSwitch view="log" onChange={onChange} failed={0} />)
  expect(screen.getByRole('group', { name: 'Show' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Live log' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'This run' })).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(screen.getByRole('button', { name: 'This run' }))
  expect(onChange).toHaveBeenLastCalledWith('run')
  rerender(<RunViewSwitch view="run" onChange={onChange} failed={0} />)
  expect(screen.getByRole('button', { name: 'This run' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Live log' }))
  expect(onChange).toHaveBeenLastCalledWith('log')
})

test('no failed events shows no count', () => {
  render(<RunViewSwitch view="log" onChange={() => {}} failed={0} />)
  expect(screen.getByRole('button', { name: 'Live log' })).toBeInTheDocument()
})

test('failed events show a formatted count', () => {
  render(<RunViewSwitch view="log" onChange={() => {}} failed={1234} />)
  expect(screen.getByRole('button', { name: 'Live log 1,234 failed' })).toBeInTheDocument()
  // The button is inline-flex, which drops the space before the count; the margin keeps the two apart.
  expect(screen.getByText('1,234', { exact: false })).toHaveClass('ml-1.5')
})

test('both buttons are 32 px tall for touch', () => {
  render(<RunViewSwitch view="log" onChange={() => {}} failed={0} />)
  expect(screen.getByRole('button', { name: 'Live log' })).toHaveClass('h-8')
  expect(screen.getByRole('button', { name: 'This run' })).toHaveClass('h-8')
})
