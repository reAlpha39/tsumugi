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
  const button = screen.getByRole('button', { name: 'Waiting for you, 2 projects' })
  expect(button).toHaveAttribute('aria-expanded', 'false')
  expect(button).toHaveTextContent('2')
  expect(within(button).getByText('2')).toHaveClass('rounded-full', 'bg-ochre-tint', 'text-ochre-ink') // the rail's Triage count
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
})

test('one project reads "1 project"', () => {
  mount([calm])
  expect(screen.getByRole('button', { name: 'Waiting for you, 1 project' })).toBeInTheDocument()
})

test('opening shows a row per project, its name to Overview and its counts under Triage and Reference', async () => {
  const user = userEvent.setup()
  mount([busy, calm])
  await user.click(screen.getByRole('button', { name: /Waiting for you/ }))
  const panel = screen.getByRole('region', { name: 'Waiting for you' })
  expect(screen.getByRole('button', { name: /Waiting for you/ })).toHaveAttribute('aria-expanded', 'true')
  expect(within(panel).getByText('2 projects')).toBeInTheDocument()
  expect(within(panel).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Project', 'Triage', 'Reference'])
  const [, alpha, beta] = within(panel).getAllByRole('row')
  expect(within(alpha).getByRole('link', { name: 'Alpha' })).toHaveAttribute('href', '/p/a/overview')
  expect(within(alpha).getByRole('link', { name: 'Running 09:05' })).toHaveAttribute('href', '/p/a/pipeline')
  const triage = within(alpha).getByRole('link', { name: '3 in Triage' })
  expect(triage).toHaveAttribute('href', '/p/a/triage')
  expect(triage).toHaveTextContent(/^3$/)
  expect(triage).toHaveClass('rounded-full', 'bg-ochre-tint', 'text-ochre-ink') // the rail's count pill
  expect(within(alpha).getByRole('link', { name: '1 proposal' })).toHaveAttribute('href', '/p/a/reference')
  expect(within(beta).getAllByRole('link').map((l) => l.getAttribute('aria-label') ?? l.textContent)).toEqual(['Beta', '4 proposals'])
  expect(within(beta).getAllByRole('cell')[0]).toBeEmptyDOMElement() // no Triage lines: an empty cell, not a 0
})

test('Escape closes the panel and gives focus back to the button', async () => {
  const user = userEvent.setup()
  mount([busy])
  const button = screen.getByRole('button', { name: /Waiting for you/ })
  await user.click(button)
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})

test('a click outside closes the panel', async () => {
  const user = userEvent.setup()
  mount([busy])
  await user.click(screen.getByRole('button', { name: /Waiting for you/ }))
  fireEvent.mouseDown(screen.getByText('Outside'))
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
})

test('following a link closes the panel', async () => {
  const user = userEvent.setup()
  mount([busy])
  await user.click(screen.getByRole('button', { name: /Waiting for you/ }))
  await user.click(screen.getByRole('link', { name: '3 in Triage' }))
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
})

test('with nothing waiting the button has no count and the panel says so', async () => {
  const user = userEvent.setup()
  mount([])
  const button = screen.getByRole('button', { name: 'Waiting for you' })
  expect(button).not.toHaveTextContent(/\d/)
  await user.click(button)
  expect(within(screen.getByRole('region', { name: 'Waiting for you' })).getByText('Nothing waiting.')).toBeInTheDocument()
})

test('the button marks a run going, and only then', () => {
  const { unmount } = mount([busy])
  expect(screen.getByRole('button', { name: /Waiting for you/ })).toHaveAttribute('data-running')
  unmount()
  mount([calm])
  expect(screen.getByRole('button', { name: /Waiting for you/ })).not.toHaveAttribute('data-running')
})

test('Escape closes the panel even when focus is not inside it', async () => {
  const user = userEvent.setup()
  mount([busy])
  const button = screen.getByRole('button', { name: /Waiting for you/ })
  await user.click(button)
  button.blur() // Safari and Firefox on macOS do not focus a clicked button
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('region', { name: 'Waiting for you' })).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})
