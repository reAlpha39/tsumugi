import { readiness } from '../../test/factories'
import { nextStep } from './nextStep'

const step = (state: 'not_built' | 'stale' | 'current', installed: 'none' | 'installed' | 'older') => {
  const { build, install } = readiness({ build: { state }, install: { state: installed } })
  return nextStep(build, install)
}

test.each(['none', 'installed', 'older'] as const)('no current patch means build (install %s)', (installed) => {
  expect(step('not_built', installed)).toBe('build')
  expect(step('stale', installed)).toBe('build')
})

test('a current patch is installed, then launched', () => {
  expect(step('current', 'none')).toBe('install')
  expect(step('current', 'older')).toBe('install')
  expect(step('current', 'installed')).toBe('launch')
})
