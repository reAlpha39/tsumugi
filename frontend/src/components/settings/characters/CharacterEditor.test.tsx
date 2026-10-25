import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, test, vi } from 'vitest'
import * as api from '../../../services/api'
import { ApiError } from '../../../services/api'
import type { CharacterOut } from '../../../types'
import { CharacterEditor } from './CharacterEditor'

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
  lines: 3,
}

describe('CharacterEditor', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  test('shows Japanese name heading and subtitle, or New character with Not saved yet and no Delete', () => {
    const { rerender } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    expect(screen.getByRole('heading', { level: 2, name: '杉並' })).toBeInTheDocument()
    expect(screen.getByText('Sugi Nami, 12 lines, VNDB c1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()

    // Without VNDB id and empty name_en
    rerender(
      <CharacterEditor
        slug="s"
        character={nemu}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('heading', { level: 2, name: '朝倉ねむ' })).toBeInTheDocument()
    expect(screen.getByText('No English name yet, 3 lines')).toBeInTheDocument()

    // New character (character={null})
    rerender(
      <CharacterEditor
        slug="s"
        character={null}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('heading', { level: 2, name: 'New character' })).toBeInTheDocument()
    expect(screen.getByText('Not saved yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument()
  })

  test('labels, values, and exact hints are rendered', () => {
    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
    expect(screen.getByLabelText('Speaker name')).toHaveValue('Sugi')
    expect(screen.getByLabelText('Family name')).toHaveValue('Sugi')
    expect(screen.getByLabelText('Given name')).toHaveValue('Nami')
    expect(screen.getByLabelText('Gender')).toHaveValue('male')
    expect(screen.getByLabelText('Aliases')).toHaveValue('')
    expect(screen.getByText('杉並くん')).toBeInTheDocument()
    expect(screen.getByLabelText('Notes')).toHaveValue('Class clown')
    expect(screen.getByLabelText('Speaking style')).toHaveValue('Teasing')

    expect(screen.getByText("Shown in the game's name box. Empty uses the given name.")).toBeInTheDocument()
    expect(screen.getByText('Family and given name make the full English name, family first, that the prompt uses.')).toBeInTheDocument()
  })

  test('Named automatically shows only when character.auto_named is true and follows prop', () => {
    const { rerender } = render(
      <CharacterEditor
        slug="s"
        character={{ ...suginami, auto_named: true }}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    expect(screen.getByText('Named automatically')).toBeInTheDocument()

    rerender(
      <CharacterEditor
        slug="s"
        character={{ ...suginami, auto_named: false }}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    expect(screen.queryByText('Named automatically')).not.toBeInTheDocument()
  })

  test('saving sends all eight fields and no name_en, calls onSaved with answer and false, and shows Saved status', async () => {
    const user = userEvent.setup()
    const savedResponse: CharacterOut = {
      ...suginami,
      given_en: 'Namitaro',
      name_en: 'Sugi Namitaro',
    }
    const updateSpy = vi.spyOn(api, 'updateCharacter').mockResolvedValue(savedResponse)
    const onSaved = vi.fn()

    const { rerender } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={onSaved}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const givenInput = screen.getByLabelText('Given name')
    await user.clear(givenInput)
    await user.type(givenInput, 'Namitaro')

    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith('s', 1, {
        name_jp: '杉並',
        family_en: 'Sugi',
        given_en: 'Namitaro',
        speaker_en: 'Sugi',
        aliases: ['杉並くん'],
        gender: 'male',
        notes: 'Class clown',
        personality_prompt: 'Teasing',
      })
    })

    expect(await screen.findByRole('status')).toHaveTextContent('Saved')
    expect(onSaved).toHaveBeenCalledWith(savedResponse, false)

    // Re-rendering with the saved character prop
    rerender(
      <CharacterEditor
        slug="s"
        character={savedResponse}
        unsavedBar={null}
        onSaved={onSaved}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(screen.getByLabelText('Given name')).toHaveValue('Namitaro')
  })

  test('aliases chip interactions and comma/Enter handling', async () => {
    const user = userEvent.setup()

    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const aliasInput = screen.getByLabelText('Aliases')

    // Typing 'ねむちゃん,' commits chip and empties box
    await user.type(aliasInput, 'ねむちゃん,')
    expect(screen.getByText('ねむちゃん')).toBeInTheDocument()
    expect(aliasInput).toHaveValue('')

    // Enter commits text
    await user.type(aliasInput, 'スギ{Enter}')
    expect(screen.getByText('スギ')).toBeInTheDocument()
    expect(aliasInput).toHaveValue('')

    // Pasting 'a,b,c' adds a and b as chips and leaves c in input
    await user.paste('a,b,c')
    expect(screen.getByText('a')).toBeInTheDocument()
    expect(screen.getByText('b')).toBeInTheDocument()
    expect(aliasInput).toHaveValue('c')

    // Duplicate adds nothing
    await user.type(aliasInput, '{Control>}a{/Control}{Backspace}a{Enter}')
    expect(screen.getAllByText('a')).toHaveLength(1)

    // Remove chip button
    const removeBtn = screen.getByRole('button', { name: 'Remove alias 杉並くん' })
    await user.click(removeBtn)
    expect(screen.queryByText('杉並くん')).not.toBeInTheDocument()
  })

  test('Review Focus 1: uncommitted alias input is included when Save is clicked', async () => {
    const user = userEvent.setup()
    const updateSpy = vi.spyOn(api, 'updateCharacter').mockResolvedValue(suginami)

    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const aliasInput = screen.getByLabelText('Aliases')
    await user.type(aliasInput, 'ねむ先輩')
    // Click Save directly without pressing Enter or comma
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        's',
        1,
        expect.objectContaining({
          aliases: ['杉並くん', 'ねむ先輩'],
        }),
      )
    })
  })

  test('Review Focus 5: unrecognized gender word preserved and selectable', async () => {
    const user = userEvent.setup()
    const futanariChar: CharacterOut = { ...suginami, gender: 'futanari' }
    const updateSpy = vi.spyOn(api, 'updateCharacter').mockResolvedValue(futanariChar)

    render(
      <CharacterEditor
        slug="s"
        character={futanariChar}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const select = screen.getByLabelText('Gender')
    expect(select).toHaveValue('futanari')
    expect(screen.getByRole('option', { name: 'futanari' })).toBeInTheDocument()

    // Save sends futanari unchanged
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        's',
        1,
        expect.objectContaining({ gender: 'futanari' }),
      )
    })

    // Choosing female sends female
    await user.selectOptions(select, 'female')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        's',
        1,
        expect.objectContaining({ gender: 'female' }),
      )
    })

    // Choosing Not set sends ''
    await user.selectOptions(select, '')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        's',
        1,
        expect.objectContaining({ gender: '' }),
      )
    })
  })

  test('new character saves with createCharacter and calls onSaved(saved, true)', async () => {
    const user = userEvent.setup()
    const createdChar: CharacterOut = {
      ...nemu,
      id: 99,
      name_jp: '新キャラ',
    }
    const createSpy = vi.spyOn(api, 'createCharacter').mockResolvedValue(createdChar)
    const onSaved = vi.fn()

    render(
      <CharacterEditor
        slug="s"
        character={null}
        unsavedBar={null}
        onSaved={onSaved}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    await user.type(screen.getByLabelText('Japanese name'), '新キャラ')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        's',
        expect.objectContaining({
          name_jp: '新キャラ',
        }),
      )
    })
    expect(onSaved).toHaveBeenCalledWith(createdChar, true)
  })

  test('refused save shows alert and keeps typed values', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'updateCharacter').mockRejectedValue(
      new ApiError(409, { detail: '"杉並" is already held by ねむ' }),
    )
    const onSaved = vi.fn()

    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={onSaved}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const notesInput = screen.getByLabelText('Notes')
    await user.clear(notesInput)
    await user.type(notesInput, 'Edited notes')

    await user.click(screen.getByRole('button', { name: 'Save' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('"杉並" is already held by ねむ')
    expect(screen.getByLabelText('Notes')).toHaveValue('Edited notes')
    expect(onSaved).not.toHaveBeenCalled()
  })

  test('Delete calls deleteCharacter then onDeleted(id)', async () => {
    const user = userEvent.setup()
    const deleteSpy = vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
    const onDeleted = vi.fn()

    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={onDeleted}
        onDirtyChange={vi.fn()}
      />,
    )

    await user.click(screen.getByRole('button', { name: 'Delete' }))
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('s', 1)
    })
    expect(onDeleted).toHaveBeenCalledWith(1)
  })

  test('Delete refusal shows alert and keeps editor', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'deleteCharacter').mockRejectedValue(
      new ApiError(404, { detail: 'character not found' }),
    )
    const onDeleted = vi.fn()

    render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={onDeleted}
        onDirtyChange={vi.fn()}
      />,
    )

    await user.click(screen.getByRole('button', { name: 'Delete' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('character not found')
    expect(onDeleted).not.toHaveBeenCalled()
    expect(screen.getByRole('heading', { level: 2, name: '杉並' })).toBeInTheDocument()
  })

  test('onDirtyChange tracks dirty state and resets on unmount', async () => {
    const user = userEvent.setup()
    const onDirtyChange = vi.fn()

    const { unmount } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={onDirtyChange}
      />,
    )

    expect(onDirtyChange).toHaveBeenLastCalledWith(false)

    const familyInput = screen.getByLabelText('Family name')
    await user.type(familyInput, 'X')
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)

    await user.type(familyInput, '{Backspace}')
    expect(onDirtyChange).toHaveBeenLastCalledWith(false)

    await user.type(familyInput, 'Y')
    expect(onDirtyChange).toHaveBeenLastCalledWith(true)

    unmount()
    expect(onDirtyChange).toHaveBeenLastCalledWith(false)
  })

  test('Review Focus 2: rerender with new character updates untouched fields while keeping user edits', async () => {
    const user = userEvent.setup()

    const { rerender } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    // Touch given name
    const givenInput = screen.getByLabelText('Given name')
    await user.type(givenInput, '-edited')

    // Simulate server push where family name changed to 'Tanaka' and given name to 'Ichiro'
    const updatedServerChar: CharacterOut = {
      ...suginami,
      family_en: 'Tanaka',
      given_en: 'Ichiro',
    }

    rerender(
      <CharacterEditor
        slug="s"
        character={updatedServerChar}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    // Touched given name stays 'Nami-edited'
    expect(screen.getByLabelText('Given name')).toHaveValue('Nami-edited')
    // Untouched family name follows server 'Tanaka'
    expect(screen.getByLabelText('Family name')).toHaveValue('Tanaka')
  })

  test('unsavedBar shows prompt with Discard button', async () => {
    const user = userEvent.setup()
    const onDiscard = vi.fn()

    const { rerender } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={{ onDiscard }}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
    const discardBtn = screen.getByRole('button', { name: 'Discard' })
    await user.click(discardBtn)
    expect(onDiscard).toHaveBeenCalledTimes(1)

    rerender(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )
    expect(screen.queryByText('Unsaved changes. Save or discard.')).not.toBeInTheDocument()
  })

  test('layout classes: @container, grid-cols-1, @min-[560px]:grid-cols-2, and span', () => {
    const { container } = render(
      <CharacterEditor
        slug="s"
        character={suginami}
        unsavedBar={null}
        onSaved={vi.fn()}
        onDeleted={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    )

    const card = screen.getByRole('region', { name: 'Character editor' })
    expect(card.className).toContain('@container')

    const grid = container.querySelector('.grid')
    expect(grid?.className).toContain('grid-cols-1')
    expect(grid?.className).toContain('@min-[560px]:grid-cols-2')

    const notesCol = screen.getByLabelText('Notes').closest('.col-span-full, .\\@min-\\[560px\\]\\:col-span-2')
    expect(notesCol).not.toBeNull()

    const styleCol = screen.getByLabelText('Speaking style').closest('.col-span-full, .\\@min-\\[560px\\]\\:col-span-2')
    expect(styleCol).not.toBeNull()
  })
})
