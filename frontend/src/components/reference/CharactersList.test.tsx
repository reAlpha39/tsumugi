import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { buildCharacterRows, filterCharacterRows, type CharacterFilter } from './characterRows'
import { character, characterProposal, speakerTag } from './characterFixtures'
import { CharactersList, type CharactersListProps } from './CharactersList'
import { entry } from './entryFixtures'

const sources = {
  characters: [
    character({ id: 1, name_jp: '莉亜', name_en: 'Ria', lines: 412 }),
    character({ id: 2, name_jp: '健', name_en: 'Ken', lines: 1020 }),
    character({ id: 3, name_jp: '幽', name_en: 'Yuu', lines: 0 }),
  ],
  proposals: [
    characterProposal({ id: 7, key: '莉亜' }, { line_count: 412 }),
    characterProposal({ id: 8, key: '先輩', status: 'flagged' }, { is_new: true, name: 'Senpai', line_count: 3 }),
    characterProposal({ id: 9, key: '客', status: 'rejected' }, { is_new: true, name: 'Guest' }),
  ],
  speakers: [speakerTag('店長', 1)],
  entries: [entry({ id: 20, source_term: '由岐子', target_term: 'Yukiko', category: 'person' })],
  glossaryProposals: [],
}

function setup(over: Partial<CharactersListProps> & { filter?: CharacterFilter } = {}) {
  const { filter = 'all' } = over
  const props: CharactersListProps = {
    rows: filterCharacterRows(buildCharacterRows(sources), filter, ''), hasCharacters: true, mostLines: 1020, filter, onFilter: vi.fn(),
    onAddCharacter: vi.fn(), addDisabled: false, footer: <span>footer slot</span>, selectedId: null, leavingId: null,
    arrivedIds: new Set(), query: '', onQuery: vi.fn(), onSelect: vi.fn(), ...over,
  }
  render(<CharactersList {...props} />)
  return props
}

test('the chips run All, Waiting, Unnamed, No lines, Rejected and the search has its placeholder', async () => {
  const props = setup()
  const chips = within(screen.getByRole('group', { name: 'Characters filter' })).getAllByRole('button')
  expect(chips.map((c) => c.textContent)).toEqual(['All', 'Waiting', 'Unnamed', 'No lines', 'Rejected'])
  expect(screen.getByPlaceholderText('Search names and speaker tags')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'No lines' }))
  expect(props.onFilter).toHaveBeenCalledWith('no-lines')
})

test('groups show their headings with counts; Rejected stays out under All', () => {
  setup()
  expect(screen.getByText('Waiting for you 3')).toHaveClass('text-ochre-ink')
  expect(screen.getByText('In this game 2')).toBeInTheDocument()
  expect(screen.getByText('No lines in this game 1')).toBeInTheDocument()
  expect(screen.queryByText(/^Rejected \d/)).not.toBeInTheDocument()
})

test('a game row shows its grouped line count over a full-width bar for the most lines', () => {
  setup()
  const row = screen.getByRole('button', { name: /健/ })
  expect(within(row).getByText('1,020 lines')).toBeInTheDocument()
  expect(within(row).getByText('Ken')).toBeInTheDocument()
  expect(within(row).getByTestId('line-bar-fill')).toHaveStyle({ width: '100%' })
  expect(within(screen.getByRole('button', { name: /幽/ })).getByTestId('line-bar-fill')).toHaveStyle({ width: '0%' })
})

test('waiting rows carry their pill and subline', () => {
  setup()
  const style = screen.getByRole('button', { name: /Style proposed/ })
  expect(within(style).getByText('Style proposed')).toHaveClass('bg-ochre-tint')
  expect(within(style).getByText('Ria · 412 lines')).toBeInTheDocument()
  expect(within(screen.getByRole('button', { name: /先輩/ })).getByText('Flagged')).toHaveClass('bg-crimson-tint')
  const tag = screen.getByRole('button', { name: /店長/ })
  expect(within(tag).getByText('Unnamed')).toHaveClass('bg-crimson-tint')
  expect(within(tag).getByText('No character holds this tag · 1 line')).toBeInTheDocument()
})

test('the Rejected filter lists rejected rows with a neutral pill; the footer slot renders', () => {
  setup({ filter: 'rejected' })
  expect(screen.getByText('Rejected 1')).toBeInTheDocument()
  expect(within(screen.getByRole('button', { name: /客/ })).getByText('Rejected', { selector: 'span.rounded-full' })).toHaveClass('bg-paper')
  expect(screen.getByText('footer slot')).toBeInTheDocument()
})

test('Add character calls back', async () => {
  const props = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Add character' }))
  expect(props.onAddCharacter).toHaveBeenCalled()
})

test('people without a character list after No lines, with their English', () => {
  setup()
  expect(screen.getByText('People without a character 1')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /由岐子/ })).toHaveTextContent('Yukiko')
})
