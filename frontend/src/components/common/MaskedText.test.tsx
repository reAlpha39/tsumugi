import { render, screen } from '@testing-library/react'
import { MaskedText } from './MaskedText'

test('a placeholder is a mono chip and the rest is plain text', () => {
  render(
    <p data-testid="line">
      <MaskedText text="Hello [[T0]] there" />
    </p>,
  )
  const chip = screen.getByText('[[T0]]')
  expect(chip).toHaveClass('font-mono')
  expect(chip).toHaveClass('border')
  expect(chip.className).not.toContain('shadow')
  expect(screen.getByTestId('line')).toHaveTextContent('Hello [[T0]] there')
  expect(screen.getByTestId('line').querySelectorAll('.font-mono')).toHaveLength(1)
})

test('text without placeholders has no chip', () => {
  render(
    <p data-testid="line">
      <MaskedText text="[[ not one, [T1] neither" />
    </p>,
  )
  expect(screen.getByTestId('line').querySelector('.font-mono')).toBeNull()
})
