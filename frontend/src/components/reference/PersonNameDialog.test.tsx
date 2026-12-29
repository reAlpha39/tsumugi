import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import type { GlossaryOut } from '../../types'
import { findToast, mountToaster, toastTone } from '../../test/toast'
import { character } from './characterFixtures'
import { entry } from './entryFixtures'
import { PersonNameDialog, type PersonNameDialogProps } from './PersonNameDialog'

const ichito = character({ id: 1, name_jp: '常坂 一登' })
const row = (over: Partial<GlossaryOut> = {}) => entry({ category: 'person', notes: '', source_exclusions: [], ...over })
const ichitoKun = row({ id: 4, source_term: '一登くん', target_term: 'Ichito-kun', owner_ids: [1] })

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
  mountToaster()
})

function setup(over: Partial<PersonNameDialogProps> = {}) {
  const props: PersonNameDialogProps = {
    slug: 's', character: ichito, entry: null, onSaved: vi.fn(), onClose: vi.fn(), onFormsChanged: vi.fn(), ...over,
  }
  const view = render(<PersonNameDialog {...props} />)
  return { props, ...view }
}

const japanese = () => screen.getByLabelText('Japanese')
const english = () => screen.getByLabelText('English')
const click = (name: string) => userEvent.click(screen.getByRole('button', { name }))

async function add(source: string, target: string) {
  await userEvent.type(japanese(), source)
  await userEvent.type(english(), target)
  await click('Add name')
}

async function retype(field: HTMLElement, value: string) {
  await userEvent.clear(field)
  await userEvent.type(field, value)
}

test('add: a term the character already owns by name is created without a link', async () => {
  const create = vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue(row({ id: 9, owner_ids: [1, 2] }))
  const update = vi.spyOn(api, 'updateGlossaryEntry')
  const { props } = setup()
  await add('常坂', 'Tokisaka')
  expect(create).toHaveBeenCalledWith('s', { source_term: '常坂', target_term: 'Tokisaka', category: 'person', kind: 'fixed', notes: '', source_exclusions: [] })
  expect(update).not.toHaveBeenCalled()
  expect(props.onSaved).toHaveBeenCalledTimes(1)
})

test('add: a nickname nobody owns is linked to the character', async () => {
  vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue(row({ id: 9, owner_ids: [] }))
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(row({ id: 9, owner_ids: [1] }))
  const { props } = setup()
  await add('いっくん', 'Ikkun')
  expect(update).toHaveBeenCalledWith('s', 9, { character_id: 1 })
  expect(props.onSaved).toHaveBeenCalledTimes(1)
})

test('a failed link closes the popup and says the row was saved', async () => {
  vi.spyOn(api, 'createGlossaryEntry').mockResolvedValue(row({ id: 9, owner_ids: [] }))
  vi.spyOn(api, 'updateGlossaryEntry').mockRejectedValue(new api.ApiError(422, { detail: 'no' }))
  const { props } = setup()
  await add('いっくん', 'Ikkun')
  expect(await findToast()).toHaveTextContent('Saved, but the name could not be linked to 常坂 一登.')
  expect(toastTone()).toBe('warning')
  expect(props.onSaved).toHaveBeenCalledTimes(1)
})

test('a refused save keeps the popup and its text', async () => {
  vi.spyOn(api, 'createGlossaryEntry').mockRejectedValue(new api.ApiError(409, { detail: '"常坂" is already in the glossary' }))
  const { props } = setup()
  await add('常坂', 'Tokisaka')
  expect(await findToast()).toHaveTextContent('"常坂" is already in the glossary')
  expect(props.onSaved).not.toHaveBeenCalled()
  expect(japanese()).toHaveValue('常坂')
  expect(screen.getByRole('button', { name: 'Add name' })).toBeEnabled()
})

