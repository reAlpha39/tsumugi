import { waitFor } from '@testing-library/react'
import { expect } from 'vitest'

/** A Reference page shows its frame at once; this waits until its data stands in it. */
export const loaded = (): Promise<void> =>
  waitFor(() => expect(document.querySelector('[aria-busy="true"]')).toBeNull())
