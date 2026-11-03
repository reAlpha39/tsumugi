import { extractsByJob } from './context'

test('an artemis project gets its raw scripts from an extraction job', () => {
  expect(extractsByJob('artemis')).toBe(true)
})

test('bgi and yu-ris get theirs from a job too', () => {
  expect(extractsByJob('bgi')).toBe(true)
  expect(extractsByJob('yuris')).toBe(true)
})

test('a kirikiri project does not', () => {
  expect(extractsByJob('kirikiri')).toBe(false)
})
