import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { CharacterOut, SpeakerOut, VndbImportOut } from '../../types'
import { CharactersSection } from './CharactersSection'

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
  vndb_char_id: null,
  user_edited_fields: [],
  auto_named: false,
  lines: 12,
}
const nemu: CharacterOut = { ...suginami, id: 2, name_jp: 'ねむ', name_en: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '', lines: 3 }

/** `speakerResults` are what getSpeakers answers on its 1st, 2nd... call; the last one repeats. */
function renderSection(characters: CharacterOut[], ...speakerResults: SpeakerOut[][]) {
  vi.spyOn(api, 'getCharacters').mockResolvedValue(characters)
  const getSpeakers = vi.spyOn(api, 'getSpeakers').mockResolvedValue(speakerResults.at(-1) ?? [])
  for (const result of speakerResults.slice(0, -1)) getSpeakers.mockResolvedValueOnce(result)
  render(<CharactersSection slug="s" vndbId={null} />)
}

const rowOf = (n: number) => within(screen.getByLabelText(`Character ${n} Japanese name`).closest('tbody')!)

test('rows show their fields and line counts, and No English name yet only where name_en is empty', async () => {
  renderSection([suginami, nemu])
  expect(await screen.findByLabelText('Character 1 Japanese name')).toHaveValue('杉並')
  expect(screen.getByLabelText('Character 1 family name')).toHaveValue('Sugi')
  expect(screen.getByLabelText('Character 1 given name')).toHaveValue('Nami')
  expect(screen.queryByLabelText('Character 1 English name')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Character 1 speaker name')).toHaveValue('Sugi')
  expect(screen.getByLabelText('Character 2 family name')).toHaveValue('')
  expect(screen.getByLabelText('Character 2 given name')).toHaveValue('')
  expect(screen.getByLabelText('Character 2 speaker name')).toHaveValue('')
  expect(screen.getByLabelText('Character 1 gender')).toHaveValue('male')
  expect(screen.getByLabelText('Character 1 aliases')).toHaveValue('杉並くん')
  expect(screen.getByLabelText('Character 1 notes')).toHaveValue('Class clown')
  expect(screen.getByLabelText('Character 1 speaking style')).toHaveValue('Teasing')
  expect(screen.getByLabelText('Character 2 Japanese name')).toHaveValue('ねむ')
  expect(rowOf(1).getByText('12')).toBeInTheDocument()
  expect(rowOf(2).getByText('3')).toBeInTheDocument()
  expect(screen.getAllByText('No English name yet')).toHaveLength(1)
  expect(rowOf(2).getByText('No English name yet')).toBeInTheDocument()
})

test('Named automatically shows under the Japanese name of a character a draft named, and only there', async () => {
  renderSection([{ ...suginami, auto_named: true }, nemu])
  await screen.findByLabelText('Character 1 Japanese name')
  expect(rowOf(1).getByText('Named automatically')).toBeInTheDocument()
  expect(screen.getByLabelText('Character 1 Japanese name').closest('td')).toContainElement(rowOf(1).getByText('Named automatically'))
  expect(screen.getAllByText('Named automatically')).toHaveLength(1)
  expect(rowOf(2).queryByText('Named automatically')).not.toBeInTheDocument()
})

test('the Named automatically note follows the saved character, not the typed name, and a new row has none', async () => {
  renderSection([{ ...suginami, auto_named: true }])
  await userEvent.type(await screen.findByLabelText('Character 1 Japanese name'), 'X')
  expect(rowOf(1).getByText('Named automatically')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add character' }))
  expect(rowOf(2).queryByText('Named automatically')).not.toBeInTheDocument()
})

test('a save whose answer has auto_named false takes the Named automatically note away', async () => {
  vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...suginami, given_en: 'Sou', auto_named: false })
  renderSection([{ ...suginami, auto_named: true }])
  await userEvent.clear(await screen.findByLabelText('Character 1 given name'))
  await userEvent.type(screen.getByLabelText('Character 1 given name'), 'Sou')
  expect(rowOf(1).getByText('Named automatically')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  await rowOf(1).findByRole('status')
  expect(screen.queryByText('Named automatically')).not.toBeInTheDocument()
})

test('a sentence under the table says what the name parts and the speaker name are for', async () => {
  renderSection([suginami])
  await screen.findByLabelText('Character 1 speaker name')
  expect(
    screen.getByText(
      "Family name and Given name make the full English name, family first, that the prompt uses. Speaker name is the name shown in the game's name box. When it is empty, the Given name is used.",
    ),
  ).toBeInTheDocument()
  expect(screen.queryByText(/the English name is used/)).not.toBeInTheDocument()
})

test('the headers run Japanese name, Family name, Given name, Speaker name', async () => {
  renderSection([suginami])
  await screen.findByLabelText('Character 1 speaker name')
  const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
  expect(headers.slice(0, 4)).toEqual(['Japanese name', 'Family name', 'Given name', 'Speaker name'])
  expect(screen.queryByRole('columnheader', { name: 'English name' })).not.toBeInTheDocument()
})

test('every full-width row spans all eight columns', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(new api.ApiError(409, { detail: 'nope' }))
  renderSection([suginami])
  await userEvent.click(await screen.findByRole('button', { name: 'Save character 1' }))
  await rowOf(1).findByRole('alert')
  const table = screen.getByRole('table')
  expect(table.querySelectorAll('thead th')).toHaveLength(8)
  expect([...table.querySelectorAll('td[colspan]')].map((td) => td.getAttribute('colspan'))).toEqual(['8', '8']) // the notes line and the alert line
})

