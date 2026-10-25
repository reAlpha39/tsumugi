import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import * as api from '../../services/api'
import type { CharacterOut } from '../../types'
import { SpeakersPage } from './SpeakersPage'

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

function renderSpeakersPage() {
  return render(
    <MemoryRouter initialEntries={['/p/s/settings/speakers']}>
      <Routes>
        <Route path="/p/:slug/settings/speakers" element={<SpeakersPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('lists each tag with its line count', async () => {
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([
    { speaker: '杉並', lines: 5 },
    { speaker: 'ねむ先生', lines: 2 },
  ])
  vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
  renderSpeakersPage()

  expect(await screen.findByRole('cell', { name: '杉並' })).toBeInTheDocument()
  expect(screen.getByRole('cell', { name: '5' })).toBeInTheDocument()
  expect(screen.getByRole('cell', { name: 'ねむ先生' })).toBeInTheDocument()
  expect(screen.getByRole('cell', { name: '2' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add 杉並 as character' })).toBeInTheDocument()
})

test('Add 杉並 as character calls createCharacter and tag leaves the list', async () => {
  const getSpeakers = vi.spyOn(api, 'getSpeakers')
    .mockResolvedValueOnce([{ speaker: '杉並', lines: 5 }])
    .mockResolvedValueOnce([])
  vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
  const create = vi.spyOn(api, 'createCharacter').mockResolvedValue({
    ...suginami,
    name_jp: '杉並',
    lines: 5,
  })

  renderSpeakersPage()

  const btn = await screen.findByRole('button', { name: 'Add 杉並 as character' })
  await userEvent.click(btn)

  expect(create).toHaveBeenCalledWith('s', { name_jp: '杉並' })
  expect(getSpeakers).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('Every speaker tag in the script has a character.')).toBeInTheDocument()
  expect(screen.queryByText('杉並')).not.toBeInTheDocument()
})

test('Add as alias calls updateCharacter and tag leaves', async () => {
  const getSpeakers = vi.spyOn(api, 'getSpeakers')
    .mockResolvedValueOnce([{ speaker: '杉並先輩', lines: 2 }])
    .mockResolvedValueOnce([])
  vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({
    ...suginami,
    aliases: ['杉並くん', '杉並先輩'],
  })

  renderSpeakersPage()

  const select = await screen.findByLabelText('Add 杉並先輩 as alias of')
  await userEvent.selectOptions(select, '杉並')
  await userEvent.click(screen.getByRole('button', { name: 'Add as alias' }))

  expect(update).toHaveBeenCalledWith('s', 1, { aliases: ['杉並くん', '杉並先輩'] })
  expect(getSpeakers).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('Every speaker tag in the script has a character.')).toBeInTheDocument()
})

test('with no tags the page says Every speaker tag in the script has a character.', async () => {
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
  vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
  renderSpeakersPage()

  expect(await screen.findByText('Every speaker tag in the script has a character.')).toBeInTheDocument()
})

test('a rejected getSpeakers shows an alert Could not load the speakers.', async () => {
  vi.spyOn(api, 'getSpeakers').mockRejectedValue(new Error('Network error'))
  vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
  renderSpeakersPage()

  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the speakers.')
})
