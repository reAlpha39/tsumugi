import { autofixKeptMessage } from './autofixMessage'

test('a note is shown after the Auto-fix label', () => {
  expect(autofixKeptMessage('Kept the old text. Still open: Too long for box')).toBe(
    'Auto-fix: Kept the old text. Still open: Too long for box',
  )
})

test('a note is trimmed', () => {
  expect(autofixKeptMessage('  nothing better \n')).toBe('Auto-fix: nothing better')
})

test.each([null, '', '   ', '\n\t'])('a %j note says the old text was kept', (note) => {
  expect(autofixKeptMessage(note)).toBe('Auto-fix kept the old text.')
})
