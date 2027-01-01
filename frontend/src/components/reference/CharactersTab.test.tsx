import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { CharacterOut, CharacterProposal, FamilyNameProposal, GlossaryOut, GlossaryProposal, LinesPage, ProjectOut, Proposal, ProposalsOut, SpeakerOut } from '../../types'
import { character, characterProposal, familyProposal, identityProposal, speakerTag } from './characterFixtures'
import { accepted, entry as glossaryEntry } from './entryFixtures'
import { CharactersTab } from './CharactersTab'
import { deferred } from '../../test/deferred'
import { loaded } from '../../test/loaded'
import { findToast, mountToaster } from '../../test/toast'

const proposalsOut = (items: (CharacterProposal | GlossaryProposal | FamilyNameProposal)[]) => ({ items }) as unknown as ProposalsOut
const project = (vndb_id: string | null) => ({ vndb_id }) as unknown as ProjectOut

function mockApi(
  characters: CharacterOut[], proposals: CharacterProposal[], speakers: SpeakerOut[], vndbId: string | null = 'v24519',
  glossary: { entries: GlossaryOut[]; proposals: GlossaryProposal[] } = { entries: [], proposals: [] },
  family: FamilyNameProposal[] = [],
) {
  const getCharacters = vi.spyOn(api, 'getCharacters').mockResolvedValue(characters)
  vi.spyOn(api, 'getProposals').mockImplementation(async (_slug, kind) => proposalsOut(kind === 'glossary' ? glossary.proposals : kind === 'family_name' ? family : proposals))
  vi.spyOn(api, 'getGlossary').mockResolvedValue(glossary.entries)
  vi.spyOn(api, 'getSpeakers').mockResolvedValue(speakers)
  vi.spyOn(api, 'getLines').mockResolvedValue({ total: 0, items: [] } as unknown as LinesPage)
  const getProject = vi.spyOn(api, 'getProject').mockResolvedValue(project(vndbId))
  return { getCharacters, getProject }
}

function renderTab(entry = '/p/s/reference?tab=characters', onChanged: () => void = () => {}) {
  const router = createMemoryRouter(
    [{ path: '/p/:slug/reference', element: <CharactersTab slug="s" reloadKey={0} onChanged={onChanged} onDirtyChange={() => {}} /> }],
    { initialEntries: [entry] },
  )
  render(<RouterProvider router={router} />)
  return router
}

const ria = character({ id: 1, name_jp: '莉亜', name_en: 'Ria', lines: 412 })
const ken = character({ id: 2, name_jp: '健', name_en: 'Ken', aliases: ['店長'], lines: 1020 })
const ghost = character({ id: 3, name_jp: '幽', name_en: 'Yuu', lines: 0 })

beforeEach(() => vi.restoreAllMocks())

test('loads and lists waiting, game and no-lines groups', async () => {
  mockApi([ria, ken, ghost], [characterProposal({ id: 7, key: '莉亜' }, { line_count: 412 })], [speakerTag('客', 2)])
  renderTab()
  expect(await screen.findByText('Waiting for you 2')).toBeInTheDocument()
  expect(screen.getByText('In this game 2')).toBeInTheDocument()
  expect(screen.getByText('No lines in this game 1')).toBeInTheDocument()
  expect(screen.getByText('VNDB v24519')).toBeInTheDocument()
})

test('opens the first waiting row on desktop without writing it to the URL', async () => {
  mockApi([ria, ken], [characterProposal({ id: 7, key: '莉亜' })], [])
  const router = renderTab()
  const [waiting, game] = await screen.findAllByRole('button', { name: /莉亜/ })
  expect(waiting).toHaveAttribute('aria-current', 'true')
  expect(waiting).toHaveTextContent('Style proposed')
  expect(game).not.toHaveAttribute('aria-current')
  expect(router.state.location.search).toBe('?tab=characters')
})

test('with nothing waiting the first game row opens', async () => {
  mockApi([ria, ken], [], [])
  renderTab()
  expect(await screen.findByRole('button', { name: /健/ })).toHaveAttribute('aria-current', 'true')
})

test('?item=t店長 opens the character that now holds 店長', async () => {
  mockApi([ria, ken], [], [])
  renderTab('/p/s/reference?tab=characters&item=t%E5%BA%97%E9%95%B7')
  expect(await screen.findByRole('button', { name: /健/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /莉亜/ })).not.toHaveAttribute('aria-current')
})

test('Import from VNDB on a linked project imports its game and re-reads the tab and the VNDB id', async () => {
  const { getCharacters, getProject } = mockApi([ria], [], [])
  vi.spyOn(api, 'searchVndb').mockResolvedValue([{ id: 'v24519', title: 'Dracu-Riot!', alttitle: null, released: null }])
  const run = vi.spyOn(api, 'importVndb').mockResolvedValue({ vndb_id: 'v24519', added: 2, updated: 1, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 5 })
  const onChanged = vi.fn()
  renderTab('/p/s/reference?tab=characters', onChanged)
  expect(await screen.findByRole('link', { name: 'VNDB v24519' })).toHaveAttribute('href', 'https://vndb.org/v24519')
  await userEvent.click(screen.getByRole('button', { name: 'Import from VNDB' }))
  await screen.findByRole('radio', { name: 'Dracu-Riot!', checked: true })
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  expect(await screen.findByRole('status')).toHaveTextContent('characters added')
  expect(run).toHaveBeenCalledWith('s', 'v24519')
  expect(getCharacters.mock.calls.length).toBeGreaterThan(1)
  expect(getProject).toHaveBeenCalledTimes(2)
  expect(onChanged).toHaveBeenCalled()
})

