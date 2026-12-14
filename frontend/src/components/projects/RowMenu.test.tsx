import { beforeEach } from 'vitest'
import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { project } from '../../test/factories'
import { DeleteDialog } from './DeleteDialog'
import { RowMenu } from './RowMenu'
import { mountToaster } from '../../test/toast'

function setup(canDelete = true) {
  const onDelete = vi.fn()
  render(
    <MemoryRouter>
      <button>outside</button>
      <RowMenu project={project()} canDelete={canDelete} onDelete={onDelete} />
    </MemoryRouter>,
  )
  return { onDelete, user: userEvent.setup(), trigger: screen.getByRole('button', { name: 'More for Sample' }) }
}

test('opens a menu with Settings, Patch and Delete project', async () => {
  const { user, trigger } = setup()
  expect(trigger).toHaveAttribute('aria-haspopup', 'menu')
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
  await user.click(trigger)
  expect(trigger).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('menu')).toBeInTheDocument()
  expect(screen.getAllByRole('menuitem').map((i) => i.textContent)).toEqual(['Settings', 'Patch', 'Delete project…'])
  expect(screen.getByRole('menuitem', { name: 'Settings' })).toHaveAttribute('href', '/p/s/settings/game')
  expect(screen.getByRole('menuitem', { name: 'Patch' })).toHaveAttribute('href', '/p/s/patch')
})

test('Escape closes the menu and returns focus to the button', async () => {
  const { user, trigger } = setup()
  await user.click(trigger)
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(trigger).toHaveFocus()
})

test('a click outside closes the menu', async () => {
  const { user, trigger } = setup()
  await user.click(trigger)
  await user.click(screen.getByRole('button', { name: 'outside' }))
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
})

test('arrow keys move focus between the items', async () => {
  const { user, trigger } = setup()
  await user.click(trigger)
  const [settings, patch, del] = screen.getAllByRole('menuitem')
  expect(settings).toHaveFocus()
  await user.keyboard('{ArrowDown}')
  expect(patch).toHaveFocus()
  await user.keyboard('{ArrowDown}')
  expect(del).toHaveFocus()
  await user.keyboard('{ArrowDown}')
  expect(settings).toHaveFocus()
  await user.keyboard('{ArrowUp}')
  expect(del).toHaveFocus()
})

test('choosing Delete project calls onDelete and closes the menu', async () => {
  const { user, trigger, onDelete } = setup()
  await user.click(trigger)
  await user.click(screen.getByRole('menuitem', { name: 'Delete project…' }))
  expect(onDelete).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
})

test('Delete project is disabled without host actions', async () => {
  const { user, trigger, onDelete } = setup(false)
  await user.click(trigger)
  const del = screen.getByRole('menuitem', { name: 'Delete project…' })
  expect(del).toBeDisabled()
  await user.click(del)
  expect(onDelete).not.toHaveBeenCalled()
})

test.each(['Cancel', 'Escape'])('focus returns to the menu button after the delete dialog is dismissed with %s', async (how) => {
  function Host() {
    const [deleting, setDeleting] = useState(false)
    return (
      <>
        <RowMenu project={project()} canDelete onDelete={() => setDeleting(true)} />
        {deleting && <DeleteDialog project={project()} onCancel={() => setDeleting(false)} onDeleted={() => setDeleting(false)} />}
      </>
    )
  }
  const user = userEvent.setup()
  render(<MemoryRouter><Host /></MemoryRouter>)
  const trigger = screen.getByRole('button', { name: 'More for Sample' })
  await user.click(trigger)
  await user.click(screen.getByRole('menuitem', { name: 'Delete project…' }))
  expect(screen.getByRole('alertdialog')).toBeInTheDocument()
  if (how === 'Cancel') await user.click(screen.getByRole('button', { name: 'Cancel' }))
  else await user.keyboard('{Escape}')
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  expect(trigger).toHaveFocus()
})

beforeEach(mountToaster)
