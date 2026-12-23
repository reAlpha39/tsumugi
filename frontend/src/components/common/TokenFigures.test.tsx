import { render, screen } from '@testing-library/react'
import { TokenFigures } from './TokenFigures'

test('input, cached and output show as figures that name themselves', () => {
  const { container } = render(<TokenFigures stats={{ tokens_in: 886_400, tokens_out: 12_900, tokens_cached: 700_000 }} empty="n/a" />)
  expect(screen.getByTitle('Input tokens')).toHaveTextContent('886.4k in')
  expect(screen.getByTitle('Input tokens read from cache')).toHaveTextContent('700k cached')
  expect(screen.getByTitle('Output tokens')).toHaveTextContent('12.9k out')
  expect(container.querySelectorAll('svg[aria-hidden="true"]')).toHaveLength(3)
})

test('a cache count nobody reported is left out, a reported zero is not', () => {
  const { rerender } = render(<TokenFigures stats={{ tokens_in: 10, tokens_out: 5 }} empty="n/a" />)
  expect(screen.queryByTitle('Input tokens read from cache')).not.toBeInTheDocument()
  rerender(<TokenFigures stats={{ tokens_in: 10, tokens_out: 5, tokens_cached: 0 }} empty="n/a" />)
  expect(screen.getByTitle('Input tokens read from cache')).toHaveTextContent('0 cached')
})

test.each([
  { tokens_in: null, tokens_out: 5 },
  { tokens_in: 10, tokens_out: null },
])('an unknown side shows only the empty text', (stats) => {
  const { container } = render(<TokenFigures stats={stats} empty="n/a" />)
  expect(container).toHaveTextContent(/^n\/a$/)
})
