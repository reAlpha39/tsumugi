import { render } from '@testing-library/react'
import { expect, test } from 'vitest'
import { JaName } from './JaName'

test('JaName puts a break opportunity only after ・', () => {
  const { container } = render(<JaName text="ニコラ・ケフェウス" />)
  expect(container.querySelectorAll('wbr')).toHaveLength(1)
  const span = container.querySelector('span.ja-name')
  expect(span).toHaveAttribute('lang', 'ja')
  expect(span).toHaveTextContent('ニコラ・ケフェウス')
})

test('a name with no ・ has no break opportunity', () => {
  const { container } = render(<JaName text="常連さん" />)
  expect(container.querySelectorAll('wbr')).toHaveLength(0)
})
