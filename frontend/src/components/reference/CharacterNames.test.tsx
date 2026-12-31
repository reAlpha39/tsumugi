import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { CharacterOut, GlossaryOut } from '../../types'
import { character } from './characterFixtures'
import { CharacterNames } from './CharacterNames'
import { entry } from './entryFixtures'
import { deferred } from '../../test/deferred'
import { findToast, mountToaster } from '../../test/toast'

const ichito = character({ id: 1, name_jp: '常坂 一登', name_en: 'Tokisaka Ichito', family_en: 'Tokisaka', given_en: 'Ichito' })
const nino = character({ id: 2, name_jp: '常坂 二乃', name_en: 'Tokisaka Nino', family_en: 'Tokisaka', given_en: 'Nino' })
const anoa = character({ id: 3, name_jp: '愛乃亜', name_en: 'Anoa' })
const group = character({ id: 4, name_jp: '一登・二乃・愛乃亜' })
const characters = [ichito, nino, anoa, group]

const person = (id: number, source: string, target: string, over: Partial<GlossaryOut> = {}) =>
  entry({ id, source_term: source, target_term: target, category: 'person', owner_ids: [1], name_kind: 'name', ...over })
const entries = [
  person(2, '一登', 'Kazuto', { name_part: 'given', mismatch: true }),
  person(3, '常坂', 'Tokisaka', { owner_ids: [1, 2], name_part: 'family' }),
  person(4, '一登くん', 'Ichito-kun', { name_kind: 'address' }),
  person(5, 'いっくん', 'Ikkun', { name_kind: 'nickname', character_id: 1 }),
  person(6, '二乃', 'Nino', { owner_ids: [2], name_part: 'given' }),
]

function setup(rows: GlossaryOut[] = entries, list: CharacterOut[] = characters, shown: CharacterOut = ichito) {
  const onChanged = vi.fn()
  const view = (next: GlossaryOut[]) => <CharacterNames slug="s" character={shown} entries={next} characters={list} onChanged={onChanged} />
  const { container, rerender } = render(view(rows))
  return { onChanged, container, reread: (next: GlossaryOut[]) => rerender(view(next)) }
}
const rowOf = (source: string) => screen.getByText(source).closest('li') as HTMLElement

beforeEach(() => vi.restoreAllMocks())

test('CharacterNames shows Names, Address and Nicknames with shared and mismatch marks', () => {
  setup()
  const names = screen.getByRole('group', { name: 'Names' })
  expect(within(names).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    expect.stringContaining('一登 → Kazuto'), expect.stringContaining('常坂 → Tokisaka'),
  ])
  expect(within(rowOf('常坂')).getByText('Shared')).toBeInTheDocument()
  expect(within(rowOf('一登')).getByText('Mismatch')).toBeInTheDocument()
  expect(within(rowOf('常坂')).queryByText('Mismatch')).not.toBeInTheDocument()
  expect(within(screen.getByRole('group', { name: 'Address' })).getByText('一登くん')).toBeInTheDocument()
  expect(within(screen.getByRole('group', { name: 'Nicknames' })).getByText('いっくん')).toBeInTheDocument()
  expect(screen.queryByText('二乃')).not.toBeInTheDocument()
})

test('an empty group is left out', () => {
  setup([entries[0]])
  expect(screen.queryByRole('group', { name: 'Address' })).not.toBeInTheDocument()
})

test('a character with only a nickname gets no empty Names label', () => {
  setup([entries[3]])
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual(['Nicknames'])
})

test('a character with no rows shows Add name under the Names label', () => {
  setup([])
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual(['Names'])
  expect(screen.getByRole('button', { name: 'Add name' })).toBeInTheDocument()
  expect(screen.queryByRole('group')).not.toBeInTheDocument()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('a group speaker shows no Add name', () => {
  const { container } = setup([], characters, group)
  expect(container).toBeEmptyDOMElement()
})

test('Add name opens the popup, and saving re-reads', async () => {
  const create = vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue(person(9, '常坂', 'Tokisaka'))
  const { onChanged } = setup([])
  await userEvent.click(screen.getByRole('button', { name: 'Add name' }))
  const dialog = within(screen.getByRole('dialog', { name: 'New name for 常坂 一登' }))
  await userEvent.type(dialog.getByLabelText('Japanese'), '常坂')
  await userEvent.type(dialog.getByLabelText('English'), 'Tokisaka')
  await userEvent.click(dialog.getByRole('button', { name: 'Add name' }))
  expect(create).toHaveBeenCalledWith('s', expect.objectContaining({ source_term: '常坂', category: 'person' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(onChanged).toHaveBeenCalledTimes(1)
})

test('Belongs to moves a nickname to another character', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entries[3])
  const { onChanged } = setup()
  const select = within(rowOf('いっくん')).getByRole('combobox', { name: 'Belongs to' })
  expect(select).toHaveValue('1')
  await userEvent.selectOptions(select, '2')
  expect(update).toHaveBeenCalledWith('s', 5, { character_id: 2 })
  expect(onChanged).toHaveBeenCalled()
})

test('Belongs to offers — and picking it unlinks the row', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entries[3])
  setup()
  const select = within(rowOf('いっくん')).getByRole('combobox', { name: 'Belongs to' })
  await userEvent.selectOptions(select, '—')
  expect(update).toHaveBeenCalledWith('s', 5, { character_id: null })
})

test('a shared row starts on — and can be linked', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entries[1])
  setup()
  const select = within(rowOf('常坂')).getByRole('combobox', { name: 'Belongs to' })
  expect(select).toHaveValue('')
  await userEvent.selectOptions(select, '1')
  expect(update).toHaveBeenCalledWith('s', 3, { character_id: 1 })
})

