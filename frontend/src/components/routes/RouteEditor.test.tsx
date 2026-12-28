import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import type { FileOut, StoryRoute } from '../../types'
import { FILES, ROUTES } from './routeFixtures'
import { RouteEditor } from './RouteEditor'
import { makeDraft, toRoutes, type DraftRoute } from './routesDraft'

const [PROLOGUE, NANA, RAN] = [0, 1, 2]
let last: DraftRoute[] = [] // what the editor handed to its page

function Harness({ selected, routes, files, onDelete, onEmptied }: {
  selected: number | null
  routes: StoryRoute[]
  files: FileOut[]
  onDelete: () => void
  onEmptied: () => void
}) {
  const [draft, setDraft] = useState(() => makeDraft(routes, files))
  const [ticked, setTicked] = useState<ReadonlySet<number>>(new Set())
  return (
    <RouteEditor
      draft={draft} files={files} selected={selected} ticked={ticked}
      onChange={(next) => { last = next; setDraft(next) }} onTick={setTicked} onDelete={onDelete} onEmptied={onEmptied}
    />
  )
}

function renderEditor(selected: number | null, { routes = ROUTES, files = FILES } = {}) {
  const onDelete = vi.fn()
  const onEmptied = vi.fn()
  last = makeDraft(routes, files)
  render(<Harness {...{ selected, routes, files, onDelete, onEmptied }} />)
  return { onDelete, onEmptied }
}
const box = (name: string) => screen.getByRole('checkbox', { name })
const button = (name: string) => screen.getByRole('button', { name })
const shown = () => screen.getAllByRole('listitem').map((row) => within(row).getByRole('checkbox').closest('label')?.textContent)
const route = (name: string) => toRoutes(last).find((r) => r.name === name)

describe('a route', () => {
  test('its name is edited', async () => {
    renderEditor(NANA)
    const name = screen.getByRole('textbox', { name: 'Name' })
    expect(name).toHaveValue('Nana A')
    await userEvent.type(name, 'B')
    expect(toRoutes(last).map((r) => r.name)).toEqual(['Prologue', 'Nana AB', 'Ran A'])
  })

  test('it moves up and down in the story, and stops at the ends without losing the focus', async () => {
    renderEditor(NANA)
    await userEvent.click(button('Move Nana A up'))
    expect(last.map((r) => r.name)).toEqual(['Nana A', 'Prologue', 'Ran A'])
    expect(button('Move Nana A up')).toHaveAttribute('aria-disabled', 'true')
    expect(button('Move Nana A up')).not.toHaveAttribute('disabled')
    expect(button('Move Nana A up')).toHaveFocus()
    await userEvent.click(button('Move Nana A up'))
    expect(last.map((r) => r.name)).toEqual(['Nana A', 'Prologue', 'Ran A'])
    await userEvent.click(button('Move Nana A down'))
    await userEvent.click(button('Move Nana A down'))
    expect(last.map((r) => r.name)).toEqual(['Prologue', 'Ran A', 'Nana A'])
    expect(button('Move Nana A down')).toHaveAttribute('aria-disabled', 'true')
    expect(button('Move Nana A up')).not.toHaveAttribute('aria-disabled')
  })

  test('Read first offers every other route and ticks one of them', async () => {
    renderEditor(NANA)
    const first = within(screen.getByRole('group', { name: 'Read first' }))
    expect(first.getAllByRole('checkbox').map((b) => b.closest('label')?.textContent)).toEqual(['Prologue', 'Ran A'])
    expect(first.getByRole('checkbox', { name: 'Prologue' })).toBeChecked()
    await userEvent.click(first.getByRole('checkbox', { name: 'Ran A' }))
    expect(route('Nana A')?.before).toEqual(['Prologue', 'Ran A'])
    await userEvent.click(first.getByRole('checkbox', { name: 'Prologue' }))
    expect(route('Nana A')?.before).toEqual(['Ran A'])
  })

  test('the only route has nothing to read first', () => {
    renderEditor(PROLOGUE, { routes: [ROUTES[0]] })
    expect(screen.getByRole('textbox', { name: 'Name' })).toBeInTheDocument()
    expect(screen.queryByText('Read first')).not.toBeInTheDocument()
  })

  test('Delete route asks nothing', async () => {
    const { onDelete } = renderEditor(NANA)
    await userEvent.click(button('Delete route'))
    expect(onDelete).toHaveBeenCalledTimes(1)
  })
})

