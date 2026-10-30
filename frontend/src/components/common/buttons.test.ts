import { expect, test } from 'vitest'
import { dangerButton, primaryButton, secondaryButton } from './buttons'

test('button labels stay on one line', () => {
  for (const button of [primaryButton, secondaryButton, dangerButton]) {
    expect(button).toContain('whitespace-nowrap')
  }
})
