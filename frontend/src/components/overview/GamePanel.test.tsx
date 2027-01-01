import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { OverviewFile, StoryRoute } from '../../types'
import { GamePanel } from './GamePanel'

const file = (id: number, path: string, lines: number, done = 0, drafted = 0): OverviewFile => ({ id, path, lines, done, drafted, triage: 0 })
const route = (name: string, scripts: number[], before: string[] = []): StoryRoute => ({ name, before, scripts })

const FILES = [
  file(1, 'start_1', 100, 100),
  file(2, 'akari_1', 90, 10),
  file(3, 'mio_1', 50, 20),
  file(5, 'x_10', 30, 30),
  file(4, 'x_9', 30, 30),
  file(6, 'blank', 0),
]
const START = route('Start', [1])
const AKARI = route('Akari', [2, 99], ['Start'])
const MIO = route('Mio', [3, 6], ['Start'])

const ui = (files: OverviewFile[], routes: StoryRoute[]) => (
  <MemoryRouter>
    <GamePanel slug="s" files={files} routes={routes} />
  </MemoryRouter>
)
const table = (name: string) => screen.getByRole('region', { name })
const pick = (name: RegExp) => userEvent.click(screen.getByRole('button', { name }))
const sortBy = (name: string) => userEvent.click(screen.getByRole('button', { name }))
const paths = () => within(screen.getByRole('region', { name: 'Script list' })).getAllByRole('link').map((link) => link.textContent)
const heading = (name: string) => screen.getByRole('columnheader', { name })

test('it opens on the first route and stays there when another gets the most work', () => {
  const { rerender } = render(ui(FILES, [START, AKARI, MIO]))
  expect(table('Akari')).toBeInTheDocument()
  rerender(ui(FILES.map((f) => (f.id === 2 ? { ...f, done: 90 } : f)), [START, AKARI, MIO]))
  expect(table('Akari')).toBeInTheDocument()
})

test('a live read keeps the picked route, found by its name', async () => {
  const { rerender } = render(ui(FILES, [START, AKARI, MIO]))
  await pick(/^Mio/)
  rerender(ui(FILES, [START, { ...AKARI, name: 'Akari A' }, MIO]))
  expect(table('Mio')).toBeInTheDocument()
  rerender(ui(FILES, [START, { ...AKARI, name: 'Akari A' }, { ...MIO, name: 'Mio A' }]))
  expect(table('Akari A')).toBeInTheDocument() // gone: worked out again, most untranslated
  rerender(ui(FILES, [START, { ...AKARI, name: 'Akari A' }, MIO]))
  expect(table('Akari A')).toBeInTheDocument() // and kept, though the old name is back
})

test('a new sort survives a read and ends with another route', async () => {
  const { rerender } = render(ui(FILES, [START, AKARI, MIO]))
  await sortBy('Drafted')
  rerender(ui([...FILES], [START, AKARI, MIO]))
  expect(heading('Drafted')).toHaveAttribute('aria-sort', 'descending')
  await pick(/^Mio/)
  expect(heading('Script')).toHaveAttribute('aria-sort', 'ascending')
})

test('the scripts in no route open sorted by Progress and by natural path under Script', async () => {
  const files = [...FILES, file(7, 'y_1', 20)]
  render(ui(files, [START, AKARI, MIO]))
  await pick(/not in a route/)
  expect(heading('Progress')).toHaveAttribute('aria-sort', 'descending')
  expect(paths()).toEqual(['y_1', 'x_9', 'x_10'])
  await sortBy('Script')
  expect(paths()).toEqual(['x_9', 'x_10', 'y_1'])
})

test('when the last script in no route gets one, the first route is worked out again', async () => {
  const { rerender } = render(ui(FILES, [START, AKARI, MIO]))
  await pick(/not in a route/)
  expect(table('Not in a route')).toBeInTheDocument()
  rerender(ui(FILES, [route('Start', [1, 4, 5]), AKARI, MIO]))
  expect(table('Akari')).toBeInTheDocument()
  rerender(ui(FILES, [START, AKARI, MIO]))
  expect(table('Akari')).toBeInTheDocument()
})

test('routes that appear later open as at the start', () => {
  const { rerender } = render(ui(FILES, []))
  expect(table('Scripts')).toBeInTheDocument()
  rerender(ui(FILES, [START, AKARI, MIO]))
  expect(table('Akari')).toBeInTheDocument()
})

test('a script without lines is in no count, and a script that is gone is skipped', async () => {
  render(ui(FILES, [START, AKARI, MIO]))
  expect(within(table('Akari')).getByText('1 script, 90 lines')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '2 scripts not in a route' })).toBeInTheDocument()
  await pick(/^Mio/)
  expect(paths()).toEqual(['mio_1'])
})

test('without routes there is no map, and the scripts go by natural path under Script', async () => {
  render(ui(FILES, []))
  expect(screen.queryByRole('region', { name: 'Routes' })).not.toBeInTheDocument()
  expect(within(table('Scripts')).getByText('5 scripts, 300 lines')).toBeInTheDocument()
  expect(heading('Progress')).toHaveAttribute('aria-sort', 'descending')
  await sortBy('Script')
  expect(paths()).toEqual(['akari_1', 'mio_1', 'start_1', 'x_9', 'x_10'])
})

test('no scripts at all says so', () => {
  render(ui([], []))
  expect(within(table('Scripts')).getByText('No script files yet.')).toBeInTheDocument()
})

test('a picked route without a script with lines says so', async () => {
  render(ui(FILES, [START, AKARI, route('Later', [6])]))
  await pick(/^Later/)
  expect(within(table('Later')).getByText('No lines in this route.')).toBeInTheDocument()
})
