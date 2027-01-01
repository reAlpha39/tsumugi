import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { MissingRow } from '../../types'
import { MissingDetails } from './MissingDetails'

const missing: MissingRow[] = [
  { id: 3, name: 'Akari', lacks: ['gender', 'style'] },
  { id: 5, name: '先生', lacks: ['gender'] },
  { id: 8, name: 'Mio', lacks: ['style'] },
]

function card(rows: MissingRow[] | null, { hasCharacters = true, hasFailed = false } = {}) {
  return render(
    <MemoryRouter>
      <MissingDetails slug="s" rows={rows} hasCharacters={hasCharacters} hasFailed={hasFailed} />
    </MemoryRouter>,
  )
}

const title = () => screen.getByRole('heading', { name: 'Missing details' })

test('each row names what is missing and opens its character', () => {
  card(missing)
  expect(screen.getByRole('link', { name: 'Akari Gender, speaking style' })).toHaveAttribute('href', '/p/s/reference?tab=characters&item=c3')
  expect(screen.getByRole('link', { name: '先生 Gender' })).toHaveAttribute('href', '/p/s/reference?tab=characters&item=c5')
  expect(screen.getByRole('link', { name: 'Mio Speaking style' })).toBeInTheDocument()
})

test('only a Japanese name is marked as Japanese', () => {
  card(missing)
  expect(screen.getByText('先生')).toHaveAttribute('lang', 'ja')
  expect(screen.getByText('Akari')).not.toHaveAttribute('lang')
})

test('the number beside the title is that of the rows', () => {
  card(Array.from({ length: 1200 }, (_, id) => ({ id, name: `N${id}`, lacks: ['gender' as const] })))
  expect(title().nextElementSibling).toHaveTextContent('1,200')
})

test.each([
  [true, 'Nothing is missing'],
  [false, 'No characters yet'],
])('with characters %s an empty list says %s, without a number', (hasCharacters, text) => {
  card([], { hasCharacters })
  expect(screen.getByText(text)).toBeInTheDocument()
  expect(title().nextElementSibling).toBeNull()
  expect(screen.queryByRole('link')).toBeNull()
})

test('shows bars while the rows are not read', () => {
  const { container } = card(null)
  expect(container.querySelector('.shown-late')).not.toBeNull()
  expect(title().nextElementSibling).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('says that it could not load', () => {
  const { container } = card(null, { hasFailed: true })
  expect(screen.getByRole('alert')).toHaveTextContent('Could not load.')
  expect(container.querySelector('.shown-late')).toBeNull()
})

test('keeps the rows under the notice when a later read fails', () => {
  card(missing, { hasFailed: true })
  expect(screen.getByRole('alert')).toHaveTextContent('Could not load.')
  expect(screen.getAllByRole('link')).toHaveLength(3)
})

test('is at least 150px high, and at most 320px where the page is stacked', () => {
  card(missing)
  const [box] = screen.getAllByRole('region', { name: 'Missing details' })
  expect(box).toHaveClass('min-h-[150px]', 'max-[1000px]:max-h-[320px]')
})
