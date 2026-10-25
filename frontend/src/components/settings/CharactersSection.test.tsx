import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { CharacterOut, VndbImportOut } from '../../types'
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

const nemu: CharacterOut = {
  ...suginami,
  id: 2,
  name_jp: 'ねむ',
  name_en: '',
  family_en: '',
  given_en: '',
  speaker_en: '',
  aliases: [],
  gender: '',
  notes: '',
  personality_prompt: '',
  lines: 3,
}

function renderSection(
  characters: CharacterOut[],
  props: {
    vndbId?: string | null
    onCountChange?: (count: number) => void
    onDirtyChange?: (dirty: boolean) => void
  } = {},
) {
  vi.spyOn(api, 'getCharacters').mockResolvedValue(characters)
  return render(
    <CharactersSection
      slug="s"
      vndbId={props.vndbId ?? null}
      onCountChange={props.onCountChange}
      onDirtyChange={props.onDirtyChange}
    />,
  )
}

test('loads and selects the character with the most lines; the list shows both; the editor shows its fields', async () => {
  renderSection([nemu, suginami])
  expect(await screen.findByRole('region', { name: 'Characters' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Sugi Nami/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /ねむ/ })).toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
  expect(screen.getByLabelText('Family name')).toHaveValue('Sugi')
  expect(screen.getByLabelText('Given name')).toHaveValue('Nami')
  expect(screen.getByLabelText('Speaker name')).toHaveValue('Sugi')
})

test('clicking the other row with no edits switches the editor to it', async () => {
  renderSection([suginami, nemu])
  await screen.findByLabelText('Japanese name')
  await userEvent.click(screen.getByRole('button', { name: /ねむ/ }))
  expect(screen.getByLabelText('Japanese name')).toHaveValue('ねむ')
  expect(screen.getByLabelText('Family name')).toHaveValue('')
})

test('with edits, clicking the other row keeps the first editor and its text, shows Unsaved changes bar, and Discard switches', async () => {
  const getChars = vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami, nemu])
  renderSection([suginami, nemu])
  await screen.findByLabelText('Japanese name')
  await userEvent.type(screen.getByLabelText('Japanese name'), ' edited')
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並 edited')
  await userEvent.click(screen.getByRole('button', { name: /ねむ/ }))
  expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並 edited')
  expect(getChars).toHaveBeenCalledTimes(1)

  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.queryByText('Unsaved changes. Save or discard.')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('ねむ')
})

test('with edits and pending selection, Save saves then switches to the other character', async () => {
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...suginami, name_jp: '杉並 updated' })
  renderSection([suginami, nemu])
  await screen.findByLabelText('Japanese name')
  await userEvent.clear(screen.getByLabelText('Japanese name'))
  await userEvent.type(screen.getByLabelText('Japanese name'), '杉並 updated')
  await userEvent.click(screen.getByRole('button', { name: /ねむ/ }))
  expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', 1, expect.objectContaining({ name_jp: '杉並 updated' })))
  expect(await screen.findByLabelText('Japanese name')).toHaveValue('ねむ')
  expect(screen.queryByText('Unsaved changes. Save or discard.')).not.toBeInTheDocument()
})

test('a refused save with pending selection keeps the editor, edits, bar and alert', async () => {
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(new api.ApiError(400, { detail: 'Name already taken' }))
  renderSection([suginami, nemu])
  await screen.findByLabelText('Japanese name')
  await userEvent.type(screen.getByLabelText('Japanese name'), 'X')
  await userEvent.click(screen.getByRole('button', { name: /ねむ/ }))
  expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Name already taken')
  expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並X')
})