test('New character… creates and links in one call', async () => {
  const create = vi.spyOn(api, 'createCharacterForEntry').mockResolvedValue({ character: character({ id: 9 }), entry: entries[3] })
  const { onChanged } = setup()
  const row = rowOf('いっくん')
  await userEvent.selectOptions(within(row).getByRole('combobox', { name: 'Belongs to' }), 'New character…')
  const japanese = within(row).getByRole('textbox', { name: 'Japanese name' })
  expect(japanese).toHaveValue('いっくん')
  await userEvent.clear(japanese)
  await userEvent.type(japanese, '樹')
  await userEvent.clear(within(row).getByRole('textbox', { name: 'Given name' }))
  await userEvent.type(within(row).getByRole('textbox', { name: 'Given name' }), 'Itsuki')
  await userEvent.click(within(row).getByRole('button', { name: 'Create' }))
  expect(create).toHaveBeenCalledWith('s', 5, expect.objectContaining({ name_jp: '樹', given_en: 'Itsuki', family_en: '', aliases: [] }))
  expect(onChanged).toHaveBeenCalled()
  expect(within(row).queryByRole('textbox', { name: 'Japanese name' })).not.toBeInTheDocument()
})

test('Update the character too writes the given name from the row', async () => {
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(ichito)
  const { onChanged } = setup()
  await userEvent.click(within(rowOf('一登')).getByRole('button', { name: 'Update the character too' }))
  expect(update).toHaveBeenCalledWith('s', 1, { given_en: 'Kazuto' })
  expect(onChanged).toHaveBeenCalled()
})

test('a full-name mismatch offers no character update', () => {
  setup([person(7, '常坂一登', 'Tokisaka Kazuto', { name_part: 'full', mismatch: true })])
  expect(screen.getByText('Mismatch')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Update the character too' })).not.toBeInTheDocument()
})

test('a group speaker is not offered under Belongs to', () => {
  setup()
  const options = within(within(rowOf('いっくん')).getByRole('combobox', { name: 'Belongs to' })).getAllByRole('option').map((o) => o.textContent)
  expect(options).toEqual(['—', '常坂 一登 (Tokisaka Ichito)', '常坂 二乃 (Tokisaka Nino)', '愛乃亜 (Anoa)', 'New character…'])
})

test('Edit opens the popup filled, and saving re-reads', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entries[2])
  const { onChanged } = setup()
  await userEvent.click(within(rowOf('一登くん')).getByRole('button', { name: 'Edit' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Edit 一登くん' }))
  const english = dialog.getByLabelText('English')
  expect(english).toHaveValue('Ichito-kun')
  expect(screen.queryByRole('button', { name: 'Save entry' })).not.toBeInTheDocument()
  await userEvent.clear(english)
  await userEvent.type(english, 'Icchi-kun')
  await userEvent.click(dialog.getByRole('button', { name: 'Save' }))
  expect(update).toHaveBeenCalledWith('s', 4, expect.objectContaining({ target_term: 'Icchi-kun', category: 'person' }))
  expect(onChanged).toHaveBeenCalled()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('the popup stays open when its row leaves the glossary', async () => {
  const { reread } = setup()
  await userEvent.click(within(rowOf('一登くん')).getByRole('button', { name: 'Edit' }))
  const english = () => within(screen.getByRole('dialog', { name: 'Edit 一登くん' })).getByLabelText('English')
  await userEvent.type(english(), '!')
  reread([])
  expect(english()).toHaveValue('Ichito-kun!')
})

test('Delete asks once, then deletes the row', async () => {
  const remove = vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  setup()
  await userEvent.click(within(rowOf('いっくん')).getByRole('button', { name: 'Delete' }))
  await userEvent.click(within(rowOf('いっくん')).getByRole('button', { name: 'Confirm delete' }))
  expect(remove).toHaveBeenCalledWith('s', 5)
  expect(await findToast()).toHaveTextContent('Name deleted.')
})

test('a refused write shows the server message', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(422, { detail: 'A group speaker cannot own a name' }))
  setup()
  await userEvent.selectOptions(within(rowOf('いっくん')).getByRole('combobox', { name: 'Belongs to' }), '2')
  expect(await findToast()).toHaveTextContent('A group speaker cannot own a name')
})

beforeEach(mountToaster)

test('the fields of a new character wait while it is made', async () => {
  const answer = deferred<Awaited<ReturnType<typeof api.createCharacterForEntry>>>()
  vi.spyOn(api, 'createCharacterForEntry').mockReturnValue(answer.promise)
  setup()
  const row = within(rowOf('いっくん'))
  await userEvent.selectOptions(row.getByRole('combobox', { name: 'Belongs to' }), 'New character…')
  await userEvent.click(row.getByRole('button', { name: 'Create' }))
  expect(row.getByRole('textbox', { name: 'Given name' })).toBeDisabled()
  await act(async () => answer.reject(new api.ApiError(409, { detail: 'No.' })))
  expect(row.getByRole('textbox', { name: 'Given name' })).toBeEnabled()
})
