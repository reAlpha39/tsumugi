import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi, beforeEach } from 'vitest'
import type { CharacterBody, RowUpdate } from '../../types'
import { character } from './characterFixtures'
import { CharacterForm, type CharacterFormProps } from './CharacterForm'
import { deferred } from '../../test/deferred'
import { findToast, mountToaster } from '../../test/toast'

const blank: CharacterBody = {
  name_jp: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '',
}

function props(over: Partial<CharacterFormProps> = {}): CharacterFormProps {
  return {
    mode: 'edit', initial: { ...blank, name_jp: '朝倉' }, busy: false,
    onSave: vi.fn(), onCancel: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
}

function setup(over: Partial<CharacterFormProps> = {}) {
  const p = props(over)
  return { p, ...render(<CharacterForm {...p} />) }
}

const heading = () => screen.getByRole('heading', { level: 2 })

test('the heading pair follows the Japanese, Family and Given fields', async () => {
  setup()
  expect(within(heading()).getByText('朝倉')).toBeInTheDocument()
  expect(within(heading()).getByText('none')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Family name'), ' Asakura ')
  await userEvent.type(screen.getByLabelText('Given name'), 'Ria')
  expect(within(heading()).getByText('Asakura Ria')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Family name'))
  await userEvent.clear(screen.getByLabelText('Given name'))
  expect(within(heading()).getByText('none')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Japanese name'))
  await userEvent.type(screen.getByLabelText('Japanese name'), '莉亜')
  expect(within(heading()).getByText('莉亜')).toBeInTheDocument()
})

test('the Name box placeholder is the given name, else the joined English', async () => {
  setup()
  expect(screen.getByLabelText('Name box')).toHaveAttribute('placeholder', '')
  await userEvent.type(screen.getByLabelText('Family name'), 'Asakura')
  expect(screen.getByLabelText('Name box')).toHaveAttribute('placeholder', 'Asakura')
  await userEvent.type(screen.getByLabelText('Given name'), 'Ria')
  expect(screen.getByLabelText('Name box')).toHaveAttribute('placeholder', 'Ria')
})

test('the save button reads Save, Accept or Add character by mode, and is disabled while the Japanese name is blank', async () => {
  const { rerender, p } = setup({ mode: 'edit' })
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  rerender(<CharacterForm key="a" {...p} mode="accept" />)
  expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled()
  rerender(<CharacterForm key="n" {...p} mode="new" initial={blank} />)
  const add = screen.getByRole('button', { name: 'Add character' })
  expect(add).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Japanese name'), '  ')
  expect(add).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Japanese name'), 'ア')
  expect(add).toBeEnabled()
})

test('the save button is disabled while busy', () => {
  setup({ busy: true })
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
})

test('gender options are Not set, male, female, non-binary, ambiguous, both, none', () => {
  setup()
  const options = within(screen.getByLabelText('Gender')).getAllByRole('option').map((o) => [o.textContent, (o as HTMLOptionElement).value])
  expect(options).toEqual([
    ['Not set', ''], ['male', 'male'], ['female', 'female'], ['non-binary', 'non-binary'],
    ['ambiguous', 'ambiguous'], ['both', 'both'], ['none', 'none'],
  ])
})

test('the fields appear in order, with Speaking style and Notes last', () => {
  setup()
  const labels = ['Japanese name', 'Family name', 'Given name', 'Name box', 'Gender', 'Add a speaker tag', 'Speaking style', 'Notes']
  const els = labels.map((l) => screen.getByLabelText(l))
  for (let i = 1; i < els.length; i++) {
    expect(els[i - 1].compareDocumentPosition(els[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  }
})

test('the Japanese name is a fixed first tag chip; Enter in "Add a speaker tag" adds an alias without submitting; × removes it', async () => {
  const { p } = setup()
  expect(screen.queryByRole('button', { name: 'Remove 朝倉' })).toBeNull()
  const input = screen.getByLabelText('Add a speaker tag')
  expect(input).toHaveAttribute('placeholder', 'Add a tag')
  await userEvent.type(input, 'Ria{Enter}')
  expect(p.onSave).not.toHaveBeenCalled()
  expect(input).toHaveValue('')
  const chips = screen.getAllByTestId('tag-chip')
  expect(chips.map((c) => c.textContent)).toEqual(['朝倉', 'Ria×'])
  expect(chips[0]).toHaveClass('font-mono')
  await userEvent.click(screen.getByRole('button', { name: 'Remove Ria' }))
  expect(screen.getAllByTestId('tag-chip')).toHaveLength(1)
})

test('a duplicate or the Japanese name is not added as an alias', async () => {
  setup()
  const input = screen.getByLabelText('Add a speaker tag')
  await userEvent.type(input, 'Ria{Enter}')
  await userEvent.type(input, 'ria{Enter}')
  await userEvent.type(input, ' 朝倉 {Enter}')
  expect(screen.getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['朝倉', 'Ria×'])
})

test('an initial alias equal to the Japanese name shows once and is not sent; after renaming it shows as a removable alias and is sent', async () => {
  const { p } = setup({ initial: { ...blank, name_jp: '朝倉', aliases: ['朝倉', 'Ria'] } })
  expect(screen.getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['朝倉', 'Ria×'])
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(p.onSave).toHaveBeenLastCalledWith(expect.objectContaining({ aliases: ['Ria'] }))
  await userEvent.type(screen.getByLabelText('Japanese name'), 'X')
  expect(screen.getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['朝倉X', '朝倉×', 'Ria×'])
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(p.onSave).toHaveBeenLastCalledWith(expect.objectContaining({ name_jp: '朝倉X', aliases: ['朝倉', 'Ria'] }))
})

test('onSave gets the body with a pending tag committed', async () => {
  const { p } = setup()
  await userEvent.type(screen.getByLabelText('Given name'), 'Ria')
  await userEvent.type(screen.getByLabelText('Add a speaker tag'), 'pending')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(p.onSave).toHaveBeenCalledWith({
    name_jp: '朝倉', family_en: '', given_en: 'Ria', speaker_en: '', aliases: ['pending'], gender: '', notes: '', personality_prompt: '',
  })
})

test('Cancel calls onCancel', async () => {
  const { p } = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(p.onCancel).toHaveBeenCalled()
})

test('the tag-of row adds the tag to the chosen character; Add tag is disabled until one is chosen', async () => {
  const onAddTag = vi.fn()
  const characters = [character({ id: 4, name_jp: '朝倉', name_en: 'Asakura' }), character({ id: 9, name_jp: '莉亜', name_en: '' })]
  setup({ mode: 'new', initial: { ...blank, aliases: ['ゆめ'] }, tagOf: { tag: 'ゆめ', characters, onAddTag } })
  const add = screen.getByRole('button', { name: 'Add tag' })
  expect(add).toBeDisabled()
  const select = screen.getByLabelText('Choose a character')
  expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['', '朝倉 Asakura', '莉亜'])
  await userEvent.selectOptions(select, '4')
  expect(add).toBeEnabled()
  await userEvent.click(add)
  expect(onAddTag).toHaveBeenCalledWith(4)
})

test('there is no tag-of row without tagOf', () => {
  setup()
  expect(screen.queryByLabelText('Choose a character')).toBeNull()
})

test('editing reports dirty; a parent re-render with the same initial keeps the typed text', async () => {
  const initial = { ...blank, name_jp: '朝倉' }
  const { p, rerender } = setup({ initial })
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(false)
  await userEvent.type(screen.getByLabelText('Notes'), 'typed')
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(true)
  rerender(<CharacterForm {...p} initial={{ ...initial, aliases: [] }} />)
  expect(screen.getByLabelText('Notes')).toHaveValue('typed')
  expect(p.onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('Enter that confirms an IME composition adds no tag', async () => {
  setup()
  const input = screen.getByLabelText('Add a speaker tag')
  await userEvent.type(input, 'ゆ')
  fireEvent.keyDown(input, { key: 'Enter', isComposing: true })
  expect(screen.getAllByTestId('tag-chip')).toHaveLength(1)
  expect(input).toHaveValue('ゆ')
  fireEvent.keyDown(input, { key: 'Enter' })
  expect(screen.getAllByTestId('tag-chip')).toHaveLength(2)
})

test('alias chips carry lang ja', () => {
  setup({ initial: { ...blank, name_jp: '朝倉', aliases: ['ゆめ'] } })
  expect(screen.getAllByTestId('tag-chip')[1]).toHaveAttribute('lang', 'ja')
})


const update = (entry_id: number, source_term: string, old: string, next: string, over: Partial<RowUpdate> = {}): RowUpdate =>
  ({ entry_id, source_term, old, new: next, owners: 1, ticked: true, ...over })
const named = { ...blank, name_jp: '常坂 一登', family_en: 'Tokisaka', given_en: 'Kazuto' }

test('changing the given name shows the update list with nicknames left out', async () => {
  const rowUpdates = vi.fn().mockResolvedValue([update(5, '一登', 'Kazuto', 'Ichito'), update(6, '一登くん', 'Kazuto-kun', 'Ichito-kun')])
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.clear(screen.getByLabelText('Given name'))
  await userEvent.type(screen.getByLabelText('Given name'), 'Ichito')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(rowUpdates).toHaveBeenCalledWith('Tokisaka', 'Ichito')
  expect(p.onSave).not.toHaveBeenCalled()
  expect(await screen.findByText('Also update these names')).toBeInTheDocument()
  const boxes = screen.getAllByRole('checkbox')
  expect(boxes).toHaveLength(2)
  expect(boxes.every((b) => (b as HTMLInputElement).checked)).toBe(true)
  expect(screen.getByText(/Kazuto-kun → Ichito-kun/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(p.onSave).toHaveBeenCalledWith(expect.objectContaining({ given_en: 'Ichito' }), [5, 6])
})

test('an unticked shared surname is not sent', async () => {
  const rowUpdates = vi.fn().mockResolvedValue([update(5, '常坂', 'Tokisaka', 'Tokizaka', { owners: 2, ticked: false }), update(7, '常坂さん', 'Tokisaka-san', 'Tokizaka-san')])
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.clear(screen.getByLabelText('Family name'))
  await userEvent.type(screen.getByLabelText('Family name'), 'Tokizaka')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await screen.findByText('Also update these names')
  expect(screen.getByText('used by 2 characters')).toBeInTheDocument()
  const [shared, own] = screen.getAllByRole('checkbox') as HTMLInputElement[]
  expect(shared.checked).toBe(false)
  expect(own.checked).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(p.onSave).toHaveBeenCalledWith(expect.objectContaining({ family_en: 'Tokizaka' }), [7])
})

test('a rename with nothing to update saves at once', async () => {
  const rowUpdates = vi.fn().mockResolvedValue([])
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.type(screen.getByLabelText('Given name'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(p.onSave).toHaveBeenCalledTimes(1))
  expect(p.onSave).toHaveBeenCalledWith(expect.objectContaining({ given_en: 'Kazutox' }))
  expect(screen.queryByText('Also update these names')).toBeNull()
})

test('a speaking-style edit does not ask for a preview', async () => {
  const rowUpdates = vi.fn()
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.type(screen.getByLabelText('Speaking style'), 'dry')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(rowUpdates).not.toHaveBeenCalled()
  expect(p.onSave).toHaveBeenCalledTimes(1)
})

test('Cancel on the update list returns to the form with the draft kept', async () => {
  const rowUpdates = vi.fn().mockResolvedValue([update(5, '一登', 'Kazuto', 'Ichito')])
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.clear(screen.getByLabelText('Given name'))
  await userEvent.type(screen.getByLabelText('Given name'), 'Ichito')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await screen.findByText('Also update these names')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(p.onCancel).not.toHaveBeenCalled()
  expect(screen.queryByText('Also update these names')).toBeNull()
  expect(screen.getByLabelText('Given name')).toHaveValue('Ichito')
})

test('a failed preview shows its message and saves nothing', async () => {
  const rowUpdates = vi.fn().mockRejectedValue(new Error('boom'))
  const { p } = setup({ initial: named, rowUpdates })
  await userEvent.type(screen.getByLabelText('Given name'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await findToast()).toHaveTextContent('Could not reach the server.')
  expect(p.onSave).not.toHaveBeenCalled()
})

beforeEach(mountToaster)

test('the fields wait while the names to update are read, so nothing typed then is left out of the save', async () => {
  const preview = deferred<RowUpdate[]>()
  const { p } = setup({ initial: named, rowUpdates: () => preview.promise })
  await userEvent.type(screen.getByLabelText('Given name'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByLabelText('Notes')).toBeDisabled()
  await act(async () => preview.resolve([]))
  expect(p.onSave).toHaveBeenCalledOnce()
  expect(screen.getByLabelText('Notes')).toBeEnabled()
})
