import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { project } from '../../test/factories'
import type { WaitingProject } from './projectList'
import { WaitingMenu } from './WaitingMenu'

const busy: WaitingProject = {
  project: project({}, { id: 'a', title: 'Alpha' }),
  run: { label: 'Running', started: '09:05' },
  triage: 3,
  proposals: 1,
}
const calm: WaitingProject = { project: project({}, { id: 'b', title: 'Beta' }), run: null, triage: 0, proposals: 4 }

function mount(projects: WaitingProject[]) {
  return render(
    <MemoryRouter>
      <p>Outside</p>
      <WaitingMenu projects={projects} />
    </MemoryRouter>,
  )
}

test('the button names how many projects wait and starts closed', () => {
  mount([busy, calm])
  const button = screen.getByRole('button', { name: 'Waiting on you, 2 projects' })
  expect(button).toHaveAttribute('aria-expanded', 'false')
  expect(button).toHaveTextContent('2')
  expect(within(button).getByText('2')).toHaveClass('rounded-full', 'bg-ochre-tint', 'text-ochre-ink') // the rail's Triage count
  expect(screen.queryByRole('region', { name: 'Waiting on you' })).not.toBeInTheDocument()
})

test('one project reads "1 project"', () => {
  mount([calm])
  expect(screen.getByRole('button', { name: 'Waiting on you, 1 project' })).toBeInTheDocument()
})

test('opening shows one row per project with its links', async () => {
  const user = userEvent.setup()
  mount([busy, calm])
  await user.click(screen.getByRole('button', { name: /Waiting on you/ }))
  const panel = screen.getByRole('region', { name: 'Waiting on you' })
  expect(screen.getByRole('button', { name: /Waiting on you/ })).toHaveAttribute('aria-expanded', 'true')
  const rows = within(panel).getAllByRole('listitem')
  expect(rows).toHaveLength(2)
  expect(within(rows[0]).getByText('Alpha')).toBeInTheDocument()
  expect(within(rows[0]).getByRole('link', { name: 'Running 09:05' })).toHaveAttribute('href', '/p/a/pipeline')
  expect(within(rows[0]).getByRole('link', { name: '3 in Triage' })).toHaveAttribute('href', '/p/a/triage')
  expect(within(rows[0]).getByRole('link', { name: '1 proposal' })).toHaveAttribute('href', '/p/a/reference')
  expect(within(rows[1]).getAllByRole('link').map((l) => l.textContent)).toEqual(['4 proposals'])
})

test('Escape closes the panel and gives focus back to the button', async () => {
  const user = userEvent.setup()
  mount([busy])
  const button = screen.getByRole('button', { name: /Waiting on you/ })
  await user.click(button)
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('region', { name: 'Waiting on you' })).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})

test('a click outside closes the panel', async () => {
  const user = userEvent.setup()
  mount([busy])
  await user.click(screen.getByRole('button', { name: /Waiting on you/ }))
  fireEvent.mouseDown(screen.getByText('Outside'))
  expect(screen.queryByRole('region', { name: 'Waiting on you' })).not.toBeInTheDocument()
})

test('following a link closes the panel', async () => {
  const user = userEvent.setup()
  mount([busy])
  await user.click(screen.getByRole('button', { name: /Waiting on you/ }))
  await user.click(screen.getByRole('link', { name: '3 in Triage' }))
  expect(screen.queryByRole('region', { name: 'Waiting on you' })).not.toBeInTheDocument()
})

test('with nothing waiting the button has no count and the panel says so', async () => {
  const user = userEvent.setup()
  mount([])
  const button = screen.getByRole('button', { name: 'Waiting on you' })
  expect(button).not.toHaveTextContent(/\d/)
  await user.click(button)
  expect(within(screen.getByRole('region', { name: 'Waiting on you' })).getByText('Nothing waiting.')).toBeInTheDocument()
})

test('the button marks a run going, and only then', () => {
  const { unmount } = mount([busy])
  expect(screen.getByRole('button', { name: /Waiting on you/ })).toHaveAttribute('data-running')
  unmount()
  mount([calm])
  expect(screen.getByRole('button', { name: /Waiting on you/ })).not.toHaveAttribute('data-running')
})

test('Escape closes the panel even when focus is not inside it', async () => {
  const user = userEvent.setup()
  mount([busy])
  const button = screen.getByRole('button', { name: /Waiting on you/ })
  await user.click(button)
  button.blur() // Safari and Firefox on macOS do not focus a clicked button
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('region', { name: 'Waiting on you' })).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})
