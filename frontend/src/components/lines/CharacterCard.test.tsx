import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { CharacterOut } from '../../types'
import { CharacterCard } from './CharacterCard'

const fullCharacter: CharacterOut = {
  id: 5,
  name_jp: '朝倉音夢',
  name_en: 'Asakura Nemu',
  family_en: 'Asakura',
  given_en: 'Nemu',
  speaker_en: 'Nemu',
  aliases: [],
  gender: 'female',
  notes: '',
  personality_prompt: 'Sweet and gentle younger sister style',
  vndb_char_id: null,
  user_edited_fields: [],
  auto_named: false,
  lines: 100,
}

test('shows name_en as the heading, Name box when speaker_en is set, Gender, Style, and link to settings', () => {
  render(
    <MemoryRouter>
      <CharacterCard slug="s" character={fullCharacter} />
    </MemoryRouter>,
  )

  expect(screen.getByRole('heading', { name: 'Asakura Nemu' })).toBeInTheDocument()
  expect(screen.getByText('Name box')).toBeInTheDocument()
  expect(screen.getByText('Nemu')).toBeInTheDocument()
  expect(screen.getByText('Gender')).toBeInTheDocument()
  expect(screen.getByText('female')).toBeInTheDocument()
  expect(screen.getByText('Style')).toBeInTheDocument()
  expect(screen.getByText('Sweet and gentle younger sister style')).toBeInTheDocument()

  const link = screen.getByRole('link', { name: 'Edit in Settings' })
  expect(link).toHaveAttribute('href', '/p/s/settings/characters')
})

test('falls back to name_jp when name_en is empty, and omits unset fields', () => {
  const minimalCharacter: CharacterOut = {
    ...fullCharacter,
    id: 6,
    name_jp: '天枷美春',
    name_en: '',
    family_en: '',
    given_en: '',
    speaker_en: '',
    gender: '',
    personality_prompt: '',
  }

  render(
    <MemoryRouter>
      <CharacterCard slug="s" character={minimalCharacter} />
    </MemoryRouter>,
  )

  expect(screen.getByRole('heading', { name: '天枷美春' })).toBeInTheDocument()
  expect(screen.queryByText('Name box')).not.toBeInTheDocument()
  expect(screen.queryByText('Gender')).not.toBeInTheDocument()
  expect(screen.queryByText('Style')).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Edit in Settings' })).toHaveAttribute('href', '/p/s/settings/characters')
})
