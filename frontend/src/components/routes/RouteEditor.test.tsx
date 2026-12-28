import { createEvent, fireEvent, render, screen, within } from '@testing-library/react'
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
/** The scripts as they are read: the number of each and its name. */
const shown = () => screen.getAllByRole('listitem').map((row) => `${within(row).getByText(/^\d+$/).textContent} ${within(row).getByRole<HTMLInputElement>('checkbox').labels?.[0].textContent}`)
const row = (name: string) => box(name).closest('li')!
/** Drags a script over the upper or the lower half of another one; every row is 40 px high here. */
function drag(name: string, over: string, half: 'upper' | 'lower') {
  vi.spyOn(row(over), 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 100, 300, 40))
  fireEvent.dragStart(row(name), { dataTransfer: { setData: vi.fn() } })
  const event = createEvent.dragOver(row(over))
  Object.defineProperty(event, 'clientY', { value: half === 'upper' ? 105 : 135 }) // jsdom drops it from a drag event
  fireEvent(row(over), event)
}
const dropLine = () => document.querySelector('[data-drop-line]')
/** The boxes under "Read first": `[x]` is ticked. */
const readFirst = () => within(screen.getByRole('group', { name: 'Read first' })).getAllByRole<HTMLInputElement>('checkbox')
  .map((tick) => `[${tick.checked ? 'x' : ' '}] ${tick.closest('label')?.textContent}`)
const route = (name: string) => toRoutes(last).find((r) => r.name === name)

describe('a route', () => {
  test('its name is edited', async () => {
    renderEditor(NANA)
    const name = screen.getByRole('textbox', { name: 'Name' })
    expect(name).toHaveValue('Nana A')
    await userEvent.type(name, 'B')
    expect(toRoutes(last).map((r) => r.name)).toEqual(['Prologue', 'Nana AB', 'Ran A'])
  })

  test('Read first offers every other route and ticks one of them', async () => {
    renderEditor(NANA)
    expect(readFirst()).toEqual(['[x] Prologue', '[ ] Ran A'])
    await userEvent.click(box('Ran A'))
    expect(route('Nana A')?.before).toEqual(['Prologue', 'Ran A'])
    await userEvent.click(box('Prologue'))
    expect(route('Nana A')?.before).toEqual(['Ran A'])
  })

  test('a tick brings along what that route reads first, and gives it back', async () => {
    renderEditor(RAN)
    await userEvent.click(box('Nana A'))
    expect(readFirst()).toEqual(['[x] Prologue', '[x] Nana A'])
    expect(box('Prologue')).toBeDisabled()
    expect(box('Nana A')).toBeEnabled()
    expect(route('Ran A')?.before).toEqual(['Nana A'])
    await userEvent.click(box('Nana A'))
    expect(readFirst()).toEqual(['[ ] Prologue', '[ ] Nana A'])
    expect(box('Prologue')).toBeEnabled()
  })

  test('a route read after this one is not offered: they would wait for each other', () => {
    renderEditor(PROLOGUE, { routes: [...ROUTES.slice(0, 2), { ...ROUTES[2], before: ['Nana A'] }, { name: 'Side', before: [], scripts: [] }] })
    expect(readFirst()).toEqual(['[ ] Side'])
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
    expect(shown()).toEqual(['1 nana_a_01', '2 nana_a_02', '3 nana_a_03'])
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

  test('one is dragged before or after another, with a line where it would go', () => {
    renderEditor(NANA)
    drag('nana_a_01', 'nana_a_03', 'lower')
    expect(row('nana_a_03')).toContainElement(dropLine() as HTMLElement)
    fireEvent.drop(row('nana_a_03'))
    fireEvent.dragEnd(row('nana_a_01'))
    expect(route('Nana A')?.scripts).toEqual([3, 4, 2])
    expect(dropLine()).toBeNull()

    drag('nana_a_01', 'nana_a_02', 'upper')
    fireEvent.drop(row('nana_a_02'))
    fireEvent.dragEnd(row('nana_a_01'))
    expect(route('Nana A')?.scripts).toEqual([2, 3, 4])

    drag('nana_a_01', 'nana_a_03', 'upper')
    fireEvent.drop(row('nana_a_03'))
    fireEvent.dragEnd(row('nana_a_01'))
    expect(route('Nana A')?.scripts).toEqual([3, 2, 4])
    expect(shown()).toEqual(['1 nana_a_02', '2 nana_a_01', '3 nana_a_03'])
  })

  test('one dragged back beside its own place, or away from the list, stays', () => {
    renderEditor(NANA)
    const before = last
    drag('nana_a_02', 'nana_a_01', 'lower')
    expect(dropLine()).toBeNull()
    fireEvent.drop(row('nana_a_01'))
    fireEvent.dragEnd(row('nana_a_02'))
    expect(last).toBe(before)

    drag('nana_a_02', 'nana_a_01', 'upper')
    expect(dropLine()).not.toBeNull()
    fireEvent.dragLeave(row('nana_a_01').parentElement!, { relatedTarget: document.body })
    expect(dropLine()).toBeNull()
    fireEvent.dragEnd(row('nana_a_02'))
    expect(last).toBe(before)
  })

  test('one dropped in the room below the last one goes to the end', () => {
    renderEditor(NANA)
    const list = row('nana_a_01').parentElement!
    vi.spyOn(list, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 100, 300, 136))
    fireEvent.dragStart(row('nana_a_01'), { dataTransfer: { setData: vi.fn() } })
    const event = createEvent.dragOver(list)
    Object.defineProperty(event, 'clientY', { value: 230 })
    fireEvent(list, event)
    expect(row('nana_a_03')).toContainElement(dropLine() as HTMLElement)
    fireEvent.drop(list)
    expect(route('Nana A')?.scripts).toEqual([3, 4, 2])
  })

  test('something else dragged over the list is not taken', () => {
    renderEditor(NANA)
    expect(fireEvent.dragOver(row('nana_a_01'))).toBe(true) // not prevented, so it cannot be dropped here
    expect(dropLine()).toBeNull()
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
    expect(shown()).toEqual(['1 nana_a_02'])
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

  test('the box above them ticks and unticks every script, and shows when only some are ticked', async () => {
    const { onEmptied } = renderEditor(NANA)
    await userEvent.click(box('nana_a_02'))
    expect(box('Select all 3 scripts')).toBePartiallyChecked()
    await userEvent.click(box('Select all 3 scripts'))
    expect(box('Select all 3 scripts')).toBeChecked()
    expect(box('Select all 3 scripts')).not.toBePartiallyChecked()
    await userEvent.click(box('Select all 3 scripts'))
    expect(screen.queryByRole('button', { name: 'Move' })).not.toBeInTheDocument()
    await userEvent.click(box('Select all 3 scripts'))
    expect(onEmptied).not.toHaveBeenCalled()
    await userEvent.click(button('Move'))
    expect(route('Prologue')?.scripts).toEqual([1, 2, 3, 4])
    expect(onEmptied).toHaveBeenCalledTimes(1) // no script is left to hold the focus
  })

  test('a route without scripts has no box above them', () => {
    renderEditor(RAN)
    expect(screen.queryByRole('checkbox', { name: /Select all/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })
})

describe('Not in a route', () => {
  test('has its scripts and nothing of a route', async () => {
    renderEditor(null)
    expect(screen.getByRole('heading', { name: 'Not in a route' })).toBeInTheDocument()
    expect(shown()).toEqual(['1 extra'])
    expect(row('extra')).not.toHaveAttribute('draggable', 'true')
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