test('aliases are typed as comma-separated text', async () => {
  renderSection([{ ...suginami, aliases: ['杉並くん', '杉並先輩'] }])
  expect(await screen.findByLabelText('Character 1 aliases')).toHaveValue('杉並くん, 杉並先輩')
})

test('saving sends the eight editable fields without name_en, shows the saved row and drops the empty-name note', async () => {
  const update = vi
    .spyOn(api, 'updateCharacter')
    .mockResolvedValue({ ...nemu, name_en: 'Hanamiya Nemu', family_en: 'Hanamiya', given_en: 'Nemu', speaker_en: 'Nem', aliases: ['ねむちゃん', 'ねむ先輩'], lines: 4 })
  renderSection([suginami, nemu])
  await userEvent.type(await screen.findByLabelText('Character 2 family name'), 'Hanamiya')
  await userEvent.type(screen.getByLabelText('Character 2 given name'), 'Nemu')
  await userEvent.type(screen.getByLabelText('Character 2 speaker name'), 'Nem')
  await userEvent.type(screen.getByLabelText('Character 2 aliases'), ' ねむちゃん , ,ねむ先輩 ')
  expect(rowOf(2).getByText('No English name yet')).toBeInTheDocument() // follows the saved name, not what is typed
  await userEvent.click(screen.getByRole('button', { name: 'Save character 2' }))
  expect(update).toHaveBeenCalledWith('s', 2, {
    name_jp: 'ねむ',
    family_en: 'Hanamiya',
    given_en: 'Nemu',
    speaker_en: 'Nem',
    aliases: ['ねむちゃん', 'ねむ先輩'],
    gender: '',
    notes: '',
    personality_prompt: '',
  })
  expect(await rowOf(2).findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByLabelText('Character 2 family name')).toHaveValue('Hanamiya')
  expect(screen.getByLabelText('Character 2 given name')).toHaveValue('Nemu')
  expect(screen.getByLabelText('Character 2 speaker name')).toHaveValue('Nem')
  expect(screen.getByLabelText('Character 2 aliases')).toHaveValue('ねむちゃん, ねむ先輩')
  expect(rowOf(2).getByText('4')).toBeInTheDocument()
  expect(screen.queryByText('No English name yet')).not.toBeInTheDocument()
})

test('editing the given name sends family_en, given_en and speaker_en and no name_en', async () => {
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(suginami)
  renderSection([suginami])
  await userEvent.clear(await screen.findByLabelText('Character 1 given name'))
  await userEvent.type(screen.getByLabelText('Character 1 given name'), 'Sou')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  expect(update).toHaveBeenCalledTimes(1)
  const body = update.mock.calls[0][2]
  expect(body).toMatchObject({ family_en: 'Sugi', given_en: 'Sou', speaker_en: 'Sugi' })
  expect(body).not.toHaveProperty('name_en')
})