test('a project with characters and no VNDB game can still import one', async () => {
  mockApi([ria], [], [], null)
  renderTab()
  expect(await screen.findByText('VNDB not linked')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Import from VNDB' }))
  expect(within(screen.getByRole('dialog', { name: 'Import from VNDB' })).getByRole('textbox')).toHaveValue('')
})

test('the filter chip writes ?filter=no-lines and shows only that group', async () => {
  mockApi([ria, ghost], [], [])
  const router = renderTab()
  await loaded()
  const list = await screen.findByRole('region', { name: 'Characters list' })
  await userEvent.click(within(list).getByRole('button', { name: 'No lines' }))
  expect(router.state.location.search).toBe('?tab=characters&filter=no-lines')
  expect(screen.queryByText('In this game 1')).not.toBeInTheDocument()
  expect(screen.getByText('No lines in this game 1')).toBeInTheDocument()
})

test('a failed project read leaves the link unsaid, not "VNDB not linked"', async () => {
  mockApi([ria], [], [])
  vi.spyOn(api, 'getProject').mockRejectedValue(new api.ApiError(500, { detail: 'down' }))
  renderTab()
  await screen.findByText('In this game 1')
  expect(screen.queryByText('VNDB not linked')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Import from VNDB' })).toBeInTheDocument()
})

// Part C task 6: the read view and its writes.
function renderWith(entry: string, dirty: (d: boolean) => void = () => {}) {
  function Harness() {
    const [key, setKey] = useState(0)
    return (
      <>
        <button onClick={() => setKey((k) => k + 1)}>reload</button>
        <CharactersTab slug="s" reloadKey={key} onChanged={() => {}} onDirtyChange={dirty} />
      </>
    )
  }
  const router = createMemoryRouter([{ path: '/p/:slug/reference', element: <Harness /> }], { initialEntries: [entry] })
  render(<RouterProvider router={router} />)
  return router
}
const styleProposal = (id = 7) => characterProposal({ id, key: '莉亜' }, { style: 'Warmer.', line_count: 412 })

test('accepting a style lands on the character with no live buttons until the re-read', async () => {
  const { getCharacters } = mockApi([ria], [styleProposal()], [])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...styleProposal(), status: 'accepted' })
  const router = renderWith('/p/s/reference?tab=characters&item=p7')
  await screen.findByRole('button', { name: 'Edit, then accept' })
  let release!: (v: CharacterOut[]) => void
  getCharacters.mockReturnValue(new Promise<CharacterOut[]>((r) => (release = r)))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c1'))
  expect(api.acceptProposal).toHaveBeenCalledWith('s', 7, undefined)
  const card = screen.getByRole('region', { name: 'Characters detail' })
  for (const name of ['Accept', 'Reject', 'Edit, then accept', 'Edit', 'Delete']) expect(within(card).getByRole('button', { name })).toBeDisabled()
  await act(async () => release([{ ...ria, personality_prompt: 'Warmer.' }]))
  await vi.waitFor(() => expect(within(screen.getByRole('region', { name: 'Characters detail' })).getByRole('button', { name: 'Edit' })).toBeEnabled())
})

test('Edit, then accept sends the edited style', async () => {
  mockApi([ria], [styleProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...styleProposal(), status: 'accepted' })
  const dirty = vi.fn()
  renderWith('/p/s/reference?tab=characters&item=p7', dirty)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Speaking style' }), '!')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(accept).toHaveBeenCalledWith('s', 7, { style: 'Warmer.!' })
  await vi.waitFor(() => expect(dirty).toHaveBeenLastCalledWith(false))
})

test('Reject moves to the next waiting row', async () => {
  mockApi([ria, ken], [styleProposal(7), characterProposal({ id: 8, key: '健' }, { style: 'Gruff.' })], [])
  vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...styleProposal(), status: 'rejected' })
  const router = renderWith('/p/s/reference?tab=characters&item=p7')
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=p8'))
})

test('Reject from a character row stays on the character', async () => {
  const { getCharacters } = mockApi([ria, ken], [styleProposal(7), characterProposal({ id: 8, key: '健' }, { style: 'Gruff.' })], [])
  vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...styleProposal(), status: 'rejected' })
  const router = renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
  await vi.waitFor(() => expect(getCharacters).toHaveBeenCalledTimes(2)) // the write finished and re-read
  expect(router.state.location.search).toBe('?tab=characters&item=c1')
})

test('a rejected style restores to its proposal', async () => {
  mockApi([ria], [characterProposal({ id: 7, key: '莉亜', status: 'rejected' }, { style: 'Warmer.' })], [])
  vi.spyOn(api, 'restoreProposal').mockResolvedValue({ ...styleProposal(), status: 'pending' })
  const router = renderWith('/p/s/reference?tab=characters&filter=rejected&item=p7')
  await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&filter=rejected&item=p7'))
  expect(api.restoreProposal).toHaveBeenCalledWith('s', 7)
})

test('a character row shows the open style change keyed by its Japanese name', async () => {
  mockApi([ria], [styleProposal()], [])
  renderWith('/p/s/reference?tab=characters&item=c1')
  expect((await screen.findByText('Warmer.')).closest('ins')).not.toBeNull()
})

test('a 409 on accept shows the server text', async () => {
  mockApi([ria], [styleProposal()], [])
  vi.spyOn(api, 'acceptProposal').mockRejectedValue(new api.ApiError(409, { detail: 'Ria already has a style.' }))
  renderWith('/p/s/reference?tab=characters&item=p7')
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('Ria already has a style.')
})

test('Edit then Save sends the PATCH body and closes the form', async () => {
  mockApi([ria], [], [])
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...ria, given_en: 'Ria' })
  vi.spyOn(api, 'renamePreview').mockResolvedValue([])
  const dirty = vi.fn()
  renderWith('/p/s/reference?tab=characters&item=c1', dirty)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'Ria')
  expect(dirty).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalled())
  expect(update).toHaveBeenCalledWith('s', 1, { name_jp: '莉亜', family_en: '', given_en: 'Ria', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '' })
  expect(await screen.findByRole('button', { name: 'Edit' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Given name')).not.toBeInTheDocument()
  expect(dirty).toHaveBeenLastCalledWith(false)
})

test('a rename sends the ticked rows with the PATCH', async () => {
  mockApi([ria], [], [])
  const preview = vi.spyOn(api, 'renamePreview').mockResolvedValue([{ entry_id: 9, source_term: '莉亜', old: 'Ria', new: 'Lia', owners: 1, ticked: true }])
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...ria, name_en: 'Lia' })
  renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'Lia')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await screen.findByText('Also update these names')
  expect(preview).toHaveBeenCalledWith('s', 1, { family_en: '', given_en: 'Lia' })
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalledWith('s', 1, expect.objectContaining({ given_en: 'Lia', update_rows: [9] })))
})

test('the poll keeps a typed edit', async () => {
  const { getCharacters } = mockApi([ria], [], [])
  const dirty = vi.fn()
  renderWith('/p/s/reference?tab=characters&item=c1', dirty)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'XYZ')
  const reads = getCharacters.mock.calls.length
  await userEvent.click(screen.getByText('reload'))
  await vi.waitFor(() => expect(getCharacters.mock.calls.length).toBe(reads + 1))
  await act(async () => {})
  expect(screen.getByLabelText('Given name')).toHaveValue('XYZ')
  expect(dirty).toHaveBeenLastCalledWith(true)
})

test('the form closes when another item opens', async () => {
  mockApi([ria, ken], [], [])
  renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.click(within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: /健/ }))
  expect(screen.queryByLabelText('Given name')).not.toBeInTheDocument()
})