describe('the scripts of a route', () => {
  test('stand in reading order with their lines', () => {
    renderEditor(NANA)
    expect(shown()).toEqual(['nana_a_01', 'nana_a_02', 'nana_a_03'])
    expect(screen.getByText('312 lines')).toBeInTheDocument()
    expect(screen.getByText('1 line')).toBeInTheDocument()
  })

  test('one moves up and down, and stops at the ends', async () => {
    renderEditor(NANA)
    expect(button('Move nana_a_01 up')).toHaveAttribute('aria-disabled', 'true')
    expect(button('Move nana_a_03 down')).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(button('Move nana_a_03 up'))
    expect(route('Nana A')?.scripts).toEqual([2, 4, 3])
    expect(button('Move nana_a_03 up')).toHaveFocus()
    await userEvent.click(button('Move nana_a_01 down'))
    expect(route('Nana A')?.scripts).toEqual([4, 2, 3])
  })

  test('only ticked ones can be moved to another route, to its end and in their order', async () => {
    renderEditor(NANA)
    expect(screen.queryByRole('button', { name: 'Move' })).not.toBeInTheDocument()
    await userEvent.click(box('nana_a_03'))
    expect(screen.getByRole('combobox', { name: 'Move 1 script to' })).toBeInTheDocument()
    await userEvent.click(box('nana_a_01'))
    const to = screen.getByRole('combobox', { name: 'Move 2 scripts to' })
    expect(within(to).getAllByRole('option').map((o) => o.textContent)).toEqual(['Prologue', 'Ran A', 'Not in a route'])
    await userEvent.selectOptions(to, 'Prologue')
    await userEvent.click(button('Move'))
    expect(route('Prologue')?.scripts).toEqual([1, 2, 4])
    expect(shown()).toEqual(['nana_a_02'])
    expect(screen.queryByRole('button', { name: 'Move' })).not.toBeInTheDocument()
  })

  test('they can be taken out of every route', async () => {
    renderEditor(NANA)
    await userEvent.click(box('nana_a_02'))
    await userEvent.selectOptions(screen.getByRole('combobox'), 'Not in a route')
    await userEvent.click(button('Move'))
    expect(toRoutes(last).map((r) => r.scripts)).toEqual([[1], [2, 4], []])
  })

  test('after a move the focus is on the next script, on the last one at the end', async () => {
    renderEditor(NANA)
    await userEvent.click(box('nana_a_01'))
    await userEvent.click(button('Move'))
    expect(box('nana_a_02')).toHaveFocus()
    await userEvent.click(box('nana_a_03'))
    await userEvent.click(button('Move'))
    expect(box('nana_a_02')).toHaveFocus()
  })

  test('Select all ticks and unticks every script, and shows when only some are ticked', async () => {
    const { onEmptied } = renderEditor(NANA)
    await userEvent.click(box('nana_a_02'))
    expect(box('Select all')).toBePartiallyChecked()
    await userEvent.click(box('Select all'))
    expect(box('Select all')).toBeChecked()
    expect(box('Select all')).not.toBePartiallyChecked()
    await userEvent.click(box('Select all'))
    expect(screen.queryByRole('button', { name: 'Move' })).not.toBeInTheDocument()
    await userEvent.click(box('Select all'))
    expect(onEmptied).not.toHaveBeenCalled()
    await userEvent.click(button('Move'))
    expect(route('Prologue')?.scripts).toEqual([1, 2, 3, 4])
    expect(onEmptied).toHaveBeenCalledTimes(1) // no script is left to hold the focus
  })

  test('a route without scripts has no Select all', () => {
    renderEditor(RAN)
    expect(screen.queryByRole('checkbox', { name: 'Select all' })).not.toBeInTheDocument()
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })
})

describe('Not in a route', () => {
  test('has its scripts and nothing of a route', async () => {
    renderEditor(null)
    expect(screen.getByRole('heading', { name: 'Not in a route' })).toBeInTheDocument()
    expect(shown()).toEqual(['extra'])
    expect(screen.queryByRole('textbox', { name: 'Name' })).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Read first' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    await userEvent.click(box('extra'))
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['Prologue', 'Nana A', 'Ran A'])
    await userEvent.click(button('Move'))
    expect(route('Prologue')?.scripts).toEqual([1, 5])
  })

  test('with no routes there is nowhere to move a script, so none can be ticked', () => {
    renderEditor(null, { routes: [] })
    expect(screen.getAllByRole('listitem')).toHaveLength(5)
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  })
})