test('the fields are disabled while a save runs, and enabled with their text after a refusal', async () => {
  let refuse: (err: unknown) => void = () => {}
  vi.spyOn(api, 'createGlossaryEntry').mockReturnValue(new Promise((_, reject) => { refuse = reject }))
  setup()
  await add('常坂', 'Tokisaka')
  expect(japanese()).toBeDisabled()
  await act(async () => refuse(new api.ApiError(409, { detail: 'taken' })))
  expect(japanese()).toBeEnabled()
  expect(japanese()).toHaveValue('常坂')
  expect(screen.getByRole('dialog')).toContainElement(document.activeElement as HTMLElement)
})

test('edit: fields are filled and Save sends the exact body', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue(ichitoKun)
  const create = vi.spyOn(api, 'createGlossaryEntry')
  const { props } = setup({ entry: ichitoKun })
  expect(japanese()).toHaveValue('一登くん')
  expect(english()).toHaveValue('Ichito-kun')
  await retype(english(), 'Icchi-kun')
  await click('Save')
  expect(update).toHaveBeenCalledTimes(1)
  expect(update).toHaveBeenCalledWith('s', 4, { source_term: '一登くん', target_term: 'Icchi-kun', category: 'person', kind: 'fixed', notes: '', source_exclusions: [] })
  expect(create).not.toHaveBeenCalled()
  expect(props.onSaved).toHaveBeenCalledTimes(1)
  expect(await findToast()).toHaveTextContent('Name saved.')
})

test('edit: a row that lost its owner is linked back', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...ichitoKun, owner_ids: [] })
  setup({ entry: ichitoKun })
  await click('Save')
  expect(update).toHaveBeenCalledTimes(2)
  expect(update).toHaveBeenLastCalledWith('s', 4, { character_id: 1 })
})

test('edit: a row moved to another category is not linked', async () => {
  const update = vi.spyOn(api, 'updateGlossaryEntry').mockResolvedValue({ ...ichitoKun, category: 'other', owner_ids: [] })
  const { props } = setup({ entry: ichitoKun })
  await userEvent.selectOptions(screen.getByLabelText('Category'), 'other')
  await click('Save')
  expect(update).toHaveBeenCalledTimes(1)
  expect(props.onSaved).toHaveBeenCalledTimes(1)
})

test('Category shows in edit only', () => {
  const { unmount } = setup()
  expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()
  unmount()
  setup({ entry: ichitoKun })
  expect(screen.getByLabelText('Category')).toHaveValue('person')
})

test('headings and buttons', () => {
  const { unmount } = setup()
  expect(screen.getByRole('dialog', { name: 'New name for 常坂 一登' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add name' })).toBeInTheDocument()
  expect(japanese()).toHaveFocus()
  unmount()
  setup({ entry: ichitoKun })
  expect(screen.getByRole('dialog', { name: 'Edit 一登くん' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()
})

test('the save button waits for Japanese and English', async () => {
  setup()
  const save = screen.getByRole('button', { name: 'Add name' })
  expect(save).toBeDisabled()
  await userEvent.type(japanese(), '常坂')
  await userEvent.type(english(), '  ')
  expect(save).toBeDisabled()
  await retype(english(), 'Tokisaka')
  expect(save).toBeEnabled()
  await retype(japanese(), '  ')
  expect(save).toBeDisabled()
})

test('unsaved text in New form blocks Save and makes Escape ask', async () => {
  const onDirtyChange = vi.fn()
  const { props } = setup({ entry: { ...ichitoKun, kind: 'flexible' }, onDirtyChange })
  await userEvent.type(await screen.findByLabelText('New form'), 'Icchan')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(onDirtyChange).toHaveBeenLastCalledWith(true)
  await userEvent.keyboard('{Escape}')
  expect(screen.getByText('Discard changes?')).toBeInTheDocument()
  expect(props.onClose).not.toHaveBeenCalled()
})

test('a re-read entry does not reset the text', async () => {
  const { props, rerender } = setup({ entry: ichitoKun })
  await retype(english(), 'Icchi-kun')
  rerender(<PersonNameDialog {...props} entry={{ ...ichitoKun, target_term: 'Ichito' }} />)
  expect(english()).toHaveValue('Icchi-kun')
})
