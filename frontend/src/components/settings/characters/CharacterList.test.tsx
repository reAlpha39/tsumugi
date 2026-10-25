import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { CharacterOut } from '../../../types'
import { CharacterList } from './CharacterList'

const suginami: CharacterOut = {
  id: 1,
  name_jp: '杉並',
  name_en: 'Sugi Nami',
  family_en: 'Sugi',
  given_en: 'Nami',
  speaker_en: 'Sugi',
  aliases: ['杉並くん'],
  gender: 'male',
  notes: 'Class clown',
  personality_prompt: 'Teasing',
  vndb_char_id: 'c1',
  user_edited_fields: [],
  auto_named: false,
  lines: 12,
}

const nemu: CharacterOut = {
  id: 2,
  name_jp: '朝倉ねむ',
  name_en: 'Asakura Nemu',
  family_en: 'Asakura',
  given_en: 'Nemu',
  speaker_en: 'Nemu',
  aliases: ['ねむ'],
  gender: 'female',
  notes: 'Adopted sister',
  personality_prompt: 'Gentle',
  vndb_char_id: 'c2',
  user_edited_fields: [],
  auto_named: false,
  lines: 404,
}

const nameless: CharacterOut = {
  id: 3,
  name_jp: '名無し',
  name_en: '',
  family_en: '',
  given_en: '',
  speaker_en: '',
  aliases: [],
  gender: '',
  notes: '',
  personality_prompt: '',
  vndb_char_id: null,
  user_edited_fields: [],
  auto_named: false,
  lines: 1,
}

const zeroLines: CharacterOut = {
  id: 4,
  name_jp: 'ことり',
  name_en: 'Kotori Shirakawa',
  family_en: 'Shirakawa',
  given_en: 'Kotori',
  speaker_en: 'Kotori',
  aliases: [],
  gender: 'female',
  notes: 'Idol',
  personality_prompt: 'Cheerful',
  vndb_char_id: 'c4',
  user_edited_fields: [],
  auto_named: false,
  lines: 0,
}

describe('CharacterList', () => {
  test('renders characters region, New character button, search input, count, and Most lines first', async () => {
    const user = userEvent.setup()
    const onNew = vi.fn()
    const onQuery = vi.fn()

    render(
      <CharacterList
        characters={[suginami, nemu]}
        selectedId={1}
        query=""
        onQuery={onQuery}
        onSelect={vi.fn()}
        onNew={onNew}
      />,
    )

    expect(screen.getByRole('region', { name: 'Characters' })).toBeInTheDocument()
    expect(screen.getByText('Most lines first')).toBeInTheDocument()
    expect(screen.getByText('2 characters')).toBeInTheDocument()

    const newBtn = screen.getByRole('button', { name: /new character/i })
    await user.click(newBtn)
    expect(onNew).toHaveBeenCalledTimes(1)

    const searchInput = screen.getByPlaceholderText('Find a character')
    await user.type(searchInput, 'a')
    expect(onQuery).toHaveBeenCalled()
  })

  test('shows groups In this game and No lines in this game only when they have rows', () => {
    const { rerender } = render(
      <CharacterList
        characters={[suginami]}
        selectedId={null}
        query=""
        onQuery={vi.fn()}
        onSelect={vi.fn()}
        onNew={vi.fn()}
      />,
    )

    expect(screen.getByRole('heading', { level: 3, name: 'In this game' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 3, name: 'No lines in this game' })).not.toBeInTheDocument()

    rerender(
      <CharacterList
        characters={[zeroLines]}
        selectedId={null}
        query=""
        onQuery={vi.fn()}
        onSelect={vi.fn()}
        onNew={vi.fn()}
      />,
    )

    expect(screen.queryByRole('heading', { level: 3, name: 'In this game' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: 'No lines in this game' })).toBeInTheDocument()
  })

  test('each row shows English name, Japanese name under it, line count, and selected has aria-current="true"', async () => {
    const user = userEvent.setup()
    const onSelect = vi.fn()

    render(
      <CharacterList
        characters={[nemu, zeroLines, nameless]}
        selectedId={2}
        query=""
        onQuery={vi.fn()}
        onSelect={onSelect}
      />,
    )

    // Row 2 (nemu) is selected
    const nemuRow = screen.getByRole('button', { name: /Asakura Nemu/i })
    expect(nemuRow).toHaveAttribute('aria-current', 'true')
    expect(nemuRow).toHaveTextContent('Asakura Nemu')
    expect(nemuRow).toHaveTextContent('朝倉ねむ')
    expect(nemuRow).toHaveTextContent('404 lines')

    // Row 4 (zeroLines) has 0 lines
    const zeroRow = screen.getByRole('button', { name: /Kotori Shirakawa/i })
    expect(zeroRow).not.toHaveAttribute('aria-current')
    expect(zeroRow).toHaveTextContent('Kotori Shirakawa')
    expect(zeroRow).toHaveTextContent('ことり')
    expect(zeroRow).toHaveTextContent('0')

    // Row 3 (nameless) has empty name_en, shows Japanese name once, and 1 line
    const namelessRow = screen.getByRole('button', { name: /名無し/i })
    expect(namelessRow).toHaveTextContent('名無し')
    expect(namelessRow).toHaveTextContent('1 line')
    // Ensure "名無し" appears once, not duplicated
    const matches = namelessRow.textContent?.match(/名無し/g)
    expect(matches?.length).toBe(1)

    // Clicking calls onSelect
    await user.click(zeroRow)
    expect(onSelect).toHaveBeenCalledWith(4)
  })

  test('count follows filter (1 character)', () => {
    render(
      <CharacterList
        characters={[suginami, nemu]}
        selectedId={null}
        query="Asakura"
        onQuery={vi.fn()}
        onSelect={vi.fn()}
        onNew={vi.fn()}
      />,
    )
    expect(screen.getByText('1 character')).toBeInTheDocument()
  })

  test('query with no match shows No characters match.', () => {
    render(
      <CharacterList
        characters={[suginami]}
        selectedId={null}
        query="notfound"
        onQuery={vi.fn()}
        onSelect={vi.fn()}
        onNew={vi.fn()}
      />,
    )
    expect(screen.getByText('No characters match.')).toBeInTheDocument()
  })

  test('no characters at all shows No characters yet.', () => {
    render(
      <CharacterList
        characters={[]}
        selectedId={null}
        query=""
        onQuery={vi.fn()}
        onSelect={vi.fn()}
        onNew={vi.fn()}
      />,
    )
    expect(screen.getByText('No characters yet.')).toBeInTheDocument()
  })
})