test('after a save the parts show what the server kept, trimmed', async () => {
  vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...suginami, name_en: 'Sugi Sou', given_en: 'Sou' })
  renderSection([suginami])
  await userEvent.clear(await screen.findByLabelText('Character 1 given name'))
  await userEvent.type(screen.getByLabelText('Character 1 given name'), ' Sou ')
  expect(screen.getByLabelText('Character 1 given name')).toHaveValue(' Sou ')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  await rowOf(1).findByRole('status')
  expect(screen.getByLabelText('Character 1 given name')).toHaveValue('Sou')
  expect(screen.getByLabelText('Character 1 family name')).toHaveValue('Sugi')
})

test('a refused save shows the server detail under that row and keeps what was typed', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(new api.ApiError(409, { detail: '"杉並" is already held by ねむ' }))
  renderSection([suginami, nemu])
  await userEvent.clear(await screen.findByLabelText('Character 2 Japanese name'))
  await userEvent.type(screen.getByLabelText('Character 2 Japanese name'), '杉並')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 2' }))
  expect(await rowOf(2).findByRole('alert')).toHaveTextContent('"杉並" is already held by ねむ')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(screen.getByLabelText('Character 2 Japanese name')).toHaveValue('杉並')
})

test('a 422 validation list shows too', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(
    new api.ApiError(422, { detail: [{ loc: ['body', 'given_en'], msg: 'Value error, may not contain [, ], 【, 】 or a line break' }] }),
  )
  renderSection([suginami])
  await userEvent.click(await screen.findByRole('button', { name: 'Save character 1' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('may not contain [, ], 【, 】 or a line break')
})

test('a 422 about a name part shows in that row and keeps what was typed', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(
    new api.ApiError(422, { detail: [{ loc: ['body', 'family_en'], msg: 'Value error, may not contain [, ], 【, 】 or a line break' }] }),
  )
  renderSection([suginami, nemu])
  await userEvent.type(await screen.findByLabelText('Character 2 family name'), 'Ha[[na') // [[ types one [
  await userEvent.click(screen.getByRole('button', { name: 'Save character 2' }))
  expect(await rowOf(2).findByRole('alert')).toHaveTextContent('may not contain [, ], 【, 】 or a line break')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(screen.getByLabelText('Character 2 family name')).toHaveValue('Ha[na')
})

test('a 422 about the speaker name shows in that row', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(
    new api.ApiError(422, { detail: [{ loc: ['body', 'speaker_en'], msg: 'Value error, may not contain [, ], 【, 】 or a line break' }] }),
  )
  renderSection([suginami, nemu])
  await userEvent.type(await screen.findByLabelText('Character 2 speaker name'), 'Ne[[mu') // [[ types one [
  await userEvent.click(screen.getByRole('button', { name: 'Save character 2' }))
  expect(await rowOf(2).findByRole('alert')).toHaveTextContent('may not contain [, ], 【, 】 or a line break')
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(screen.getByLabelText('Character 2 speaker name')).toHaveValue('Ne[mu')
})

test('saving one row does not throw away what is typed in another', async () => {
  vi.spyOn(api, 'updateCharacter').mockResolvedValue(suginami)
  renderSection([suginami, nemu])
  await userEvent.type(await screen.findByLabelText('Character 2 notes'), 'Shy')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  await rowOf(1).findByRole('status')
  expect(screen.getByLabelText('Character 2 notes')).toHaveValue('Shy')
})

