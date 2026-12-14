import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { CharacterOut, GlossaryOut } from '../../types'
import { character } from './characterFixtures'
import { CharacterNames } from './CharacterNames'
import { entry } from './entryFixtures'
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

function setup(rows: GlossaryOut[] = entries, list: CharacterOut[] = characters) {
  const onChanged = vi.fn()
  render(<CharacterNames slug="s" character={ichito} entries={rows} characters={list} onChanged={onChanged} />)
  return { onChanged }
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

test('an empty group is left out, and no rows render nothing', () => {
  const { unmount } = render(<CharacterNames slug="s" character={ichito} entries={[entries[0]]} characters={characters} onChanged={() => {}} />)
  expect(screen.queryByRole('group', { name: 'Address' })).not.toBeInTheDocument()
  unmount()
  const { container } = render(<CharacterNames slug="s" character={ichito} entries={[]} characters={characters} onChanged={() => {}} />)
  expect(container).toBeEmptyDOMElement()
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

test('Edit on another row is disabled while one row is being edited', async () => {
  setup()
  await userEvent.click(within(rowOf('一登くん')).getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'English' }), '!')
  for (const source of ['一登', '常坂', 'いっくん']) expect(within(rowOf(source)).getByRole('button', { name: 'Edit' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(within(rowOf('一登')).getByRole('button', { name: 'Edit' })).toBeEnabled()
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

test('Edit opens the glossary editor in place and saves the row', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(entries[2])
  const { onChanged } = setup()
  await userEvent.click(within(rowOf('一登くん')).getByRole('button', { name: 'Edit' }))
  const english = screen.getByRole('textbox', { name: 'English' })
  await userEvent.clear(english)
  await userEvent.type(english, 'Icchi-kun')
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  expect(update).toHaveBeenCalledWith('s', 4, expect.objectContaining({ target_term: 'Icchi-kun', category: 'person' }))
  expect(onChanged).toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: 'Save entry' })).not.toBeInTheDocument()
})

test('Delete asks once, then deletes the row', async () => {
  const remove = vi.spyOn(api, 'deleteGlossaryEntry').mockResolvedValue(undefined)
  setup()
  await userEvent.click(within(rowOf('いっくん')).getByRole('button', { name: 'Delete' }))
  await userEvent.click(within(rowOf('いっくん')).getByRole('button', { name: 'Confirm delete' }))
  expect(remove).toHaveBeenCalledWith('s', 5)
})

test('a refused write shows the server message', async () => {
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(422, { detail: 'A group speaker cannot own a name' }))
  setup()
  await userEvent.selectOptions(within(rowOf('いっくん')).getByRole('combobox', { name: 'Belongs to' }), '2')
  expect(await findToast()).toHaveTextContent('A group speaker cannot own a name')
})

beforeEach(mountToaster)