test('Delete needs Confirm delete, then clears the item', async () => {
  mockApi([ria], [], [])
  const del = vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  const router = renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete' }))
  expect(del).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  expect(del).toHaveBeenCalledWith('s', 1)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters'))
})

test('a style proposal whose character is gone shows the style block with Accept sent anyway', async () => {
  mockApi([], [characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.', held: { name_en: 'Ria', gender: '', notes: '' } })], [])
  vi.spyOn(api, 'acceptProposal').mockRejectedValue(new api.ApiError(409, { detail: 'No character holds 莉亜.' }))
  renderWith('/p/s/reference?tab=characters&item=p7')
  await userEvent.click(await screen.findByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('No character holds 莉亜.')
  expect(api.acceptProposal).toHaveBeenCalled()
})

test('when the character being edited is gone, the alert has a Cancel that closes the form', async () => {
  const { getCharacters } = mockApi([ria, ken], [], [])
  const dirty = vi.fn()
  renderWith('/p/s/reference?tab=characters&item=c1', dirty)
  await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'X')
  getCharacters.mockResolvedValue([ken])
  await userEvent.click(screen.getByText('reload'))
  expect(await screen.findByRole('alert')).toHaveTextContent('This character was deleted.')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByText('This character was deleted.')).not.toBeInTheDocument()
  expect(dirty).toHaveBeenLastCalledWith(false)
})

// Part C task 7: a proposed new character and an unnamed speaker tag.
const newProposal = (id = 8, key = '店長') => characterProposal({ id, key }, { is_new: true, name: 'Manager', style: 'Brisk.', line_count: 12 })
const detail = () => within(screen.getByRole('region', { name: 'Characters detail' }))
const findDetail = async () => {
  await loaded()
  return detail()
}

test('Accept on a new character moves to t<key> and then shows the character', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...newProposal(), status: 'accepted' })
  const router = renderWith('/p/s/reference?tab=characters&item=p8')
  await (await findDetail()).findByRole('button', { name: 'Edit, then accept' })
  const made = character({ id: 5, name_jp: '店長', name_en: 'Manager', lines: 12 })
  getCharacters.mockResolvedValue([made])
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([]))
  await userEvent.click(detail().getByRole('button', { name: 'Accept' }))
  expect(accept).toHaveBeenCalledWith('s', 8)
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=t%E5%BA%97%E9%95%B7'))
  expect(await (await findDetail()).findByRole('button', { name: 'Delete' })).toBeEnabled()
})

test('Edit, then accept sends name and style to accept, then the rest to the character PATCH', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長', name_en: 'Asa Manager' })])
    return { ...newProposal(), status: 'accepted' }
  })
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(character({ id: 5 }))
  const dirty = vi.fn()
  const router = renderWith('/p/s/reference?tab=characters&item=p8', dirty)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  expect(screen.getByLabelText('Japanese name')).toHaveValue('店長')
  expect(screen.getByLabelText('Given name')).toHaveValue('Manager')
  expect(screen.getByLabelText('Speaking style')).toHaveValue('Brisk.')
  await userEvent.type(screen.getByLabelText('Family name'), 'Asa')
  await userEvent.selectOptions(screen.getByLabelText('Gender'), 'female')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalled())
  expect(accept).toHaveBeenCalledWith('s', 8, { name: 'Asa Manager', style: 'Brisk.' })
  expect(update).toHaveBeenCalledWith('s', 5, { name_jp: '店長', family_en: 'Asa', given_en: 'Manager', speaker_en: '', aliases: [], gender: 'female', notes: '', personality_prompt: 'Brisk.' })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=t%E5%BA%97%E9%95%B7'))
  expect(dirty).toHaveBeenLastCalledWith(false)
})

test('a failed PATCH after Edit, then accept shows its error and a retry only sends the PATCH', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長' })])
    return { ...newProposal(), status: 'accepted' }
  })
  const update = vi.spyOn(api, 'updateCharacter').mockRejectedValueOnce(new api.ApiError(422, { detail: 'Bad gender.' })).mockResolvedValue(character({ id: 5 }))
  renderWith('/p/s/reference?tab=characters&item=p8')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('Bad gender.')
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalledTimes(2))
  expect(accept).toHaveBeenCalledTimes(1)
})

const tagRow = '/p/s/reference?tab=characters&item=t%E5%AE%A2'
test('Add character from a tag creates it and opens it with the arrived highlight', async () => {
  const { getCharacters } = mockApi([ria], [], [speakerTag('客', 2)])
  const made = character({ id: 9, name_jp: '客', name_en: 'Guest', given_en: 'Guest', aliases: [], lines: 2 })
  const create = vi.spyOn(api, 'createCharacter').mockImplementation(async () => {
    getCharacters.mockResolvedValue([ria, made])
    return made
  })
  const dirty = vi.fn()
  const router = renderWith(tagRow, dirty)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  expect(screen.getByLabelText('Japanese name')).toHaveValue('客')
  expect(screen.getByRole('combobox', { name: 'Choose a character' })).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Given name'), 'Guest')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(create).toHaveBeenCalledWith('s', { name_jp: '客', family_en: '', given_en: 'Guest', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '' })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c9'))
  expect(dirty).toHaveBeenLastCalledWith(false)
  const row = await within(screen.getByRole('region', { name: 'Characters list' })).findByRole('button', { name: /Guest/ })
  expect(row).toHaveClass('ref-arrived')
})

test('Add tag adds the alias and opens that character', async () => {
  mockApi([ria, ken], [], [speakerTag('客', 2)])
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue({ ...ken, aliases: ['店長', '客'] })
  const router = renderWith(tagRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('button', { name: 'Add tag' })).toBeDisabled()
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Choose a character' }), '2')
  await userEvent.click(screen.getByRole('button', { name: 'Add tag' }))
  expect(update).toHaveBeenCalledWith('s', 2, { aliases: ['店長', '客'] })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c2'))
})

test('a 409 on Add character keeps the form and shows "…is already held by…"', async () => {
  mockApi([ria], [], [speakerTag('客', 2)])
  vi.spyOn(api, 'createCharacter').mockRejectedValue(new api.ApiError(409, { detail: '客 is already held by 莉亜.' }))
  const router = renderWith(tagRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'Guest')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(await findToast()).toHaveTextContent('客 is already held by 莉亜.')
  expect(screen.getByLabelText('Given name')).toHaveValue('Guest')
  expect(router.state.location.search).toBe('?tab=characters&item=t%E5%AE%A2')
  const row = within(screen.getByRole('region', { name: 'Characters list' })).getAllByRole('button', { name: /客/ })[0]
  expect(row).not.toHaveClass('ref-leaving')
})