test('Add character appends an empty row whose save creates the character', async () => {
  const create = vi
    .spyOn(api, 'createCharacter')
    .mockResolvedValue({ ...nemu, id: 3, name_jp: 'ミコト', name_en: 'Misumi Mikoto', family_en: 'Misumi', given_en: 'Mikoto', speaker_en: 'Miko', lines: 0 })
  renderSection([suginami, nemu])
  await userEvent.click(await screen.findByRole('button', { name: 'Add character' }))
  expect(screen.getByLabelText('Character 3 Japanese name')).toHaveValue('')
  expect(screen.getByLabelText('Character 3 family name')).toHaveValue('')
  expect(screen.getByLabelText('Character 3 given name')).toHaveValue('')
  expect(screen.queryByRole('button', { name: 'Delete character 3' })).not.toBeInTheDocument() // nothing to delete yet
  expect(screen.getByLabelText('Character 3 speaker name')).toHaveValue('')
  await userEvent.type(screen.getByLabelText('Character 3 Japanese name'), 'ミコト')
  await userEvent.type(screen.getByLabelText('Character 3 family name'), 'Misumi')
  await userEvent.type(screen.getByLabelText('Character 3 given name'), 'Mikoto')
  await userEvent.type(screen.getByLabelText('Character 3 speaker name'), 'Miko')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 3' }))
  expect(create).toHaveBeenCalledWith('s', {
    name_jp: 'ミコト',
    family_en: 'Misumi',
    given_en: 'Mikoto',
    speaker_en: 'Miko',
    aliases: [],
    gender: '',
    notes: '',
    personality_prompt: '',
  })
  expect(await rowOf(3).findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByLabelText('Character 3 family name')).toHaveValue('Misumi')
  expect(screen.getByLabelText('Character 3 given name')).toHaveValue('Mikoto')
  expect(screen.getByRole('button', { name: 'Delete character 3' })).toBeInTheDocument()
})

