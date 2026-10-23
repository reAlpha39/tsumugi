import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { CharacterOut, SpeakerOut } from '../../types'
import { SpeakersList } from './SpeakersList'

const suginami: CharacterOut = {
  id: 1,
  name_jp: '杉並',
  name_en: 'Suginami',
  family_en: '',
  given_en: 'Suginami',
  speaker_en: '',
  aliases: ['杉並くん'],
  gender: 'male',
  notes: '',
  personality_prompt: '',
  vndb_char_id: null,
  user_edited_fields: [],
  auto_named: false,
  lines: 12,
}
const speakers: SpeakerOut[] = [
  { speaker: '杉並先輩', lines: 5 },
  { speaker: 'ねむ先生', lines: 2 },
]

function renderList(onChanged = vi.fn()) {
  render(<SpeakersList slug="s" speakers={speakers} characters={[suginami]} onChanged={onChanged} />)
  return onChanged
}

const rowOf = (tag: string) => within(screen.getByLabelText(`Add ${tag} as alias of`).closest('tr')!)

test('lists each speaker with its line count', () => {
  renderList()
  expect(screen.getByText('Speakers without a character')).toBeInTheDocument()
  expect(rowOf('杉並先輩').getByText('杉並先輩')).toBeInTheDocument()
  expect(rowOf('杉並先輩').getByText('5')).toBeInTheDocument()
  expect(rowOf('ねむ先生').getByText('2')).toBeInTheDocument()
})

test('Add as character creates a character with just the tag and reports it', async () => {
  const made = { ...suginami, id: 2, name_jp: '杉並先輩', name_en: '', given_en: '', aliases: [], lines: 5 }
  const create = vi.spyOn(api, 'createCharacter').mockResolvedValue(made)
  const onChanged = renderList()
  await userEvent.click(screen.getByRole('button', { name: 'Add 杉並先輩 as character' }))
  expect(create).toHaveBeenCalledWith('s', { name_jp: '杉並先輩' })
  expect(onChanged).toHaveBeenCalledWith(made)
})

test('a refused Add as character shows the server detail in that speaker row', async () => {
  vi.spyOn(api, 'createCharacter').mockRejectedValue(new api.ApiError(409, { detail: '"ねむ先生" is already held by ねむ' }))
  const onChanged = renderList()
  await userEvent.click(screen.getByRole('button', { name: 'Add ねむ先生 as character' }))
  expect(await rowOf('ねむ先生').findByRole('alert')).toHaveTextContent('"ねむ先生" is already held by ねむ')
  expect(onChanged).not.toHaveBeenCalled()
})

test('the alias select offers the characters and Add as alias waits for a choice', async () => {
  renderList()
  const select = screen.getByLabelText('Add 杉並先輩 as alias of')
  expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual(['Choose a character', '杉並'])
  expect(rowOf('杉並先輩').getByRole('button', { name: 'Add as alias' })).toBeDisabled()
  await userEvent.selectOptions(select, '杉並')
  expect(rowOf('杉並先輩').getByRole('button', { name: 'Add as alias' })).toBeEnabled()
  expect(rowOf('ねむ先生').getByRole('button', { name: 'Add as alias' })).toBeDisabled() // the choice is per speaker
})

test('Add as alias sends the character\'s aliases plus the tag and reports the character', async () => {
  const updated = { ...suginami, aliases: ['杉並くん', '杉並先輩'] }
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(updated)
  const onChanged = renderList()
  await userEvent.selectOptions(screen.getByLabelText('Add 杉並先輩 as alias of'), '杉並')
  await userEvent.click(rowOf('杉並先輩').getByRole('button', { name: 'Add as alias' }))
  expect(update).toHaveBeenCalledWith('s', 1, { aliases: ['杉並くん', '杉並先輩'] })
  expect(onChanged).toHaveBeenCalledWith(updated)
})

test('a refused Add as alias shows the server detail', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(new api.ApiError(409, { detail: '"杉並先輩" is already held by ねむ' }))
  renderList()
  await userEvent.selectOptions(screen.getByLabelText('Add 杉並先輩 as alias of'), '杉並')
  await userEvent.click(rowOf('杉並先輩').getByRole('button', { name: 'Add as alias' }))
  expect(await rowOf('杉並先輩').findByRole('alert')).toHaveTextContent('"杉並先輩" is already held by ねむ')
})

test('renders nothing when no speaker is left', () => {
  const { container } = render(<SpeakersList slug="s" speakers={[]} characters={[suginami]} onChanged={() => {}} />)
  expect(container).toBeEmptyDOMElement()
})