test('Add character after renaming the Japanese name sends the tag as an alias, and the tag row leaves Waiting', async () => {
  const { getCharacters } = mockApi([ria], [], [speakerTag('客', 2)])
  const made = character({ id: 9, name_jp: '来客', aliases: ['客'] })
  const create = vi.spyOn(api, 'createCharacter').mockImplementation(async () => {
    getCharacters.mockResolvedValue([ria, made])
    vi.spyOn(api, 'getSpeakers').mockResolvedValue([])
    return made
  })
  renderWith(tagRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Japanese name'))
  await userEvent.type(screen.getByLabelText('Japanese name'), '来客')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(create).toHaveBeenCalledWith('s', expect.objectContaining({ name_jp: '来客', aliases: ['客'] }))
  const list = screen.getByRole('region', { name: 'Characters list' })
  await vi.waitFor(() => expect(within(list).queryByText(/No character holds this tag/)).not.toBeInTheDocument())
})

test('a tag stored with a trailing space opens the character holding it', async () => {
  mockApi([ria, character({ id: 2, name_jp: '健', name_en: 'Ken', aliases: ['客　'], lines: 3 })], [], [])
  renderWith(tagRow)
  expect(await screen.findByRole('button', { name: /健/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('button', { name: /莉亜/ })).not.toHaveAttribute('aria-current')
})

// Fix round 1: forms close on success, and a spaced tag sends its trimmed form.
test('Edit, then accept opened from ?item=t<key> keeping the name closes the form and shows the character', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長', name_en: 'Manager', lines: 12 })])
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([]))
    return { ...newProposal(), status: 'accepted' }
  })
  vi.spyOn(api, 'updateCharacter').mockResolvedValue(character({ id: 5 }))
  const router = renderWith('/p/s/reference?tab=characters&item=t%E5%BA%97%E9%95%B7')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument())
  expect(router.state.location.search).toBe('?tab=characters&item=t%E5%BA%97%E9%95%B7')
  expect(await detail().findByRole('button', { name: 'Delete' })).toBeEnabled()
})

const spacedTag = ' 客　'
const spacedRow = `/p/s/reference?tab=characters&item=${encodeURIComponent(`t${spacedTag}`)}`
const listRow = () => within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: /客/ })

test('Add character from a spaced tag row sends the trimmed tag and plays the leave motion on that row', async () => {
  mockApi([ria], [], [speakerTag(spacedTag, 2)])
  let release!: (c: CharacterOut) => void
  const create = vi.spyOn(api, 'createCharacter').mockReturnValue(new Promise<CharacterOut>((r) => (release = r)))
  renderWith(spacedRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('Given name'), 'Guest')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(create).toHaveBeenCalledWith('s', expect.objectContaining({ name_jp: '客', aliases: [] }))
  expect(listRow()).toHaveClass('ref-leaving')
  await act(async () => release(character({ id: 9, name_jp: '客' })))
})

test('Add character from a spaced tag renamed sends the trimmed tag as the alias', async () => {
  mockApi([ria], [], [speakerTag(spacedTag, 2)])
  const create = vi.spyOn(api, 'createCharacter').mockResolvedValue(character({ id: 9, name_jp: '来客' }))
  renderWith(spacedRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.clear(screen.getByLabelText('Japanese name'))
  await userEvent.type(screen.getByLabelText('Japanese name'), '来客')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  await vi.waitFor(() => expect(create).toHaveBeenCalledWith('s', expect.objectContaining({ name_jp: '来客', aliases: ['客'] })))
})

test('Add tag from a spaced tag row sends the trimmed tag, plays the leave motion and closes the form', async () => {
  mockApi([ria, ken], [], [speakerTag(spacedTag, 2)])
  let release!: (c: CharacterOut) => void
  const update = vi.spyOn(api, 'updateCharacter').mockReturnValue(new Promise<CharacterOut>((r) => (release = r)))
  const router = renderWith(spacedRow)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Choose a character' }), '2')
  await userEvent.click(screen.getByRole('button', { name: 'Add tag' }))
  expect(update).toHaveBeenCalledWith('s', 2, { aliases: ['店長', '客'] })
  expect(listRow()).toHaveClass('ref-leaving')
  await act(async () => release({ ...ken, aliases: ['店長', '客'] }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c2'))
  await vi.waitFor(() => expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument()) // the address changes just before the redraw
})

// Part C task 8: the empty state and a blank Add character form.
const emptyEntry = '/p/s/reference?tab=characters'

test('with no characters the detail is No characters yet, and the list shows tags with N lines', async () => {
  mockApi([], [], [speakerTag('客', 2)])
  const router = renderWith(emptyEntry)
  expect(await (await findDetail()).findByText('No characters yet')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: /客/ })).toHaveTextContent('2 lines')
  expect(router.state.location.search).toBe('?tab=characters')
})

test('a tag picked in the empty state opens its detail', async () => {
  mockApi([], [], [speakerTag('客', 2)])
  renderWith(emptyEntry)
  await findDetail()
  await userEvent.click(within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: /客/ }))
  expect(await detail().findByText('Speaker tag')).toBeInTheDocument()
  expect(detail().queryByText('No characters yet')).not.toBeInTheDocument()
})

test('an import from the empty state keeps its result open over the re-read list, unnamed counted as the list does', async () => {
  const { getCharacters } = mockApi([], [], [speakerTag('客', 2), speakerTag('店長', 1)], null)
  vi.spyOn(api, 'searchVndb').mockResolvedValue([{ id: 'v24519', title: 'Dracu-Riot!', alttitle: null, released: null }])
  vi.spyOn(api, 'importVndb').mockImplementation(async () => {
    getCharacters.mockResolvedValue([ria])
    vi.mocked(api.getProposals).mockImplementation(async (_slug, kind) => proposalsOut(kind === 'character' ? [newProposal()] : []))
    return { vndb_id: 'v24519', added: 1, updated: 0, linked: 0, skipped: 0, ambiguous_keys: 0, lines_resolved: 412 }
  })
  renderTab(emptyEntry)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Import from VNDB' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Title or v id' }), 'Dracu{Enter}')
  await screen.findByRole('radio', { checked: true })
  await userEvent.click(screen.getByRole('button', { name: 'Import characters' }))
  const result = await screen.findByRole('status')
  expect(result).toHaveTextContent('1character added412lines matched1speaker unnamed')
  expect(await screen.findByText('In this game 1')).toBeInTheDocument()
  expect(screen.getByRole('status')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Done' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('Add character in the empty state opens a blank form with no tag row, and saving moves to the new character', async () => {
  const { getCharacters } = mockApi([], [], [])
  const made = character({ id: 9, name_jp: '莉亜', given_en: 'Ria' })
  const create = vi.spyOn(api, 'createCharacter').mockImplementation(async () => {
    getCharacters.mockResolvedValue([made])
    return made
  })
  const dirty = vi.fn()
  const router = renderWith(emptyEntry, dirty)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Add character' }))
  expect(screen.getByLabelText('Japanese name')).toHaveValue('')
  expect(screen.queryByRole('combobox', { name: 'Choose a character' })).not.toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Japanese name'), '莉亜')
  await userEvent.type(screen.getByLabelText('Given name'), 'Ria')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(create).toHaveBeenCalledWith('s', { name_jp: '莉亜', family_en: '', given_en: 'Ria', speaker_en: '', aliases: [], gender: '', notes: '', personality_prompt: '' })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c9'))
  expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument()
  expect(dirty).toHaveBeenLastCalledWith(false)
})

