import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { characterProposal } from '../../../test/factories'
import { CharacterFields } from './CharacterFields'

describe('CharacterFields', () => {
  it('CharacterFields shows what an existing character holds and edits only the style', async () => {
    const item = characterProposal(1, {
      payload: {
        name: 'Menoa',
        is_new: false,
        style: 'Brisk and teasing.',
        held: { name_en: 'Menoa', gender: 'female', notes: 'Student council' },
        line_count: 48,
        sample_line_ids: [1],
      },
    })
    const onChange = vi.fn()

    render(
      <CharacterFields
        item={item}
        edit={{ style: 'Brisk and teasing.' }}
        readOnly={false}
        onChange={onChange}
      />,
    )

    expect(screen.getByText('Held')).toBeInTheDocument()
    expect(screen.getByText('Menoa')).toBeInTheDocument()
    expect(screen.getByText(/female/)).toBeInTheDocument()
    expect(screen.getByText('Student council')).toBeInTheDocument()

    expect(screen.queryByLabelText('English name')).toBeNull()

    const styleInput = screen.getByLabelText('Speaking style')
    expect(styleInput).toHaveValue('Brisk and teasing.')
    expect(screen.getByText('The draft prompt uses the first 300 characters.').parentElement).toHaveClass('flex-col')

    await userEvent.type(styleInput, '!')
    expect(onChange).toHaveBeenCalledTimes(1)
    expect(onChange).toHaveBeenCalledWith({ style: 'Brisk and teasing.!' })
    expect(onChange.mock.calls.some(([patch]) => 'name' in patch)).toBe(false)
  })

  it('CharacterFields asks for an English name when the speaker has no character', async () => {
    const item = characterProposal(2, {
      payload: {
        name: 'Girl A',
        is_new: true,
        style: 'Shy.',
        held: { name_en: '', gender: '', notes: '' },
        line_count: 5,
        sample_line_ids: [2],
      },
    })
    const onChange = vi.fn()

    render(
      <CharacterFields
        item={item}
        edit={{ name: 'Girl A', style: 'Shy.' }}
        readOnly={false}
        onChange={onChange}
      />,
    )

    expect(screen.queryByText('Held')).toBeNull()

    const nameInput = screen.getByLabelText('English name')
    expect(nameInput).toHaveValue('Girl A')

    await userEvent.type(nameInput, '!')
    expect(onChange).toHaveBeenLastCalledWith({ name: 'Girl A!' })

    const styleInput = screen.getByLabelText('Speaking style')
    await userEvent.type(styleInput, '!')
    expect(onChange).toHaveBeenLastCalledWith({ style: 'Shy.!' })
    expect(onChange).toHaveBeenCalledTimes(2)
  })
})
