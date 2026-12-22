import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { LinesPage } from '../../types'
import { character, characterProposal } from './characterFixtures'
import { CharacterDetail } from './CharacterDetail'
import { entry } from './entryFixtures'

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
})

function show(over: Partial<Parameters<typeof CharacterDetail>[0]> = {}) {
  const props = {
    slug: 's', character: character({ id: 4, name_jp: '莉亜', name_en: 'Ria Asakura', family_en: 'Asakura', given_en: 'Ria', aliases: ['店長'], gender: 'female', lines: 1020, vndb_char_id: 'c4521', personality_prompt: 'Calm.', notes: 'Owner.' }),
    style: null, focusStyle: false, noItem: false, busy: false,
    onAcceptStyle: vi.fn(), onRejectStyle: vi.fn(), onRestoreStyle: vi.fn(), onEdit: vi.fn(), onDelete: vi.fn(), onDirtyChange: vi.fn(),
    entries: [], characters: [], onNamesChanged: vi.fn(), ...over,
  }
  render(<MemoryRouter><CharacterDetail {...props} /></MemoryRouter>)
  return props
}

const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling as HTMLElement

test('the facts strip lists Family name, Given name, Name box, Gender, Speaker tags, Lines, VNDB in order, with none for empty', () => {
  show({ character: character({ id: 5, name_jp: '健', name_en: '', aliases: [] }) })
  const labels = [...document.querySelectorAll('dl dt')].map((d) => d.textContent)
  expect(labels).toEqual(['Japanese', 'English', 'Family name', 'Given name', 'Name box', 'Gender', 'Speaker tags', 'Lines', 'VNDB'])
  for (const l of ['Family name', 'Given name', 'Name box', 'Gender', 'VNDB']) expect(fact(l)).toHaveTextContent('none')
  expect(fact('Lines')).toHaveTextContent('0 lines')
  expect(within(fact('Speaker tags')).getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['健'])
})

test('with facts present, tags list the name first then the aliases and Lines groups digits', () => {
  show()
  expect(within(fact('Speaker tags')).getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['莉亜', '店長'])
  expect(fact('Lines')).toHaveTextContent('1,020 lines')
  expect(fact('Family name')).toHaveTextContent('Asakura')
  expect(fact('Gender')).toHaveTextContent('female')
})

test('an alias equal to the Japanese name shows once', () => {
  show({ character: character({ id: 4, name_jp: '莉亜', aliases: ['莉亜 ', '店長', '店長'] }) })
  expect(within(fact('Speaker tags')).getAllByTestId('tag-chip').map((c) => c.textContent)).toEqual(['莉亜', '店長'])
})

test('Name box falls back to the given name, then the English name', () => {
  show({ character: character({ id: 4, name_jp: '莉亜', name_en: 'Ria', given_en: 'Ria', speaker_en: '' }) })
  expect(fact('Name box')).toHaveTextContent('Ria')
})

test('the VNDB fact links to https://vndb.org/c4521', () => {
  show()
  expect(screen.getByRole('link', { name: 'c4521' })).toHaveAttribute('href', 'https://vndb.org/c4521')
})

test('Notes is left out when empty', () => {
  show({ character: character({ id: 4, name_jp: '莉亜', notes: '' }) })
  expect(screen.queryByText('Notes')).not.toBeInTheDocument()
})

test('Notes shows when set', () => {
  show()
  expect(screen.getByText('Notes')).toBeInTheDocument()
  expect(screen.getByText('Owner.')).toBeInTheDocument()
})

test('Speaking style reads none when empty', () => {
  show({ character: character({ id: 4, name_jp: '莉亜', personality_prompt: '' }) })
  const section = screen.getByText('Speaking style').parentElement as HTMLElement
  expect(within(section).getByText('none')).toBeInTheDocument()
})

