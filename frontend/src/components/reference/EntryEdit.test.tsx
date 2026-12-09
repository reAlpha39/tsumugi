import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import * as api from '../../services/api'
import { entry } from './entryFixtures'
import { EntryEdit, exclusionsOf, type EntryEditProps } from './EntryEdit'

function setup(over: Partial<EntryEditProps> = {}) {
  const props: EntryEditProps = {
    slug: 's', entry: { ...entry({ id: 1, source_exclusions: ['常連さんたち'] }) }, busy: false, error: null,
    onSave: vi.fn(), onCancel: vi.fn(), onFormsChanged: vi.fn(), onDirtyChange: vi.fn(), ...over,
  }
  const view = render(<EntryEdit {...props} />)
  return { props, ...view }
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'getTermNotes').mockResolvedValue([])
})

test('Edit shows the six fields with the spec placeholder, and Cancel and Save entry', () => {
  setup()
  for (const label of ['Japanese', 'English', 'Category', 'Kind', 'Note', 'Excluded phrases']) expect(screen.getByLabelText(label)).toBeInTheDocument()
  expect(screen.getByLabelText('Excluded phrases')).toHaveAttribute('placeholder', 'Longer phrases this term must not match, comma-separated')
  expect(screen.getByLabelText('Excluded phrases')).toHaveValue('常連さんたち')
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save entry' })).toBeInTheDocument()
})

test('Save entry sends the edited body with exclusions split on commas', async () => {
  const { props } = setup()
  const field = screen.getByLabelText('Excluded phrases')
  await userEvent.clear(field)
  await userEvent.type(field, '常連さんたち, 常連さん方')
  await userEvent.click(screen.getByRole('button', { name: 'Save entry' }))
  expect(props.onSave).toHaveBeenCalledWith(expect.objectContaining({
    source_term: '常連さん', target_term: 'regular', category: 'concept', kind: 'fixed', notes: '',
    source_exclusions: ['常連さんたち', '常連さん方'],
  }))
})

test('a flexible entry shows the forms editor under the fields', async () => {
  setup({ entry: entry({ id: 1, kind: 'flexible' }) })
  expect(await screen.findByLabelText('New form')).toBeInTheDocument()
})

test('a fixed entry and a new term show no forms editor', () => {
  const { unmount } = setup()
  expect(screen.queryByLabelText('New form')).not.toBeInTheDocument()
  unmount()
  setup({ entry: null })
  expect(screen.queryByLabelText('New form')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Japanese')).toHaveValue('')
})

test('it reports dirty once something differs, and clean again when put back', async () => {
  const { props } = setup()
  const report = props.onDirtyChange as ReturnType<typeof vi.fn>
  expect(report).toHaveBeenLastCalledWith(false)
  await userEvent.type(screen.getByLabelText('English'), 's')
  expect(report).toHaveBeenLastCalledWith(true)
  await userEvent.type(screen.getByLabelText('English'), '{Backspace}')
  expect(report).toHaveBeenLastCalledWith(false)
})

test('a re-read entry does not reset the typed text', async () => {
  const { props, rerender } = setup()
  await userEvent.type(screen.getByLabelText('English'), 'XYZ')
  rerender(<EntryEdit {...props} entry={{ ...props.entry!, target_term: 'patron' }} />)
  expect(screen.getByLabelText('English')).toHaveValue('regularXYZ')
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true)
})

test('it shows the error and disables Save entry while busy', () => {
  setup({ busy: true, error: 'Could not save the change.' })
  expect(screen.getByRole('alert')).toHaveTextContent('Could not save the change.')
  expect(screen.getByRole('button', { name: 'Save entry' })).toBeDisabled()
})

test('exclusionsOf trims, drops empties and dedupes', () => {
  expect(exclusionsOf(' 常連さんたち ,, 常連さん方\n常連さんたち\n')).toEqual(['常連さんたち', '常連さん方'])
  expect(exclusionsOf('')).toEqual([])
})

test('the category select offers person', () => {
  setup()
  expect(screen.getByRole('option', { name: 'person' })).toBeInTheDocument()
})
