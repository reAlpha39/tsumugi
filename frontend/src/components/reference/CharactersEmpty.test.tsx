import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { CharactersEmpty } from './CharactersEmpty'

test('offers the VNDB import and a character by hand', async () => {
  const onImport = vi.fn()
  const onAddCharacter = vi.fn()
  render(<CharactersEmpty onImport={onImport} onAddCharacter={onAddCharacter} />)
  expect(screen.getByRole('heading', { name: 'No characters yet' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Import from VNDB' }))
  expect(onImport).toHaveBeenCalledTimes(1)
  expect(onAddCharacter).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Add character' }))
  expect(onAddCharacter).toHaveBeenCalledTimes(1)
})
