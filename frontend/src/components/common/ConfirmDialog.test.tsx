import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { ConfirmDialog } from './ConfirmDialog'

function Harness({ onConfirm = () => {} }: { onConfirm?: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>Opener</button>
      {open && (
        <ConfirmDialog
          heading="Replace it?"
          stayLabel="Cancel"
          confirmLabel="Replace"
          onStay={() => setOpen(false)}
          onConfirm={() => { setOpen(false); onConfirm() }}
        />
      )}
    </>
  )
}
const button = (name: string) => screen.getByRole('button', { name })

test('the question opens on the button that changes nothing, and Tab stays inside', async () => {
  render(<Harness />)
  await userEvent.click(button('Opener'))
  expect(screen.getByRole('alertdialog', { name: 'Replace it?' })).toHaveAttribute('aria-modal', 'true')
  expect(button('Cancel')).toHaveFocus()
  await userEvent.tab()
  expect(button('Replace')).toHaveFocus()
  await userEvent.tab()
  expect(button('Cancel')).toHaveFocus()
  await userEvent.tab({ shift: true })
  expect(button('Replace')).toHaveFocus()
})

test.each([
  ['Cancel', () => userEvent.click(button('Cancel')), 0],
  ['Escape', () => userEvent.keyboard('{Escape}'), 0],
  ['Replace', () => userEvent.click(button('Replace')), 1],
])('%s closes it and gives the focus back to the opener', async (_, act, confirmed) => {
  const onConfirm = vi.fn()
  render(<Harness onConfirm={onConfirm} />)
  await userEvent.click(button('Opener'))
  await act()
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(button('Opener')).toHaveFocus()
  expect(onConfirm).toHaveBeenCalledTimes(confirmed)
})