test('New character opens empty editor, saving adds to list and selects it, second Save updates', async () => {
  const create = vi.spyOn(api, 'createCharacter').mockResolvedValue({
    ...nemu,
    id: 3,
    name_jp: 'サクラ',
    lines: 0,
  })
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({
    ...nemu,
    id: 3,
    name_jp: 'サクラ',
    given_en: 'Sakura',
    lines: 0,
  })
  renderSection([suginami])
  await screen.findByLabelText('Japanese name')
  await userEvent.click(screen.getByRole('button', { name: 'New character' }))
  expect(screen.getByLabelText('Japanese name')).toHaveValue('')
  await userEvent.type(screen.getByLabelText('Japanese name'), 'サクラ')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(create).toHaveBeenCalledWith('s', expect.objectContaining({ name_jp: 'サクラ' })))
  expect(await screen.findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByRole('heading', { name: 'No lines in this game' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /サクラ/ })).toBeInTheDocument()

  await userEvent.type(screen.getByLabelText('Given name'), 'Sakura')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith('s', 3, expect.objectContaining({ given_en: 'Sakura' })))
  expect(create).toHaveBeenCalledTimes(1)
})

test('with edits in another character, New character shows unsaved bar and Discard opens empty editor', async () => {
  renderSection([suginami])
  await screen.findByLabelText('Japanese name')
  await userEvent.type(screen.getByLabelText('Japanese name'), 'X')
  await userEvent.click(screen.getByRole('button', { name: 'New character' }))
  expect(screen.getByText('Unsaved changes. Save or discard.')).toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並X')
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(screen.queryByText('Unsaved changes. Save or discard.')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('')
})

test('Delete removes character, selects first left, calls onCountChange', async () => {
  const del = vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  const onCountChange = vi.fn()
  renderSection([suginami, nemu], { onCountChange })
  await screen.findByLabelText('Japanese name')
  expect(onCountChange).toHaveBeenCalledWith(2)
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  expect(await screen.findByLabelText('Japanese name')).toHaveValue('ねむ')
  expect(onCountChange).toHaveBeenCalledWith(1)
})

test('deleting the last character shows empty sentence and no editor fields', async () => {
  vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  renderSection([suginami])
  await screen.findByLabelText('Japanese name')
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByText('No characters yet. Add one with New character, or import them from VNDB.')).toBeInTheDocument()
  expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument()
})

test('search filters the list and keeps editor on selected character even when filtered out', async () => {
  renderSection([suginami, nemu])
  await screen.findByLabelText('Japanese name')
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
  await userEvent.type(screen.getByPlaceholderText('Find a character'), 'ねむ')
  expect(screen.queryByRole('button', { name: /Sugi Nami/ })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /ねむ/ })).toBeInTheDocument()
  expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
})

test('Named automatically follows saved character and clears when server answers auto_named false', async () => {
  vi.spyOn(api, 'updateCharacter').mockResolvedValue({
    ...suginami,
    auto_named: false,
    given_en: 'Sou',
  })
  renderSection([{ ...suginami, auto_named: true }])
  expect(await screen.findByText('Named automatically')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Given name'), 'Sou')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(screen.queryByText('Named automatically')).not.toBeInTheDocument())
})

test('onCountChange gets count after load, create and delete', async () => {
  const onCountChange = vi.fn()
  vi.spyOn(api, 'createCharacter').mockResolvedValue({ ...nemu, id: 3, name_jp: '新' })
  vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  renderSection([suginami], { onCountChange })
  await screen.findByLabelText('Japanese name')
  expect(onCountChange).toHaveBeenCalledWith(1)

  await userEvent.click(screen.getByRole('button', { name: 'New character' }))
  await userEvent.type(screen.getByLabelText('Japanese name'), '新')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(onCountChange).toHaveBeenCalledWith(2))

  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await waitFor(() => expect(onCountChange).toHaveBeenCalledWith(1))
})

test('onDirtyChange follows the editor (true on edit, false after save, discard, delete)', async () => {
  const onDirtyChange = vi.fn()
  vi.spyOn(api, 'updateCharacter').mockResolvedValue(suginami)
  renderSection([suginami, nemu], { onDirtyChange })
  await screen.findByLabelText('Japanese name')
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)

  await userEvent.type(screen.getByLabelText('Japanese name'), 'X')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)

  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(false))

  await userEvent.type(screen.getByLabelText('Japanese name'), 'Y')
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: /ねむ/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(onDirtyChange).toHaveBeenLastCalledWith(false)
})

