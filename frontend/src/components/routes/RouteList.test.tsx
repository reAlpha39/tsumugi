import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FILES, ROUTES } from './routeFixtures'
import { RouteList } from './RouteList'
import { addRoute, makeDraft } from './routesDraft'

const draft = makeDraft(ROUTES, FILES)
const rows = () => screen.getAllByRole('button')

test('the routes stand in story order with their counts, and the scripts in no route come last', () => {
  render(<RouteList draft={draft} files={FILES} selected={0} onSelect={vi.fn()} />)
  expect(rows().map((row) => [...row.children].map((part) => part.textContent))).toEqual([
    ['Prologue', '1 script, 2,692 lines'],
    ['Nana A', '3 scripts, 611 lines'],
    ['Ran A'],
    ['Not in a route', '1 script, 40 lines'],
  ])
})

test('the selected row is marked, and a click selects another', async () => {
  const onSelect = vi.fn()
  render(<RouteList draft={draft} files={FILES} selected={1} onSelect={onSelect} />)
  expect(rows().map((row) => row.getAttribute('aria-current'))).toEqual([null, 'true', null, null])
  await userEvent.click(screen.getByRole('button', { name: /Prologue/ }))
  expect(onSelect).toHaveBeenLastCalledWith(0)
  await userEvent.click(screen.getByRole('button', { name: /Not in a route/ }))
  expect(onSelect).toHaveBeenLastCalledWith(null)
})

test('a route without a name yet is called Unnamed', () => {
  render(<RouteList draft={addRoute([])} files={FILES} selected={null} onSelect={vi.fn()} />)
  expect(rows()[0]).toHaveTextContent('Unnamed')
  expect(rows()[1]).toHaveAttribute('aria-current', 'true')
})