test('a saved new row saves again as an update, not a second create', async () => {
  vi.spyOn(api, 'createCharacter').mockResolvedValue({ ...nemu, id: 3, name_jp: 'ミコト', lines: 0 })
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...nemu, id: 3, name_jp: 'ミコト', name_en: 'Mikoto', given_en: 'Mikoto', lines: 0 })
  renderSection([])
  await userEvent.click(await screen.findByRole('button', { name: 'Add character' }))
  await userEvent.type(screen.getByLabelText('Character 1 Japanese name'), 'ミコト')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  await rowOf(1).findByRole('status')
  await userEvent.type(screen.getByLabelText('Character 1 given name'), 'Mikoto')
  await userEvent.click(screen.getByRole('button', { name: 'Save character 1' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', 3, expect.objectContaining({ given_en: 'Mikoto' })))
  expect(api.createCharacter).toHaveBeenCalledTimes(1)
})

test('Delete removes the row and the rows after it move up', async () => {
  const del = vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  renderSection([suginami, nemu])
  await userEvent.click(await screen.findByRole('button', { name: 'Delete character 1' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  await waitFor(() => expect(screen.queryByDisplayValue('杉並')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Character 1 Japanese name')).toHaveValue('ねむ')
  expect(screen.queryByLabelText('Character 2 Japanese name')).not.toBeInTheDocument()
})

test('a refused delete keeps the row and says why', async () => {
  vi.spyOn(api, 'deleteCharacter').mockRejectedValue(new api.ApiError(404, { detail: 'character not found' }))
  renderSection([suginami])
  await userEvent.click(await screen.findByRole('button', { name: 'Delete character 1' }))
  expect(await rowOf(1).findByRole('alert')).toHaveTextContent('character not found')
  expect(screen.getByLabelText('Character 1 Japanese name')).toHaveValue('杉並')
})

test('deleting a character brings its speaker tags back into the list', async () => {
  vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  renderSection([suginami], [], [{ speaker: '杉並', lines: 12 }])
  await userEvent.click(await screen.findByRole('button', { name: 'Delete character 1' }))
  expect(await screen.findByRole('button', { name: 'Add 杉並 as character' })).toBeInTheDocument()
})

test('Add as character makes a row and the speaker leaves the list', async () => {
  const create = vi.spyOn(api, 'createCharacter').mockResolvedValue({ ...suginami, name_en: '', family_en: '', given_en: '', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '', lines: 5 })
  renderSection([], [{ speaker: '杉並', lines: 5 }], [])
  await userEvent.click(await screen.findByRole('button', { name: 'Add 杉並 as character' }))
  expect(create).toHaveBeenCalledWith('s', { name_jp: '杉並' })
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Add 杉並 as character' })).not.toBeInTheDocument())
  expect(screen.getByLabelText('Character 1 Japanese name')).toHaveValue('杉並')
  expect(rowOf(1).getByText('5')).toBeInTheDocument()
})

test('Add as alias updates that character and the speaker leaves the list', async () => {
  const updated = { ...suginami, aliases: ['杉並くん', '杉並先輩'] }
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(updated)
  renderSection([suginami], [{ speaker: '杉並先輩', lines: 2 }], [])
  await userEvent.selectOptions(await screen.findByLabelText('Add 杉並先輩 as alias of'), '杉並')
  await userEvent.click(screen.getByRole('button', { name: 'Add as alias' }))
  expect(update).toHaveBeenCalledWith('s', 1, { aliases: ['杉並くん', '杉並先輩'] })
  await waitFor(() => expect(screen.queryByLabelText('Add 杉並先輩 as alias of')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Character 1 aliases')).toHaveValue('杉並くん, 杉並先輩')
})

test('the speakers list is there only while some speaker has no character', async () => {
  renderSection([suginami], [{ speaker: '杉並先輩', lines: 2 }])
  expect(await screen.findByText('Speakers without a character')).toBeInTheDocument()
})

test('no unassigned speakers means no speakers list', async () => {
  renderSection([suginami])
  await screen.findByLabelText('Character 1 Japanese name')
  expect(screen.queryByText('Speakers without a character')).not.toBeInTheDocument()
})

test('a failed load says so', async () => {
  vi.spyOn(api, 'getCharacters').mockRejectedValue(new api.ApiError(500, null))
  vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
  render(<CharactersSection slug="s" vndbId={null} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the characters.')
})

describe('the VNDB row', () => {
  const imported: VndbImportOut = { vndb_id: 'v36687', added: 1, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 7 }

  test('shows the novel the project is linked to, above the table', async () => {
    vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
    vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
    render(<CharactersSection slug="s" vndbId="v36687" />)
    const link = await screen.findByRole('link', { name: 'v36687' })
    expect(link).toHaveAttribute('href', 'https://vndb.org/v36687')
    await screen.findByLabelText('Character 1 Japanese name')
    expect(link.compareDocumentPosition(screen.getByRole('table')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Import characters' })).toBeInTheDocument() // no character came from VNDB yet
  })

  test('says Update from VNDB once a character carries a VNDB id', async () => {
    vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami, { ...nemu, vndb_char_id: 'c1' }])
    vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
    render(<CharactersSection slug="s" vndbId="v36687" />)
    expect(await screen.findByRole('button', { name: 'Update from VNDB' })).toBeInTheDocument()
  })

  test('an import reloads the characters and the speakers, and the project is now linked', async () => {
    const getCharacters = vi.spyOn(api, 'getCharacters').mockResolvedValueOnce([]).mockResolvedValue([{ ...suginami, vndb_char_id: 'c2' }])
    const getSpeakers = vi.spyOn(api, 'getSpeakers').mockResolvedValueOnce([{ speaker: '杉並', lines: 7 }]).mockResolvedValue([])
    vi.spyOn(api, 'searchVndb').mockResolvedValue([{ id: 'v36687', title: 'D.C.5', alttitle: null, released: null }])
    vi.spyOn(api, 'importVndb').mockResolvedValue(imported)
    render(<CharactersSection slug="s" vndbId={null} />)
    expect(await screen.findByRole('button', { name: 'Add 杉並 as character' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Title or v<id>'), 'dc5')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Use this for D.C.5' }))
    expect(await screen.findByLabelText('Character 1 Japanese name')).toHaveValue('杉並')
    expect(getCharacters).toHaveBeenCalledTimes(2)
    expect(getSpeakers).toHaveBeenCalledTimes(2)
    expect(screen.queryByRole('button', { name: 'Add 杉並 as character' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'v36687' })).toHaveAttribute('href', 'https://vndb.org/v36687')
    expect(screen.getByRole('button', { name: 'Update from VNDB' })).toBeInTheDocument()
    expect(screen.getByText(/^Added 1, updated 0/)).toBeInTheDocument() // the sentence survives the reload
  })

  test('a failed import leaves the characters and the link as they were', async () => {
    const getCharacters = vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
    vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
    vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is busy, try again in a minute' }))
    render(<CharactersSection slug="s" vndbId="v36687" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Import characters' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('VNDB is busy, try again in a minute')
    expect(getCharacters).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('link', { name: 'v36687' })).toBeInTheDocument()
  })
})
