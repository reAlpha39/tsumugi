import { render, screen } from '@testing-library/react'
import { MessageWindow } from './MessageWindow'

const preview = {
  lines: ["The cultural festival's tomorrow, right?", 'You ready?'],
  fits: true,
  chars_per_line: 60,
  lines_per_box: 3,
  longest_row: 40,
}

test("renders wrapped lines at the game's width", () => {
  render(<MessageWindow speaker="Ren" preview={preview} />)
  expect(screen.getByText('Ren')).toBeInTheDocument()
  expect(screen.getByText('You ready?')).toBeInTheDocument()
  // jsdom drops `ch` units from the parsed style, so the style attribute is what can be asserted
  expect(screen.getByTestId('message-text').getAttribute('style')).toContain('width: 60ch')
  expect(screen.getByText('Fits in 2 of 3 lines, longest row 40 of 60')).toBeInTheDocument()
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
      preview={{ lines: ['a', 'b', 'c', 'd'], fits: false, chars_per_line: 60, lines_per_box: 3, longest_row: 1 }}
    />,
  )
  expect(screen.getByText('Overflows: 4 of 3 lines, longest row 1 of 60')).toHaveClass('text-crimson')
})

test('says so when there is no translation', () => {
  render(<MessageWindow speaker="Ren" preview={{ ...preview, lines: [] }} />)
  expect(screen.getByText('Not translated yet')).toBeInTheDocument()
  expect(screen.queryByTestId('message-text')).not.toBeInTheDocument()
  expect(screen.queryByText(/longest row/)).not.toBeInTheDocument()
})

test("shows the server's longest row, which may count cells", () => {
  render(
    <MessageWindow
      speaker={null}
      preview={{ lines: ['Q＆A ♥'], fits: true, chars_per_line: 59, lines_per_box: 5, longest_row: 7 }}
    />,
  )
  expect(screen.getByText('Fits in 1 of 5 lines, longest row 7 of 59')).toBeInTheDocument()
})

test('a row wider than the box still fits by rows and says how wide it is', () => {
  render(
    <MessageWindow
      speaker={null}
      preview={{ lines: ['x'.repeat(52)], fits: true, chars_per_line: 46, lines_per_box: 3, longest_row: 52 }}
    />,
  )
  expect(screen.getByText('Fits in 1 of 3 lines, longest row 52 of 46')).toHaveClass('text-muted')
  expect(screen.getByTestId('message-text').parentElement?.style.fontSize).toContain('(31.2)')
})

test('scales the font to the column with a size-specific cap', () => {
  const sizedPreview = { ...preview, chars_per_line: 46 }
  const { rerender } = render(<MessageWindow speaker="Ren" preview={sizedPreview} />)
  const box = () => screen.getByTestId('message-text').parentElement!
  expect(box().getAttribute('style')).toContain('font-size: max(9px, min(11px, (100cqi - 26px) / (27.6)))')
  expect(box().parentElement).toHaveClass('@container', 'w-full')

  rerender(<MessageWindow speaker="Ren" preview={sizedPreview} size="wide" />)
  expect(box().getAttribute('style')).toContain('font-size: max(9px, min(12px, (100cqi - 26px) / (27.6)))')
  expect(screen.getByText('You ready?')).toBeInTheDocument()
  expect(screen.getByText('Fits in 2 of 3 lines, longest row 40 of 46')).toBeInTheDocument()
})

test('the speaker tab is a solid indigo fill', () => {
  render(<MessageWindow speaker="Ren" preview={preview} />)
  expect(screen.getByText('Ren')).toHaveClass('bg-indigo-solid')
})

