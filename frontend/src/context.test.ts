import { extractsByJob, importsDirectly } from './context'

test('an artemis project gets its raw scripts from an extraction job', () => {
  expect(extractsByJob('artemis')).toBe(true)
})

test('bgi, yu-ris, siglus, artemis and hibiki get theirs from a job too', () => {
  expect(extractsByJob('bgi')).toBe(true)
  expect(extractsByJob('yuris')).toBe(true)
  expect(extractsByJob('siglus')).toBe(true)
  expect(extractsByJob('hibiki')).toBe(true)
})

test('a kirikiri project does not, and neither does an engine it does not know', () => {
  expect(extractsByJob('kirikiri')).toBe(false)
  expect(extractsByJob('')).toBe(false)
})

test('catsystem2 gets its raw scripts from a job that reads the game folder, as hibiki does', () => {
  expect(extractsByJob('catsystem2')).toBe(true)
  expect(importsDirectly('catsystem2')).toBe(true)
  expect(importsDirectly('hibiki')).toBe(true)
  expect(importsDirectly('bgi')).toBe(false)
})

test('nscripter2 gets its raw scripts from a job that reads the game folder too', () => {
  expect(extractsByJob('nscripter2')).toBe(true)
  expect(importsDirectly('nscripter2')).toBe(true)
})

test('tyranoscript gets its raw scripts from a job that reads the game folder too', () => {
  expect(extractsByJob('tyranoscript')).toBe(true)
  expect(importsDirectly('tyranoscript')).toBe(true)
})
