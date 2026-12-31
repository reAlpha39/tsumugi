import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FILES, ROUTES } from './routeFixtures'
import { RouteChart, type RouteChartProps } from './RouteChart'
import { addRoute, makeDraft } from './routesDraft'

const draft = makeDraft([...ROUTES, { name: 'Nana end', before: ['Nana A'], scripts: [] }], FILES)
const [PROLOGUE, NANA, RAN, END] = [0, 1, 2, 3]

function renderChart(props: Partial<RouteChartProps> = {}) {
  const [onSelect, onAdd] = [vi.fn(), vi.fn()]
  const { container } = render(
    <RouteChart draft={draft} files={FILES} selected={null} onSelect={onSelect} onAdd={onAdd} tools={null} isLocked={false} width={800} isTree={false} {...props} />,
  )
  return { onSelect, onAdd, arrows: () => [...container.querySelectorAll('path[marker-end]')] }
}
const button = (name: RegExp | string) => screen.getByRole('button', { name })
const cards = () => screen.getAllByRole('listitem').map((card) => within(card).getAllByRole('button')[0])

test('the routes stand in story order with their lines, and the scripts in no route stand above them', () => {
  renderChart()
  expect(cards().map((card) => [...card.children].map((part) => part.textContent))).toEqual([
    ['Prologue', '2,692 lines'],
    ['Nana A', '611 lines'],
    ['Nana end', 'No scripts'],
    ['Ran A', 'No scripts'],
  ])
  expect(button(/^Not in a route/)).toHaveTextContent('1 script, 40 lines')
  expect(screen.getAllByRole('button')[0]).toBe(button(/^Not in a route/)) // above the chart, so it stays in view
})

test('scripts without a line still count', () => {
  renderChart({ files: FILES.map((file) => ({ ...file, lines: 0 })) })
  expect(button(/^Nana A/)).toHaveTextContent('3 scripts')
})

test('there is an arrow for each route read first; those the selected route waits for are marked', () => {
  const { arrows } = renderChart({ selected: NANA })
  expect(arrows().map((arrow) => arrow.classList.contains('stroke-indigo'))).toEqual([false, true]) // drawn last, on top
})

test('the selected card is marked, and a click selects another', async () => {
  const { onSelect } = renderChart({ selected: NANA })
  expect(cards().map((card) => card.getAttribute('aria-current'))).toEqual([null, 'true', null, null])
  await userEvent.click(button(/^Prologue/))
  expect(onSelect).toHaveBeenLastCalledWith(PROLOGUE)
  await userEvent.click(button(/^Not in a route/))
  expect(onSelect).toHaveBeenLastCalledWith(null)
})

test('the plus of the selected card adds a route after it, Add route one that depends on nothing', async () => {
  const { onAdd } = renderChart({ selected: END })
  expect(within(screen.getAllByRole('listitem')[2]).getAllByRole('button')[1]).toBe(button(/^Add a route after/)) // Tab goes from the card to its plus
  await userEvent.click(button('Add a route after Nana end'))
  expect(onAdd).toHaveBeenLastCalledWith(END)
  await userEvent.click(button('Add route'))
  expect(onAdd).toHaveBeenLastCalledWith(null)
})

test('without routes there are only the scripts and Add route', () => {
  renderChart({ draft: [] })
  expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Not in a route5 scripts, 3,343 lines', 'Add route'])
  expect(button(/^Not in a route/)).toHaveAttribute('aria-current', 'true')
})

test('a route without a name yet is called Unnamed', () => {
  renderChart({ draft: addRoute([], null), selected: 0 })
  expect(cards()[0]).toHaveTextContent('Unnamed')
  expect(button('Add a route after Unnamed')).toBeInTheDocument()
})

test('on a narrow screen every route has a row of its own', () => {
  renderChart({ isTree: true, width: 300, selected: RAN })
  const tops = screen.getAllByRole('listitem').map((card) => card.style.top)
  expect(new Set(tops).size).toBe(4)
})

test('locked, neither the scripts in no route nor the routes can be used, but the tools beside them can', () => {
  const tools = <button type="button">Tool</button>
  renderChart({ tools })
  expect(document.querySelector('[inert]')).toBeNull()
  cleanup()
  renderChart({ tools, isLocked: true })
  for (const name of [/^Not in a route/, /^Nana A/, 'Add route']) expect(button(name).closest('[inert]')).not.toBeNull()
  expect(button('Tool').closest('[inert]')).toBeNull()
})