describe('the VNDB row', () => {
  test('shows VNDB link and Import characters (no char from VNDB) or Update from VNDB (char has vndb_char_id)', async () => {
    renderSection([suginami], { vndbId: 'v36687' })
    expect(await screen.findByRole('link', { name: 'v36687' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Import characters' })).toBeInTheDocument()
  })

  test('says Update from VNDB once a character has a vndb_char_id', async () => {
    renderSection([{ ...suginami, vndb_char_id: 'c1' }], { vndbId: 'v36687' })
    expect(await screen.findByRole('button', { name: 'Update from VNDB' })).toBeInTheDocument()
  })

  test('an import reloads characters, keeps selected character, shows sentence, updates untouched editor', async () => {
    const imported: VndbImportOut = { vndb_id: 'v36687', added: 1, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 7 }
    const updatedSuginami = { ...suginami, notes: 'Reloaded note from VNDB' }
    const getCharacters = vi.spyOn(api, 'getCharacters')
      .mockResolvedValueOnce([suginami])
      .mockResolvedValueOnce([updatedSuginami])
    vi.spyOn(api, 'searchVndb').mockResolvedValue([{ id: 'v36687', title: 'D.C.5', alttitle: null, released: null }])
    vi.spyOn(api, 'importVndb').mockResolvedValue(imported)

    renderSection([suginami], { vndbId: null })
    await screen.findByLabelText('Japanese name')
    expect(screen.getByLabelText('Notes')).toHaveValue('Class clown')

    await userEvent.type(screen.getByLabelText('Title or v<id>'), 'dc5')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Use this for D.C.5' }))

    expect(getCharacters).toHaveBeenCalledTimes(2)
    expect(await screen.findByText(/^Added 1, updated 0/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'v36687' })).toBeInTheDocument()
    expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
    expect(screen.getByLabelText('Notes')).toHaveValue('Reloaded note from VNDB')
  })

  test('Review Focus 2: with a field edited, an import reload preserves the edited field', async () => {
    const imported: VndbImportOut = { vndb_id: 'v36687', added: 1, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 7 }
    const updatedSuginami = { ...suginami, notes: 'Server notes' }
    vi.spyOn(api, 'getCharacters')
      .mockResolvedValueOnce([suginami])
      .mockResolvedValueOnce([updatedSuginami])
    vi.spyOn(api, 'importVndb').mockResolvedValue(imported)

    renderSection([suginami], { vndbId: 'v36687' })
    await screen.findByLabelText('Japanese name')
    await userEvent.type(screen.getByLabelText('Notes'), ' my local edit')

    await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
    expect(await screen.findByText(/^Added 1, updated 0/)).toBeInTheDocument()
    expect(screen.getByLabelText('Notes')).toHaveValue('Class clown my local edit')
  })

  test('a failed import leaves list, editor and link as they were', async () => {
    const getCharacters = vi.spyOn(api, 'getCharacters').mockResolvedValue([suginami])
    vi.spyOn(api, 'importVndb').mockRejectedValue(new api.ApiError(502, { detail: 'VNDB is busy' }))
    renderSection([suginami], { vndbId: 'v36687' })
    await screen.findByLabelText('Japanese name')
    await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('VNDB is busy')
    expect(getCharacters).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('link', { name: 'v36687' })).toBeInTheDocument()
    expect(screen.getByLabelText('Japanese name')).toHaveValue('杉並')
  })

  test('a failed load shows alert Could not load the characters.', async () => {
    vi.spyOn(api, 'getCharacters').mockRejectedValue(new api.ApiError(500, null))
    render(<CharactersSection slug="s" vndbId={null} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the characters.')
  })
})
