import { render, screen } from '@testing-library/react'
import { MessageWindow } from './MessageWindow'

const preview = {
  lines: ["The cultural festival's tomorrow, right?", 'You ready?'],
  fits: true,
  chars_per_line: 60,
  lines_per_box: 3,
}

test("renders wrapped lines at the game's width", () => {
  render(<MessageWindow speaker="Ren" preview={preview} />)
  expect(screen.getByText('Ren')).toBeInTheDocument()
  expect(screen.getByText('You ready?')).toBeInTheDocument()
  // jsdom drops `ch` units from the parsed style, so the style attribute is what can be asserted
  expect(screen.getByTestId('message-text').getAttribute('style')).toContain('width: 60ch')
  expect(screen.getByText('Fits in 2 of 3 lines')).toBeInTheDocument()
})

test('never re-wraps the game-wrapped rows; a narrow container scrolls the box sideways', () => {
  render(<MessageWindow speaker="Ren" preview={preview} />)
  const text = screen.getByTestId('message-text')
  // the rows are already wrapped at the game's width, so a narrow pane must not wrap them again
  expect(text.getAttribute('style')).not.toContain('max-width')
  text.querySelectorAll('p').forEach((row) => {
    expect(row).toHaveClass('whitespace-pre')
    expect(row).not.toHaveClass('whitespace-pre-wrap')
  })
  expect(text.parentElement).toHaveClass('overflow-x-auto')
})

test('overflow is called out', () => {
  render(
    <MessageWindow
      speaker={null}
      preview={{ lines: ['a', 'b', 'c', 'd'], fits: false, chars_per_line: 60, lines_per_box: 3 }}
    />,
  )
  expect(screen.getByText('Overflows: 4 of 3 lines')).toHaveClass('text-crimson')
})

test('says so when there is no translation', () => {
  render(<MessageWindow speaker="Ren" preview={{ ...preview, lines: [] }} />)
  expect(screen.getByText('Not translated yet')).toBeInTheDocument()
  expect(screen.queryByTestId('message-text')).not.toBeInTheDocument()
})
