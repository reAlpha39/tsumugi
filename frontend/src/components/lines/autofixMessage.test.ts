import { line } from '../../test/factories'
import { autofixKeptMessage } from './autofixMessage'

const kept = line(7)

test('a note is shown after the line and the Auto-fix label', () => {
  expect(autofixKeptMessage(kept, 'Kept the old text. Still open: Too long for box')).toBe(
    `Line ${kept.ordinal}: Auto-fix: Kept the old text. Still open: Too long for box`,
  )
})

test('a note is trimmed', () => {
  expect(autofixKeptMessage(kept, '  nothing better \n')).toBe(`Line ${kept.ordinal}: Auto-fix: nothing better`)
})

test.each([null, '', '   ', '\n\t'])('a %j note says the old text was kept', (note) => {
  expect(autofixKeptMessage(kept, note)).toBe(`Line ${kept.ordinal}: Auto-fix kept the old text.`)
})