test('Add character opens a blank form and is disabled while it is open', async () => {
  mockApi([ria], [], [])
  renderWith('/p/s/reference?tab=characters&item=c1')
  await loaded()
  const add = within(await screen.findByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' })
  expect(add).toBeEnabled()
  await userEvent.click(add)
  expect(screen.getByLabelText('Japanese name')).toHaveValue('')
  expect(add).toBeDisabled()
  await userEvent.click(detail().getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument()
  expect(add).toBeEnabled()
})

test('Import from VNDB is disabled while an edit form is open: a save would write the old values over the import', async () => {
  mockApi([ria], [], [])
  renderWith('/p/s/reference?tab=characters&item=c1')
  await loaded()
  const importVndb = await screen.findByRole('button', { name: 'Import from VNDB' })
  expect(importVndb).toBeEnabled()
  await userEvent.click(detail().getByRole('button', { name: 'Edit' }))
  expect(importVndb).toBeDisabled()
  await userEvent.click(detail().getByRole('button', { name: 'Cancel' }))
  expect(importVndb).toBeEnabled()
})

test('Import from VNDB is disabled while a speaking style edit is unsaved: the re-read could open another character', async () => {
  mockApi([ria], [styleProposal()], [])
  renderWith(emptyEntry)
  await loaded()
  const importVndb = await screen.findByRole('button', { name: 'Import from VNDB' })
  expect(importVndb).toBeEnabled()
  await userEvent.click(detail().getByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(detail().getByRole('textbox'), '!')
  expect(importVndb).toBeDisabled()
})

test('Add character is disabled while an edit form is open', async () => {
  mockApi([ria], [], [])
  renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  expect(within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' })).toBeDisabled()
})

test('a 409 on a blank Add character keeps the form and the draft and shows the server text', async () => {
  mockApi([ria], [], [])
  vi.spyOn(api, 'createCharacter').mockRejectedValue(new api.ApiError(409, { detail: '莉亜 is already held by 莉亜.' }))
  const router = renderWith('/p/s/reference?tab=characters&item=c1')
  await loaded()
  await userEvent.click(within(await screen.findByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' }))
  await userEvent.type(screen.getByLabelText('Japanese name'), '莉亜')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(await findToast()).toHaveTextContent('莉亜 is already held by 莉亜.')
  expect(screen.getByLabelText('Japanese name')).toHaveValue('莉亜')
  expect(router.state.location.search).toBe('?tab=characters&item=c1')
})

// Edit, then accept: a re-read that fails or finds nothing after the accept must not re-send the accept.
test('Edit, then accept: a failed lookup after the accept re-reads, and a second click only sends the PATCH', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockRejectedValueOnce(new Error('network'))
    return { ...newProposal(), status: 'accepted' }
  })
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(character({ id: 5 }))
  const onChanged = vi.fn()
  renderTab('/p/s/reference?tab=characters&item=p8', onChanged)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await findToast()).toBeInTheDocument()
  expect(onChanged).toHaveBeenCalled()
  getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長' })])
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalledWith('s', 5, expect.anything()))
  expect(accept).toHaveBeenCalledTimes(1)
})

test('Edit, then accept: a character not found after the accept says so, re-reads, and a second click does not re-send the accept', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...newProposal(), status: 'accepted' })
  const update = vi.spyOn(api, 'updateCharacter').mockResolvedValue(character({ id: 5 }))
  const onChanged = vi.fn()
  renderTab('/p/s/reference?tab=characters&item=p8', onChanged)
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('could not be found')
  expect(onChanged).toHaveBeenCalled()
  getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長' })])
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Accept' })).toBeEnabled())
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(update).toHaveBeenCalledWith('s', 5, expect.anything()))
  expect(accept).toHaveBeenCalledTimes(1)
})

// Fix round 1: a form open with no ?item= must be visible at 720 px and below.
const listWrap = () => screen.getByRole('region', { name: 'Characters list' }).parentElement!

test('Add character with no ?item= hides the list and shows the detail on a phone, and Back closes the form', async () => {
  mockApi([ria], [], [])
  const dirty = vi.fn()
  const router = renderWith(emptyEntry, dirty)
  await loaded()
  const add = within(await screen.findByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' })
  expect(listWrap()).not.toHaveClass('max-[720px]:hidden')
  expect(screen.getByRole('region', { name: 'Characters detail' })).toHaveClass('max-[720px]:hidden') // the phone opens on the list
  await userEvent.click(add)
  expect(listWrap()).toHaveClass('max-[720px]:hidden')
  expect(screen.getByRole('region', { name: 'Characters detail' })).not.toHaveClass('max-[720px]:hidden')
  await userEvent.type(screen.getByLabelText('Japanese name'), 'X')
  await userEvent.click(screen.getByRole('button', { name: 'Back to list' }))
  expect(screen.queryByLabelText('Japanese name')).not.toBeInTheDocument()
  expect(dirty).toHaveBeenLastCalledWith(false)
  expect(listWrap()).not.toHaveClass('max-[720px]:hidden')
  expect(router.state.location.search).toBe('?tab=characters')
})

test('Back to list closes an open edit form instead of leaving the item', async () => {
  mockApi([ria], [], [])
  const router = renderWith('/p/s/reference?tab=characters&item=c1')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit' }))
  await userEvent.click(screen.getByRole('button', { name: 'Back to list' }))
  expect(screen.queryByLabelText('Given name')).not.toBeInTheDocument()
  expect(router.state.location.search).toBe('?tab=characters&item=c1')
})

test('Delete with a dirty style edit leaves nothing reported unsaved', async () => {
  mockApi([ria], [styleProposal()], [])
  vi.spyOn(api, 'deleteCharacter').mockResolvedValue(undefined)
  const calls: string[] = []
  const router = renderWith('/p/s/reference?tab=characters&item=c1', (d) => calls.push(`dirty:${d}`))
  router.subscribe((s) => calls.push(`url:${s.location.search}`))
  await userEvent.click(await screen.findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Speaking style' }), '!')
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirm delete' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters'))
  const urlAt = calls.indexOf('url:?tab=characters')
  const lastTrue = calls.lastIndexOf('dirty:true', urlAt)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeGreaterThan(-1)
  expect(calls.indexOf('dirty:false', lastTrue)).toBeLessThan(urlAt)
})

