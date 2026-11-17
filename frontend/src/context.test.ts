import { extractsByJob } from './context'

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
