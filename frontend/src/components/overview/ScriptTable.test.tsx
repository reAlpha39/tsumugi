import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import type { OverviewFile } from '../../types'
import { LinesBar } from './LinesBar'
import { ScriptTable } from './ScriptTable'

const file = (id: number, path: string, lines: number, done = 0, drafted = 0, triage = 0): OverviewFile => ({ id, path, lines, done, drafted, triage })
const A = file(1, 'a_10', 90, 12, 70, 0)
const B = file(2, 'a_2', 78, 74, 0, 4)
const C = file(3, 'b_1', 85, 45, 40, 0)

const ui = (files: OverviewFile[], isStory = false) => (
  <MemoryRouter>
    <ScriptTable slug="s" title="Akari" files={files} isStory={isStory} empty="No script files yet." />
  </MemoryRouter>
)

const paths = () => screen.getAllByRole('link').map((link) => link.textContent)
const heading = (name: string) => screen.getByRole('columnheader', { name })
const sortBy = (name: string) => userEvent.click(screen.getByRole('button', { name }))
const row = (path: string) => screen.getByRole('link', { name: path }).closest('tr')!
const cells = (path: string) => within(row(path)).getAllByRole('cell').map((cell) => cell.textContent)

test('the card is named by its title and counts its scripts and lines', () => {
  const { rerender } = render(ui([A, B, C]))
  const card = screen.getByRole('region', { name: 'Akari' })
  expect(within(card).getByText('3 scripts, 253 lines')).toBeInTheDocument()
  expect(within(card).getByRole('region', { name: 'Script list' })).toContainElement(screen.getByRole('table'))
  rerender(ui([file(4, 'one', 1)]))
  expect(screen.getByText('1 script, 1 line')).toBeInTheDocument()
})

test('a row reads done of lines, and a zero is blank', () => {
  render(ui([A, B, file(4, 'big', 4400, 1200, 2000, 1100)]))
  expect(cells('a_2')).toEqual(['a_2', '74 of 78', '', '4 in Triage'])
  expect(cells('a_10')).toEqual(['a_10', '12 of 90', '70', ''])
  expect(cells('big')).toEqual(['big', '1,200 of 4,400', '2,000', '1,100 in Triage'])
  // from 720 px up the column's header says it, so the words go
  expect(within(row('a_2')).getByText('in Triage')).toHaveClass('sr-only', 'min-[720px]:hidden')
})

test('without a story order it opens on Progress, and each heading sorts and turns round', async () => {
  render(ui([B, C, A]))
  expect(paths()).toEqual(['a_10', 'b_1', 'a_2'])
  expect(heading('Progress')).toHaveAttribute('aria-sort', 'descending')
  expect(heading('Script')).not.toHaveAttribute('aria-sort')

  await sortBy('Progress')
  expect(paths()).toEqual(['a_2', 'b_1', 'a_10'])
  expect(heading('Progress')).toHaveAttribute('aria-sort', 'ascending')

  await sortBy('Script')
  expect(paths()).toEqual(['a_2', 'b_1', 'a_10']) // the order given
  expect(heading('Script')).toHaveAttribute('aria-sort', 'ascending')
  await sortBy('Script')
  expect(paths()).toEqual(['a_10', 'b_1', 'a_2'])
  expect(heading('Script')).toHaveAttribute('aria-sort', 'descending')

  await sortBy('Drafted')
  expect(paths()).toEqual(['a_10', 'b_1', 'a_2'])
  expect(heading('Drafted')).toHaveAttribute('aria-sort', 'descending')
  await sortBy('Drafted')
  expect(paths()).toEqual(['a_2', 'b_1', 'a_10'])

  await sortBy('Triage')
  expect(paths()).toEqual(['a_2', 'a_10', 'b_1'])
  expect(heading('Triage')).toHaveAttribute('aria-sort', 'descending')
  await sortBy('Triage')
  expect(paths()).toEqual(['a_10', 'b_1', 'a_2'])
})

test('in story order it opens on Script, and Progress then starts with the most first', async () => {
  render(ui([B, C, A], true))
  expect(paths()).toEqual(['a_2', 'b_1', 'a_10'])
  expect(heading('Script')).toHaveAttribute('aria-sort', 'ascending')
  await sortBy('Progress')
  expect(heading('Progress')).toHaveAttribute('aria-sort', 'descending')
  expect(paths()).toEqual(['a_10', 'b_1', 'a_2'])
})

test('a new read keeps the sort and moves each row with its script, even with equal paths', async () => {
  const [one, two] = [file(5, 'same', 10, 1), file(6, 'same', 10, 2)]
  const { rerender } = render(ui([one, two], true))
  const first = screen.getAllByRole('row')[1]
  await sortBy('Script')
  rerender(ui([{ ...one }, { ...two }], true))
  expect(heading('Script')).toHaveAttribute('aria-sort', 'descending')
  expect(screen.getAllByRole('row')[2]).toBe(first)
  expect(screen.getAllByRole('row')).toHaveLength(3)
})

test('a script links to its lines, with its full path as the tooltip', () => {
  render(ui([B]))
  const link = screen.getByRole('link', { name: 'a_2' })
  expect(link).toHaveAttribute('href', '/p/s/lines?file=2')
  expect(link).toHaveAttribute('title', 'a_2')
})

test('the link stays in its row in WebKit, which takes a transform and not `relative` on a tr', () => {
  render(ui([B]))
  expect(row('a_2')).toHaveClass('[transform:translate(0)]')
})

test('the heading separates thousands in both counts, and a cut title reads in full on hover', () => {
  render(ui(Array.from({ length: 1000 }, (_, i) => file(i + 1, `s_${i}`, 2))))
  expect(screen.getByText('1,000 scripts, 2,000 lines')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Akari' })).toHaveAttribute('title', 'Akari')
})

test('no files show the empty text in place of the table', () => {
  render(ui([]))
  expect(screen.getByText('No script files yet.')).toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(screen.queryByText(/scripts,/)).not.toBeInTheDocument()
})

const widths = (container: HTMLElement) => [...container.querySelectorAll<HTMLElement>('span > span')].map((part) => part.style.width)

test('the bar has done, then drafted and Triage together, and nothing for a script without lines', () => {
  const { container, rerender } = render(<LinesBar sum={{ lines: 100, done: 40, drafted: 25, triage: 5 }} />)
  expect(widths(container)).toEqual(['40%', '30%'])
  expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
  rerender(<LinesBar sum={{ lines: 0, done: 0, drafted: 0, triage: 0 }} />)
  expect(widths(container)).toEqual(['0%', '0%'])
})