test('Edit, then accept: a character deleted between the accept and the PATCH says so and keeps the typed form', async () => {
  const { getCharacters } = mockApi([], [newProposal()], [])
  vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockResolvedValue([character({ id: 5, name_jp: '店長' })])
    return { ...newProposal(), status: 'accepted' }
  })
  vi.spyOn(api, 'updateCharacter').mockRejectedValue(new api.ApiError(404, { detail: 'Not found.' }))
  renderWith('/p/s/reference?tab=characters&item=p8')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Edit, then accept' }))
  await userEvent.type(screen.getByLabelText('Family name'), 'Asa')
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent(/no longer exists/i)
  expect(screen.getByLabelText('Family name')).toHaveValue('Asa')
})

// Person names on Characters.
const ichito = character({ id: 5, name_jp: '常坂 一登', name_en: 'Tokisaka Ichito', family_en: 'Tokisaka', given_en: 'Ichito', lines: 30 })
const personEntry = (over: Partial<GlossaryOut> & { id: number }) =>
  glossaryEntry({ category: 'person', source_term: `人${over.id}`, target_term: `P${over.id}`, ...over })
const personProposal = (id: number) =>
  accepted({ id, key: '一登くん', status: 'pending', payload: { ...accepted().payload, english: 'Ichito-kun', category: 'person' } })

test('a character shows its names', async () => {
  mockApi([ichito], [], [], 'v1', { entries: [personEntry({ id: 20, source_term: '一登', target_term: 'Ichito', owner_ids: [5], name_kind: 'name' })], proposals: [] })
  renderTab('/p/s/reference?tab=characters&item=c5')
  const names = await screen.findByRole('group', { name: 'Names' })
  expect(within(names).getByText('一登')).toBeInTheDocument()
})

test('a person proposal waits on Characters, and Accept lands on the character the new row belongs to', async () => {
  mockApi([ichito], [], [], 'v1', { entries: [], proposals: [personProposal(31)] })
  const accept = vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...personProposal(31), status: 'accepted', payload: { ...personProposal(31).payload, live: { state: 'same', entry: { id: 40 } } } } as never)
  const router = renderTab()
  expect(await screen.findByText('Waiting for you 1')).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: /一登くん/ })).toHaveAttribute('aria-current', 'true')
  vi.spyOn(api, 'getGlossary').mockResolvedValue([personEntry({ id: 40, source_term: '一登くん', target_term: 'Ichito-kun', owner_ids: [5], name_kind: 'address' })])
  vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([]))
  await userEvent.click(screen.getByRole('button', { name: 'Accept' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=e40'))
  expect(accept).toHaveBeenCalledWith('s', 31, undefined)
  expect(await screen.findByRole('group', { name: 'Address' })).toHaveTextContent('一登くん')
  expect(screen.getByRole('button', { name: /常坂 一登/ })).toHaveAttribute('aria-current', 'true')
})

test('a person without a character opens with Belongs to, and picking one lands on that character', async () => {
  mockApi([ichito], [], [], 'v1', { entries: [personEntry({ id: 21, source_term: '由岐子', target_term: 'Yukiko' })], proposals: [] })
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(personEntry({ id: 21, owner_ids: [5] }))
  const router = renderTab('/p/s/reference?tab=characters&item=e21')
  expect(await screen.findByText('People without a character 1')).toBeInTheDocument()
  const detail = screen.getByRole('region', { name: 'Characters detail' })
  expect(within(detail).getByText('Yukiko')).toBeInTheDocument()
  await userEvent.selectOptions(within(detail).getByRole('combobox', { name: 'Belongs to' }), '5')
  expect(update).toHaveBeenCalledWith('s', 21, { character_id: 5 })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c5'))
  expect(await screen.findByRole('button', { name: /常坂 一登/ })).toHaveAttribute('aria-current', 'true')
})

test('Add character is disabled while a name row edit is dirty', async () => {
  mockApi([ichito], [], [], 'v1', { entries: [personEntry({ id: 20, source_term: '一登', target_term: 'Ichito', owner_ids: [5], name_kind: 'name' })], proposals: [] })
  renderTab('/p/s/reference?tab=characters&item=c5')
  const names = await screen.findByRole('group', { name: 'Names' })
  const add = screen.getByRole('button', { name: 'Add character' })
  expect(add).toBeEnabled()
  await userEvent.click(within(names).getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'English' }), '!')
  expect(add).toBeDisabled()
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(add).toBeEnabled()
})

test('Add character is disabled while a person-row edit is dirty', async () => {
  mockApi([ichito], [], [], 'v1', { entries: [personEntry({ id: 21, source_term: '由岐子', target_term: 'Yukiko' })], proposals: [] })
  renderTab('/p/s/reference?tab=characters&item=e21')
  await loaded()
  const detail = await screen.findByRole('region', { name: 'Characters detail' })
  const add = screen.getByRole('button', { name: 'Add character' })
  expect(add).toBeEnabled()
  await userEvent.click(within(detail).getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'English' }), '!')
  expect(add).toBeDisabled()
})

