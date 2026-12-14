import '@testing-library/jest-dom/vitest'
import { afterEach, vi } from 'vitest'
import { clearToasts } from '../components/common/toast'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearToasts()
})
