import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { EllipsisMenu } from './EllipsisMenu'

test('the menu takes the focus, moves with the arrows, and Escape gives the focus back', async () => {
  render(
    <EllipsisMenu>
      <button type="button" role="menuitem">First</button>
      <button type="button" role="menuitem">Second</button>
    </EllipsisMenu>,
  )
  const more = screen.getByRole('button', { name: 'More' })
  await userEvent.click(more)
  expect(screen.getByRole('menuitem', { name: 'First' })).toHaveFocus()
  await userEvent.keyboard('{ArrowDown}')
  expect(screen.getByRole('menuitem', { name: 'Second' })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).toBeNull()
  expect(more).toHaveFocus()
})