test('the name popup and its text survive a re-read that brings a waiting row', async () => {
  mockApi([ichito], [], [], 'v1')
  renderWith('/p/s/reference?tab=characters')
  await userEvent.click(await screen.findByRole('button', { name: 'Add name' }))
  const japanese = () => within(screen.getByRole('dialog', { name: 'New name for 常坂 一登' })).getByLabelText('Japanese')
  await userEvent.type(japanese(), 'いっくん')
  vi.spyOn(api, 'getProposals').mockImplementation(async (_slug, kind) => proposalsOut(kind === 'character' ? [characterProposal({ id: 7, key: '莉亜' }, { style: 'Warmer.' })] : []))
  await userEvent.click(screen.getByRole('button', { name: 'reload' }))
  expect(await screen.findByText('Waiting for you 1')).toBeInTheDocument()
  expect(japanese()).toHaveValue('いっくん')
  // Closing releases the hold: the detail moves to the waiting row.
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
  expect(await screen.findByRole('button', { name: /莉亜/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.queryByRole('button', { name: 'Add name' })).not.toBeInTheDocument()
})

test('leaving the linked item, as browser Back does, closes the name popup and drops its text', async () => {
  mockApi([ichito], [], [], 'v1')
  const router = renderTab('/p/s/reference?tab=characters&item=c5')
  await userEvent.click(await screen.findByRole('button', { name: 'Add name' }))
  await userEvent.type(within(screen.getByRole('dialog')).getByLabelText('Japanese'), 'いっくん')
  await act(() => router.navigate('/p/s/reference?tab=characters'))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add name' }))
  expect(within(screen.getByRole('dialog')).getByLabelText('Japanese')).toHaveValue('')
})

test('?item=n7 shows the family name detail, and Accept sends the family name then selects the character', async () => {
  const tokisaka = character({ id: 1, name_jp: '一登', given_en: 'Ichito', name_en: 'Ichito', lines: 40 })
  const { getCharacters } = mockApi([tokisaka], [], [], 'v1', { entries: [], proposals: [] }, [familyProposal({ id: 7 })])
  const accept = vi.spyOn(api, 'acceptProposal').mockImplementation(async () => {
    getCharacters.mockResolvedValue([{ ...tokisaka, name_jp: '常坂 一登', family_en: 'Tokisaka' }])
    vi.spyOn(api, 'getProposals').mockResolvedValue(proposalsOut([]))
    return { ...familyProposal({ id: 7 }), status: 'accepted' }
  })
  const router = renderWith('/p/s/reference?tab=characters&item=n7')
  const card = await findDetail()
  expect(await card.findByRole('heading', { name: '常坂一登' })).toBeInTheDocument()
  expect(card.getByLabelText('Family name')).toHaveValue('Tokisaka')
  await userEvent.click(card.getByRole('button', { name: 'Accept' }))
  expect(accept).toHaveBeenCalledWith('s', 7, { family_en: 'Tokisaka' })
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c1'))
  expect(await (await findDetail()).findByRole('button', { name: 'Delete' })).toBeEnabled()
})

test('a refused Accept shows the server message and keeps the detail', async () => {
  mockApi([character({ id: 1, name_jp: '一登', lines: 4 })], [], [], 'v1', { entries: [], proposals: [] }, [familyProposal({ id: 7 })])
  vi.spyOn(api, 'acceptProposal').mockRejectedValue(new api.ApiError(409, { detail: '"一登" changed since the proposal' }))
  renderWith('/p/s/reference?tab=characters&item=n7')
  const card = await findDetail()
  await userEvent.click(await card.findByRole('button', { name: 'Accept' }))
  expect(await findToast()).toHaveTextContent('"一登" changed since the proposal')
  expect(card.getByRole('button', { name: 'Accept' })).toBeEnabled()
})

test('Reject and Restore go through the proposal routes', async () => {
  mockApi([character({ id: 1, name_jp: '一登', lines: 4 })], [], [], 'v1', { entries: [], proposals: [] }, [familyProposal({ id: 7 })])
  const reject = vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...familyProposal({ id: 7 }), status: 'rejected' })
  renderWith('/p/s/reference?tab=characters&item=n7')
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Reject' }))
  expect(reject).toHaveBeenCalledWith('s', 7)
})

beforeEach(mountToaster)