test('a waiting style change shows below the style, and a style of the character shows above it', () => {
  show({ style: characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.' }) })
  expect(screen.getByText('Calm.')).toBeInTheDocument()
  expect(screen.getByText('Warmer.').closest('ins')).not.toBeNull()
})

test('Edit and Delete call back, Delete asking first', async () => {
  const p = show()
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(p.onEdit).toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(p.onDelete).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  expect(p.onDelete).toHaveBeenCalled()
})

test('the lines ask /lines by character_id', async () => {
  show()
  await vi.waitFor(() => expect(api.getLines).toHaveBeenCalledWith('s', { character_id: 4, limit: 5, offset: 0 }))
})

test('a gone character shows the key and the held English with the style block only', async () => {
  const style = characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.', held: { name_en: 'Ria', gender: '', notes: '' } })
  show({ character: null, style, focusStyle: true })
  expect(screen.getByText('Japanese').nextSibling).toHaveTextContent('莉亜')
  expect(screen.getByText('English').nextSibling).toHaveTextContent('Ria')
  expect(screen.getByText('Warmer.').closest('ins')).not.toBeNull()
  expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument()
  expect(screen.queryByText('Family name')).not.toBeInTheDocument()
  expect(screen.queryByText('Speaking style')).not.toBeInTheDocument()
  expect(api.getLines).not.toHaveBeenCalled()
})

test('Edit is disabled while the style edit holds unsaved text, and enabled again after Cancel', async () => {
  show({ style: characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.' }) })
  const edit = screen.getByRole('button', { name: 'Edit', exact: true })
  expect(edit).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Speaking style' }), '!')
  expect(edit).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(edit).toBeEnabled()
})

const nameRow = entry({ id: 30, source_term: '莉亜', target_term: 'Ria', category: 'person', owner_ids: [4], name_kind: 'name', name_part: 'given' })
const openNameEdit = async () => {
  await userEvent.click(within(screen.getByRole('group', { name: 'Names' })).getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'English' }), '!')
}

test('Edit is disabled while a name row edit is dirty, and the tab hears it', async () => {
  const props = show({ entries: [nameRow] })
  const edit = screen.getAllByRole('button', { name: 'Edit', exact: true })[0]
  await openNameEdit()
  expect(edit).toBeDisabled()
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(edit).toBeEnabled()
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false)
})

test('cancelling a name edit keeps the tab dirty while a style edit is dirty', async () => {
  const props = show({ entries: [nameRow], style: characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.' }) })
  await userEvent.click(screen.getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Speaking style' }), '!')
  await openNameEdit()
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true)
  expect(screen.getAllByRole('button', { name: 'Edit', exact: true })[0]).toBeDisabled()
})

test('switching to another character shows only that character names', () => {
  const ria = character({ id: 4, name_jp: '莉亜', name_en: 'Ria' })
  const ken = character({ id: 5, name_jp: '健', name_en: 'Ken' })
  const entries = [
    entry({ id: 30, source_term: '莉亜', target_term: 'Ria', category: 'person', owner_ids: [4], name_kind: 'name', name_part: 'given' }),
    entry({ id: 31, source_term: '莉亜さん', target_term: 'Ria-san', category: 'person', owner_ids: [4], name_kind: 'address' }),
    entry({ id: 32, source_term: '健', target_term: 'Ken', category: 'person', owner_ids: [5], name_kind: 'name', name_part: 'given' }),
  ]
  const props = { ...show({ character: ria, entries, characters: [ria, ken] }) }
  const { rerender } = render(<MemoryRouter><CharacterDetail {...props} /></MemoryRouter>)
  document.body.firstElementChild?.remove()
  rerender(<MemoryRouter><CharacterDetail {...props} character={ken} /></MemoryRouter>)
  expect(screen.getAllByRole('group', { name: 'Names' })).toHaveLength(1)
  expect(screen.queryByRole('group', { name: 'Address' })).not.toBeInTheDocument()
  expect(screen.queryByText(/Ria-san/)).not.toBeInTheDocument()
})