test.each(['', '&item=p7'])('the name popup and its text survive a late accept that moves to the character (from "%s")', async (item) => {
  mockApi([ichito], [characterProposal({ id: 7, key: '常坂 一登' }, { style: 'Warmer.' })], [], 'v1')
  let resolve: (value: Awaited<ReturnType<typeof api.acceptProposal>>) => void = () => {}
  vi.spyOn(api, 'acceptProposal').mockReturnValue(new Promise((r) => { resolve = r }))
  const router = renderTab(`/p/s/reference?tab=characters${item}`)
  await userEvent.click(await screen.findByRole('button', { name: /^Accept/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Add name' }))
  await userEvent.type(within(screen.getByRole('dialog')).getByLabelText('Japanese'), 'いっくん')
  await act(async () => resolve({ ...characterProposal({ id: 7, key: '常坂 一登' }), status: 'accepted' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c5'), { timeout: 3000 })
  expect(within(screen.getByRole('dialog')).getByLabelText('Japanese')).toHaveValue('いっくん')
})

// A write that is still out ends by opening another row, which closes any form: nothing may be typed until then.
test('Add character waits while a style Accept is out', async () => {
  mockApi([ria, ken], [characterProposal({ id: 7, key: '莉亜' })], [])
  const answer = deferred<Proposal>()
  vi.spyOn(api, 'acceptProposal').mockReturnValue(answer.promise)
  renderTab()
  await userEvent.click(await (await findDetail()).findByRole('button', { name: 'Accept' }))
  const add = within(screen.getByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' })
  expect(add).toBeDisabled()
  await act(async () => answer.resolve(characterProposal({ id: 7, key: '莉亜', status: 'accepted' })))
  await vi.waitFor(() => expect(add).toBeEnabled())
})

test('the fields wait while a new character is saved, and a refused save gives them back with the text', async () => {
  mockApi([ria], [], [])
  const answer = deferred<CharacterOut>()
  vi.spyOn(api, 'createCharacter').mockReturnValue(answer.promise)
  renderTab()
  await loaded()
  await userEvent.click(within(await screen.findByRole('region', { name: 'Characters list' })).getByRole('button', { name: 'Add character' }))
  await userEvent.type(screen.getByLabelText('Japanese name'), '樹')
  await userEvent.click(detail().getByRole('button', { name: 'Add character' }))
  expect(screen.getByLabelText('Notes')).toBeDisabled()
  await act(async () => answer.reject(new api.ApiError(409, { detail: 'No.' })))
  await vi.waitFor(() => expect(screen.getByLabelText('Notes')).toBeEnabled())
  expect(screen.getByLabelText('Japanese name')).toHaveValue('樹')
})

// Text typed on a row that opened by itself (no ?item=): whatever moves the list on would drop it.
const EDIT = 'Edit, then accept'
const typedCases: { what: string; waiting: Proposal[]; press?: string; field: string | RegExp }[] = [
  { what: 'a speaking style', waiting: [characterProposal({ id: 7, key: '莉亜' }, { style: 'Warm.' })], press: EDIT, field: 'Speaking style' },
  { what: 'the English of a person proposal', waiting: [personProposal(31)], press: EDIT, field: 'English' },
  { what: 'a family name', waiting: [familyProposal({ id: 7 })], field: 'Family name' },
  { what: 'a note on two characters', waiting: [identityProposal({ id: 3 })], field: /^Note for 由岐子/ },
  { what: 'a new character on a name row', waiting: [], field: 'Given name' },
]
function serveTyped(waiting: Proposal[]) {
  const names = [personEntry({ id: 20, source_term: 'りあ', target_term: 'Ria', owner_ids: [1], name_kind: 'name' })]
  mockApi([ria, { ...ken, lines: 10 }], [], [], 'v1', { entries: names, proposals: [] })
  vi.spyOn(api, 'getProposals').mockImplementation(async (_slug, kind) => ({ items: waiting.filter((p) => p.kind === kind) }) as unknown as ProposalsOut)
}

test.each(typedCases)('$what stays while a search leaves its row out, and Add character waits', async ({ waiting, press, field }) => {
  serveTyped(waiting)
  const dirty = vi.fn()
  renderWith('/p/s/reference?tab=characters', dirty)
  const card = await findDetail()
  if (press) await userEvent.click(await card.findByRole('button', { name: press }))
  if (waiting.length === 0) await userEvent.selectOptions(await card.findByLabelText('Belongs to'), 'New character…')
  const box = () => card.getByRole('textbox', { name: field })
  const before = (box() as HTMLInputElement).value
  await userEvent.type(box(), 'X')
  expect(dirty).toHaveBeenLastCalledWith(true)
  expect(screen.getByRole('button', { name: 'Add character' })).toBeDisabled()
  await userEvent.type(screen.getByRole('searchbox'), 'Ken')
  expect(screen.queryByRole('button', { name: /莉亜/ })).not.toBeInTheDocument()
  expect(box()).toHaveValue(`${before}X`)
  await userEvent.type(box(), '{Backspace}')
  expect(dirty).toHaveBeenLastCalledWith(false)
  expect(card.queryByRole('textbox', { name: field })).not.toBeInTheDocument() // nothing unsaved: the first match opens
})

test.each([
  ['Accept', familyProposal({ id: 7 }), 'Family name'],
  ['Reject', familyProposal({ id: 7 }), 'Family name'],
  ['Accept', identityProposal({ id: 3 }), /^Note for 由岐子/],
  ['Reject', identityProposal({ id: 3 }), /^Note for 由岐子/],
] as const)('%s with typed text reports it settled before it moves on (%#)', async (name, waiting, field) => {
  serveTyped([waiting])
  vi.spyOn(api, 'acceptProposal').mockResolvedValue({ ...waiting, status: 'accepted' })
  vi.spyOn(api, 'rejectProposal').mockResolvedValue({ ...waiting, status: 'rejected' })
  const calls: string[] = []
  const router = renderWith('/p/s/reference?tab=characters', (d) => calls.push(`dirty:${d}`))
  router.subscribe((state) => calls.push(`url:${state.location.search}`))
  const card = await findDetail()
  await userEvent.type(await card.findByRole('textbox', { name: field }), 'X')
  expect(calls.at(-1)).toBe('dirty:true')
  await userEvent.click(card.getByRole('button', { name }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c1'))
  expect(calls[calls.indexOf('url:?tab=characters&item=c1') - 1]).toBe('dirty:false')
})

test('New character… on a person row counts as unsaved: Edit and Add character wait, and Create moves on settled', async () => {
  const yukiko = personEntry({ id: 21, source_term: '由岐子', target_term: 'Yukiko' })
  const { getCharacters } = mockApi([ichito], [], [], 'v1', { entries: [yukiko], proposals: [] })
  const made = character({ id: 9, name_jp: '由岐子', name_en: 'Yuki', given_en: 'Yuki' })
  vi.spyOn(api, 'createCharacterForEntry').mockImplementation(async () => {
    getCharacters.mockResolvedValue([ichito, made])
    return { character: made } as never
  })
  const calls: string[] = []
  const router = renderWith('/p/s/reference?tab=characters&item=e21', (d) => calls.push(`dirty:${d}`))
  router.subscribe((state) => calls.push(`url:${state.location.search}`))
  const card = await findDetail()
  const edit = await card.findByRole('button', { name: 'Edit' })
  const add = screen.getByRole('button', { name: 'Add character' })
  await userEvent.selectOptions(card.getByLabelText('Belongs to'), 'New character…')
  expect(edit).toBeEnabled() // nothing typed yet
  await userEvent.type(card.getByLabelText('Given name'), 'X')
  expect(calls.at(-1)).toBe('dirty:true')
  expect(edit).toBeDisabled()
  expect(add).toBeDisabled()
  await userEvent.click(card.getByRole('button', { name: 'Cancel' }))
  expect(calls.at(-1)).toBe('dirty:false')
  expect(edit).toBeEnabled()
  expect(add).toBeEnabled()
  await userEvent.selectOptions(card.getByLabelText('Belongs to'), 'New character…')
  await userEvent.type(card.getByLabelText('Given name'), 'X')
  await userEvent.click(card.getByRole('button', { name: 'Create' }))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c9'))
  expect(calls[calls.indexOf('url:?tab=characters&item=c9') - 1]).toBe('dirty:false')
})

test.each(['before the click', 'while the Reject is out'])('Reject on a style keeps a new character typed %s, and stays on its character', async (when) => {
  serveTyped([characterProposal({ id: 7, key: '莉亜' }, { style: 'Warm.' }), characterProposal({ id: 8, key: '健' }, { style: 'Gruff.' })])
  const answer = deferred<Proposal>()
  vi.spyOn(api, 'rejectProposal').mockReturnValue(answer.promise)
  const dirty = vi.fn()
  const router = renderWith('/p/s/reference?tab=characters&item=p7', dirty)
  const card = await findDetail()
  const type = async () => {
    await userEvent.selectOptions(await card.findByLabelText('Belongs to'), 'New character…')
    await userEvent.type(card.getByLabelText('Given name'), 'X')
  }
  if (when === 'before the click') await type()
  await userEvent.click(await card.findByRole('button', { name: 'Reject' }))
  if (when !== 'before the click') await type()
  serveTyped([characterProposal({ id: 8, key: '健' }, { style: 'Gruff.' })])
  await act(async () => answer.resolve({} as Proposal))
  await vi.waitFor(() => expect(router.state.location.search).toBe('?tab=characters&item=c1'))
  await vi.waitFor(() => expect(card.queryByRole('button', { name: 'Reject' })).not.toBeInTheDocument())
  expect(card.getByLabelText('Given name')).toHaveValue('RiaX')
  await vi.waitFor(() => expect(dirty).toHaveBeenLastCalledWith(true))
})
