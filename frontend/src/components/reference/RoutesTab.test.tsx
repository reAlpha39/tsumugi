import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { ReferencePage } from '../../pages/ReferencePage'
import * as api from '../../services/api'
import { renderWithDataRouter } from '../../test/dataRouter'
import { deferred } from '../../test/deferred'
import { prepareJob, project, referenceState } from '../../test/factories'
import { loaded } from '../../test/loaded'
import { findToast, mountToaster, toastTone } from '../../test/toast'
import type { OrderCheck, StoryRoute } from '../../types'
import { FILES, ROUTES } from '../routes/routeFixtures'

vi.mock('./GlossaryTab', () => ({ GlossaryTab: () => <div>The glossary</div> }))

const STATE = referenceState()

const SUGGESTED: StoryRoute[] = [
  { name: 'Common', before: [], scripts: [5] },
  { name: 'Nana', before: ['Common'], scripts: [2, 3, 4] },
]

beforeEach(mountToaster)

const open = () => renderWithDataRouter(
  <Routes>
    <Route path="/p/:slug/reference" element={<ReferencePage slug="s" />} />
    <Route path="/p/:slug/overview" element={<div>Overview</div>} />
  </Routes>,
  '/p/s/reference?tab=routes',
)

async function renderPage(routes: StoryRoute[] = ROUTES, files = FILES, state = STATE) {
  vi.spyOn(api, 'getReferenceState').mockResolvedValue(state)
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { routes }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files)
  const { router } = open()
  await loaded()
  return router
}

const button = (name: string) => screen.getByRole('button', { name })
const title = () => screen.getByRole('heading', { level: 1, name: 'Routes' })
/** Whether an element is out of reach while a request is out. */
const isLocked = (element: HTMLElement) => element.closest('[inert]') !== null
const list = () => within(screen.getByRole('region', { name: 'Route list' }))
const cards = () => list().queryAllByRole('listitem').map((card) => within(card).getAllByRole('button')[0].firstElementChild?.textContent)
const selected = () => list().getAllByRole('button').find((card) => card.getAttribute('aria-current') === 'true')
const pick = (name: string) => userEvent.click(list().getByRole('button', { name: new RegExp(`^${name}`) }))
const nameField = () => screen.getByRole('textbox', { name: 'Route name' })
/** The routes listed as read before the selected one. */
const readBefore = () => screen.queryAllByRole('button', { name: /^Remove / }).map((remove) => remove.getAttribute('aria-label')?.slice('Remove '.length))
const addBefore = async (name: string) => {
  await userEvent.selectOptions(screen.getByRole('combobox', { name: /^Route to read before/ }), name)
  await userEvent.click(button('Add'))
}
const deleteRoute = async () => {
  await userEvent.click(button('Delete route'))
  await userEvent.click(button('Confirm delete'))
}
const expectUnsaved = (unsaved: boolean) => {
  for (const name of ['Save', 'Discard']) {
    expect(button(name)).not.toHaveAttribute('disabled') // the focus would fall off a natively disabled button
    if (unsaved) expect(button(name)).not.toHaveAttribute('aria-disabled')
    else expect(button(name)).toHaveAttribute('aria-disabled', 'true')
  }
}

test('Routes has its own title and opens on the first route', async () => {
  await renderPage()
  expect(title()).toBeInTheDocument()
  expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
  expect(selected()).toHaveTextContent('Prologue')
  expect(nameField()).toHaveValue('Prologue')
  expectUnsaved(false)
})

test('a project without routes shows its scripts under Not in a route', async () => {
  await renderPage([])
  expect(cards()).toEqual([])
  expect(selected()).toHaveTextContent('Not in a route5 scripts, 3,343 lines')
  expect(screen.getByText('nana_a_01')).toBeInTheDocument()
})

test('a script no route holds, such as a new one, shows under Not in a route', async () => {
  await renderPage(ROUTES, [...FILES, { ...FILES[4], id: 6, relative_path: 'after_story.ks.scn' }])
  await pick('Not in a route')
  expect(screen.getAllByRole('listitem').map((row) => row.textContent)).toEqual(expect.arrayContaining(['after_story40 lines', 'extra40 lines']))
})

test('a script that left the project is no unsaved edit', async () => {
  await renderPage([{ ...ROUTES[1], before: [], scripts: [2, 99, 3] }])
  expect(selected()).toHaveTextContent('610 lines')
  expectUnsaved(false)
})

test('says so when the scripts cannot be read', async () => {
  vi.spyOn(api, 'getReferenceState').mockResolvedValue(STATE)
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getFiles').mockRejectedValue(new Error('down'))
  open()
  const notice = await screen.findByText('Could not load the routes.')
  expect(title().compareDocumentPosition(notice)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(screen.queryByRole('button', { name: 'Add route' })).not.toBeInTheDocument()
})

test('a Reference state that fails to load does not stand above the title', async () => {
  vi.spyOn(api, 'getReferenceState').mockRejectedValue(new Error('down'))
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { routes: ROUTES }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(FILES)
  open()
  await loaded()
  expect(screen.queryByText('Could not load Reference.')).not.toBeInTheDocument()
})

describe('editing', () => {
  test('Add route makes an empty route that depends on nothing, selects it and is ready for its name', async () => {
    await renderPage()
    await userEvent.click(button('Add route'))
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Unnamed'])
    expect(selected()).toHaveTextContent('Unnamed')
    expect(nameField()).toHaveFocus()
    await userEvent.keyboard('Tukiko')
    expect(selected()).toHaveTextContent('Tukiko')
    expect(readBefore()).toEqual([])
    expectUnsaved(true)
  })

  test('the plus on a card makes a route that reads that one first', async () => {
    await renderPage()
    await userEvent.click(button('Add a route after Prologue'))
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Unnamed', 'Ran A'])
    expect(nameField()).toHaveFocus()
    expect(readBefore()).toEqual(['Prologue'])
  })

  test('Delete route selects the one before it, gives it the focus and frees the scripts', async () => {
    await renderPage()
    await pick('Nana A')
    await deleteRoute()
    expect(cards()).toEqual(['Prologue', 'Ran A'])
    expect(selected()).toHaveTextContent('Prologue')
    expect(selected()).toHaveFocus()
    await deleteRoute() // nothing before it: the first one left
    expect(selected()).toHaveTextContent('Ran A')
    await deleteRoute() // the only one
    expect(selected()).toHaveTextContent('Not in a route5 scripts, 3,343 lines')
    expect(selected()).toHaveFocus()
  })

  test('ticks are gone when another route is selected', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.click(screen.getByRole('checkbox', { name: 'nana_a_01' }))
    await pick('Prologue')
    await pick('Nana A')
    expect(screen.getByRole('checkbox', { name: 'nana_a_01' })).not.toBeChecked()
  })

  test('the focus goes to the selected card when the last script leaves the route', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Select all 1 script' }))
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Move 1 script to' }), 'Nana A')
    await userEvent.click(button('Move'))
    expect(selected()).toHaveTextContent('Prologue')
    expect(selected()).toHaveFocus()
    expect(list().getByRole('button', { name: /^Nana A/ })).toHaveTextContent('3,303 lines')
  })
})

describe('Save and Discard', () => {
  test('nothing is sent before Save, and Save sends the whole list', async () => {
    const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_, body) => project({}, { routes: body.routes }))
    await renderPage()
    await userEvent.type(nameField(), ' 1')
    expect(update).not.toHaveBeenCalled()
    await userEvent.click(button('Save'))
    expect(update).toHaveBeenCalledExactlyOnceWith('s', { routes: [
      { name: 'Prologue 1', before: [], scripts: [1] },
      { name: 'Nana A', before: ['Prologue 1'], scripts: [2, 3, 4] },
      ROUTES[2],
    ] })
    expect(await findToast()).toHaveTextContent('Saved.')
    expectUnsaved(false)
    expect(button('Save')).toHaveFocus()
    await userEvent.type(nameField(), '2')
    expectUnsaved(true)
  })

  test('after a Save the page shows what the server answered, with the same route selected', async () => {
    vi.spyOn(api, 'updateProject').mockResolvedValue(project({}, { routes: [{ ...ROUTES[0], name: 'Trimmed' }, { ...ROUTES[1], before: ['Trimmed'] }, ROUTES[2]] }))
    await renderPage()
    await userEvent.type(nameField(), '  ')
    await userEvent.click(button('Save'))
    await waitFor(() => expect(nameField()).toHaveValue('Trimmed'))
    expect(cards()).toEqual(['Trimmed', 'Nana A', 'Ran A'])
    expect(selected()).toHaveTextContent('Trimmed')
    expectUnsaved(false)
  })

  test('a refused Save shows the text of the server and keeps the edits', async () => {
    vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'Two routes are named "Nana A".' }))
    await renderPage()
    await userEvent.clear(nameField())
    await userEvent.type(nameField(), 'Nana A')
    await userEvent.click(button('Save'))
    expect(await findToast()).toHaveTextContent('Two routes are named "Nana A".')
    expect(cards()).toEqual(['Nana A', 'Nana A', 'Ran A'])
    expectUnsaved(true)
    expect(button('Save')).toHaveFocus()
  })

  test('without unsaved edits neither button does anything', async () => {
    const update = vi.spyOn(api, 'updateProject')
    await renderPage()
    await userEvent.click(button('Save'))
    await userEvent.click(button('Discard'))
    expect(update).not.toHaveBeenCalled()
  })

  test('while a Save is out the page takes no edit that the answer would undo', async () => {
    const answer = deferred<Awaited<ReturnType<typeof api.updateProject>>>()
    const update = vi.spyOn(api, 'updateProject').mockReturnValue(answer.promise)
    await renderPage()
    await userEvent.type(nameField(), '1')
    await userEvent.click(button('Save'))
    expect(isLocked(nameField())).toBe(true)
    expect(isLocked(button('Add route'))).toBe(true)
    expect(isLocked(button('Save'))).toBe(false)
    expect(isLocked(button('Group scripts'))).toBe(false)
    expect(button('Save')).toHaveFocus()
    await userEvent.click(button('Save'))
    await userEvent.click(button('Discard'))
    await userEvent.click(button('Add route'))
    await userEvent.click(button('Group scripts'))
    expect(update).toHaveBeenCalledTimes(1)
    expect(cards()).toEqual(['Prologue1', 'Nana A', 'Ran A'])
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await act(async () => answer.resolve(project({}, { routes: [{ ...ROUTES[0], name: 'Prologue1' }, ...ROUTES.slice(1)] })))
    expect(isLocked(nameField())).toBe(false)
  })

  test('a Save has the Reference state read again, but not the routes; a refused one has neither', async () => {
    vi.spyOn(api, 'updateProject').mockRejectedValueOnce(new api.ApiError(422, { detail: 'No.' }))
      .mockImplementation(async (_, body) => project({}, { routes: body.routes }))
    await renderPage()
    await userEvent.type(nameField(), '1')
    await userEvent.click(button('Save'))
    await findToast()
    expect(api.getReferenceState).toHaveBeenCalledTimes(1)
    await userEvent.click(button('Save'))
    await waitFor(() => expect(api.getReferenceState).toHaveBeenCalledTimes(2))
    expect(api.getProject).toHaveBeenCalledTimes(1)
    expect(api.getFiles).toHaveBeenCalledTimes(1)
  })

  test('an edit taken back by hand is no unsaved edit', async () => {
    await renderPage()
    await pick('Ran A')
    await addBefore('Nana A')
    expectUnsaved(true)
    await userEvent.click(button('Remove Nana A'))
    expectUnsaved(false)
  })

  test('Discard brings back the saved routes and keeps the focus', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.type(nameField(), 'x')
    await deleteRoute()
    await userEvent.click(button('Add route'))
    await userEvent.click(button('Discard'))
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
    expect(button('Discard')).toHaveFocus()
    expectUnsaved(false)
    await pick('Nana A')
    expect(nameField()).toHaveValue('Nana A')
  })

  test('leaving asks only with unsaved edits, and Stay keeps them', async () => {
    const router = await renderPage()
    await userEvent.type(nameField(), 'x')
    await act(() => router.navigate('/p/s/overview'))
    await userEvent.click(within(screen.getByRole('alertdialog', { name: 'Discard unsaved changes?' })).getByRole('button', { name: 'Stay' }))
    expect(nameField()).toHaveValue('Prologuex')
    await userEvent.click(button('Discard'))
    await act(() => router.navigate('/p/s/overview'))
    expect(await screen.findByText('Overview')).toBeInTheDocument()
  })
})

describe('Group scripts', () => {
  const suggest = (routes: StoryRoute[]) => vi.spyOn(api, 'suggestRoutes').mockResolvedValue({ routes })

  test('without routes it fills the page at once, as unsaved edits', async () => {
    const asked = suggest(SUGGESTED)
    const update = vi.spyOn(api, 'updateProject')
    await renderPage([])
    await userEvent.click(button('Group scripts'))
    await waitFor(() => expect(cards()).toEqual(['Common', 'Nana']))
    expect(asked).toHaveBeenCalledExactlyOnceWith('s', false)
    expect(selected()).toHaveTextContent('Common')
    expect(button('Group scripts')).toHaveFocus()
    expectUnsaved(true)
    expect(update).not.toHaveBeenCalled()
    await userEvent.click(button('Discard'))
    expect(cards()).toEqual([])
  })

  test('takes the h-scenes along when their box is ticked; the tick alone changes nothing', async () => {
    const asked = suggest(SUGGESTED)
    await renderPage()
    const box = screen.getByRole('checkbox', { name: 'Include explicit scripts' })
    expect(box).not.toBeChecked()
    await userEvent.click(box)
    expect(asked).not.toHaveBeenCalled()
    expectUnsaved(false)
    await userEvent.click(button('Group scripts'))
    await userEvent.click(button('Replace'))
    expect(asked).toHaveBeenCalledExactlyOnceWith('s', true)
    await waitFor(() => expect(cards()).toEqual(['Common', 'Nana']))
    expect(box).toBeChecked()
  })

  test('a tick for h-scenes says where they are sent, until it is taken off', async () => {
    await renderPage()
    const box = screen.getByRole('checkbox', { name: 'Include explicit scripts' })
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    await userEvent.click(box)
    expect(screen.getByRole('note')).toHaveTextContent('Read-through and Link routes will send these scripts to the runner in full.')
    expect(box).toHaveAccessibleDescription(/With the content guard on, they stay out/)
    expect(screen.getByRole('link', { name: 'Runners' })).toHaveAttribute('href', '/p/s/settings/runners')
    await userEvent.click(box)
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    expect(box).not.toHaveAccessibleDescription()
  })

  test('with routes it asks first: Cancel keeps them, Replace takes the suggestion', async () => {
    const asked = suggest(SUGGESTED)
    await renderPage()
    await userEvent.click(button('Group scripts'))
    const question = within(screen.getByRole('alertdialog', { name: 'Replace the routes?' }))
    await userEvent.click(question.getByRole('button', { name: 'Cancel' }))
    expect(asked).not.toHaveBeenCalled()
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
    expect(button('Group scripts')).toHaveFocus()

    await userEvent.click(button('Group scripts'))
    await userEvent.click(button('Replace'))
    await waitFor(() => expect(cards()).toEqual(['Common', 'Nana']))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(button('Group scripts')).toHaveFocus()
  })

  test('keeps the focus while the request is out, and only the routes are locked', async () => {
    const answer = deferred<Awaited<ReturnType<typeof api.suggestRoutes>>>()
    vi.spyOn(api, 'suggestRoutes').mockReturnValue(answer.promise)
    await renderPage([])
    await userEvent.click(button('Group scripts'))
    expect(button('Group scripts')).toHaveFocus()
    expect(isLocked(button('Group scripts'))).toBe(false)
    expect(button('Group scripts')).toHaveAttribute('aria-disabled', 'true')
    expect(isLocked(button('Add route'))).toBe(true)
    await act(async () => answer.resolve({ routes: SUGGESTED }))
    expect(button('Group scripts')).toHaveFocus()
    expect(isLocked(button('Add route'))).toBe(false)
  })

  test('an empty suggestion says so and changes nothing', async () => {
    suggest([])
    await renderPage()
    await userEvent.click(button('Group scripts'))
    await userEvent.click(button('Replace'))
    expect(await findToast()).toHaveTextContent('No routes found in the scripts.')
    expect(toastTone()).toBe('warning')
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
    expectUnsaved(false)
  })

  test('a failed suggestion says so and changes nothing', async () => {
    vi.spyOn(api, 'suggestRoutes').mockRejectedValue(new api.ApiError(500, null))
    await renderPage([])
    await userEvent.click(button('Group scripts'))
    expect(await findToast()).toHaveTextContent('Could not group the scripts.')
    expect(cards()).toEqual([])
  })
})

test('a Reference run that goes on reads the page again, and the edits stay', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    await renderPage(ROUTES, FILES, { ...STATE, job: prepareJob({ status: 'running' }) })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    await user.type(nameField(), ' 1')
    vi.mocked(api.getReferenceState).mockClear()
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(api.getReferenceState).toHaveBeenCalled()
    expect(nameField()).toHaveValue('Prologue 1')
    expectUnsaved(true)
  } finally {
    vi.useRealTimers()
  }
})

describe('Link routes', () => {
  const LINK = { route: 'Ran A', reads: 'Nana A', line_id: 402, quote: '二つの世界を見てきた。', why: 'Looks back on Nana.' }
  const check = () => userEvent.click(button('Link routes'))
  /** A check that starts and has this answer at once. */
  const answers = (state: Partial<OrderCheck>) => {
    const start = vi.spyOn(api, 'startOrderCheck').mockResolvedValue({ id: 'c1' })
    vi.spyOn(api, 'getOrderCheck').mockResolvedValue({ done: true, answers: 3, error: null, links: [], unproven: [], ...state })
    return start
  }

  /** The box of a route that is read before the selected one. */
  const boxOf = (name: string) => within(button(`Remove ${name}`).closest('li')!)

  test('adds what a route still has to read first, shows the line that says so and saves nothing', async () => {
    const ask = answers({ links: [LINK], unproven: [] })
    const update = vi.spyOn(api, 'updateProject')
    await renderPage()
    await check()
    expect(ask).toHaveBeenCalledExactlyOnceWith('s', ROUTES)
    expect(selected()).toHaveTextContent('Ran A')
    expect(readBefore()).toEqual(['Nana A'])
    expect(boxOf('Nana A').getByText('二つの世界を見てきた。')).toBeInTheDocument()
    expect(boxOf('Nana A').getByText('Looks back on Nana.')).toBeInTheDocument()
    const line = boxOf('Nana A').getByRole('link', { name: 'Open line #402' })
    expect(line).toHaveTextContent('Open line')
    expect(line).toHaveAttribute('href', '/p/s/lines?line=402')
    expect(line).toHaveAttribute('target', '_blank') // the routes beside it are unsaved
    expect(screen.getByRole('status')).toHaveTextContent(/^1 link added: Ran A$/)
    expect(update).not.toHaveBeenCalled()
    expectUnsaved(true)
  })

  test('two routes that one line proves share a box, and one keeps it when the other is removed', async () => {
    answers({ links: [{ ...LINK, route: 'Side' }, { ...LINK, route: 'Side', reads: 'Ran A' }], unproven: [] })
    await renderPage([...ROUTES, { name: 'Side', before: [], scripts: [] }])
    await check()
    expect(screen.getByRole('status')).toHaveTextContent(/^2 links added: Side$/)
    expect(readBefore()).toEqual(['Nana A', 'Ran A'])
    expect(screen.getAllByRole('link', { name: 'Open line #402' })).toHaveLength(1)
    expect(button('Remove Nana A').closest('li')).toBe(button('Remove Ran A').closest('li'))
    await userEvent.click(button('Remove Nana A'))
    expect(boxOf('Ran A').getByText('Looks back on Nana.')).toBeInTheDocument()
  })

  test('the reason goes with its route, and Discard takes back both', async () => {
    answers({ links: [LINK], unproven: [] })
    await renderPage()
    await check()
    await userEvent.click(button('Remove Nana A'))
    expect(screen.queryByText('Looks back on Nana.')).not.toBeInTheDocument()
    await addBefore('Nana A')
    expect(screen.getByText('Looks back on Nana.')).toBeInTheDocument()
    await userEvent.click(button('Discard'))
    expect(readBefore()).toEqual([])
    expect(screen.queryByText('Looks back on Nana.')).not.toBeInTheDocument()
    expectUnsaved(false)
  })

  test('Save keeps the added route and clears its reason; a refused Save keeps both', async () => {
    answers({ links: [LINK], unproven: [] })
    const update = vi.spyOn(api, 'updateProject').mockRejectedValueOnce(new api.ApiError(422, { detail: 'No.' }))
      .mockImplementation(async (_, body) => project({}, { routes: body.routes }))
    await renderPage()
    await check()
    await userEvent.click(button('Save'))
    await findToast()
    expect(screen.getByText('Looks back on Nana.')).toBeInTheDocument()
    await userEvent.click(button('Save'))
    expect(await screen.findByText('Saved.')).toBeInTheDocument()
    expect(update).toHaveBeenCalledTimes(2)
    expect(readBefore()).toEqual(['Nana A'])
    expect(screen.queryByText('Looks back on Nana.')).not.toBeInTheDocument()
    expect(screen.queryByText(/link added/)).not.toBeInTheDocument()
  })

  test('says when nothing is missing and leaves the routes as they are', async () => {
    answers({ links: [], unproven: [] })
    await renderPage()
    await check()
    expect(await screen.findByRole('status')).toHaveTextContent('Nothing missing')
    expectUnsaved(false)
  })

  test('a check that finds nothing after a Save says so', async () => {
    answers({})
    vi.spyOn(api, 'updateProject').mockResolvedValue(project({}, { routes: [{ ...ROUTES[0], name: 'Prologue1' }, ...ROUTES.slice(1)] }))
    await renderPage()
    await userEvent.type(nameField(), '1')
    await userEvent.click(button('Save'))
    await check()
    expect(await screen.findByText('Nothing missing')).toHaveAttribute('role', 'status') // the toast of the Save is one too
  })

  test('the result names each route that got a link, then what is not proven', async () => {
    answers({ links: [LINK, { ...LINK, route: 'Ran B' }], unproven: [{ route: 'Nana A', reads: 'Ran A' }] })
    await renderPage([...ROUTES, { name: 'Ran B', before: [], scripts: [] }])
    await check()
    expect(screen.getByRole('status')).toHaveTextContent(/^2 links added: Ran A, Ran B\. Not proven: Nana A after Ran A$/)
  })

  test.each<[string, () => Promise<unknown>]>([
    ['Save', () => userEvent.click(button('Save'))],
    ['Discard', () => userEvent.click(button('Discard'))],
    ['Group scripts', async () => {
      await userEvent.click(button('Group scripts'))
      await userEvent.click(button('Replace'))
    }],
    ['the next check', () => {
      vi.mocked(api.getOrderCheck).mockResolvedValue({ done: false, answers: 0, error: null, links: [], unproven: [] })
      return check()
    }],
  ])('the result goes at %s', async (_, leave) => {
    answers({ links: [LINK] })
    vi.spyOn(api, 'updateProject').mockImplementation(async (_, body) => project({}, { routes: body.routes }))
    vi.spyOn(api, 'suggestRoutes').mockResolvedValue({ routes: SUGGESTED })
    await renderPage()
    await check()
    expect(screen.getByText('1 link added: Ran A')).toBeInTheDocument()
    await leave()
    await waitFor(() => expect(screen.queryByText('1 link added: Ran A')).not.toBeInTheDocument())
  })

  test('names what the runner could not show, and does not tick it', async () => {
    answers({ links: [], unproven: [{ route: 'Ran A', reads: 'Nana A' }] })
    await renderPage()
    await check()
    expect(await screen.findByRole('status')).toHaveTextContent('Not proven: Ran A after Nana A')
    expect(screen.queryByText('Nothing missing')).not.toBeInTheDocument()
    expectUnsaved(false)
  })

  test('a failed check shows the text of the server and keeps the edits', async () => {
    answers({ error: 'Runner error: quota used up' })
    await renderPage()
    await userEvent.type(nameField(), ' 1')
    await check()
    expect(await findToast()).toHaveTextContent('Runner error: quota used up')
    expect(nameField()).toHaveValue('Prologue 1')
    expectUnsaved(true)
  })

  test('a check that cannot start shows the text of the server', async () => {
    vi.spyOn(api, 'startOrderCheck').mockRejectedValue(new api.ApiError(409, { detail: 'No Reference runner is set.' }))
    await renderPage()
    await check()
    expect(await findToast()).toHaveTextContent('No Reference runner is set.')
    expect(button('Link routes')).toHaveFocus()
    expect(screen.queryByText('Linking')).not.toBeInTheDocument()
  })

  test('Link routes turns into Stop under the same focus, and back', async () => {
    answers({ done: false })
    const stop = vi.spyOn(api, 'stopOrderCheck').mockResolvedValue({ stopped: true })
    await renderPage()
    const link = button('Link routes')
    await check()
    expect(button('Stop')).toBe(link)
    expect(link).toHaveFocus()
    expect(isLocked(link)).toBe(false)
    expect(isLocked(nameField())).toBe(true)
    expect(isLocked(button('Add route'))).toBe(true)
    expect(screen.getByRole('status')).toHaveTextContent(/^Linking$/) // the time stands outside, or it would be read out each second
    expect(screen.getByText(/^0 s, started \d\d:\d\d$/)).toBeInTheDocument()
    expect(screen.queryByText(/Answers/)).not.toBeInTheDocument()
    expect(button('Group scripts')).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(link)
    expect(stop).toHaveBeenCalledExactlyOnceWith('s', 'c1')
    expect(button('Link routes')).toBe(link)
    expect(link).toHaveFocus()
    expect(screen.queryByText('Linking')).not.toBeInTheDocument()
    expect(screen.queryByText(/started/)).not.toBeInTheDocument()
    expect(isLocked(nameField())).toBe(false)
    expect(button('Group scripts')).not.toHaveAttribute('aria-disabled')
    expectUnsaved(false)
  })

  test('a double-click starts the check and does not stop it', async () => {
    answers({ done: false })
    const stop = vi.spyOn(api, 'stopOrderCheck')
    await renderPage()
    await userEvent.dblClick(button('Link routes'))
    expect(button('Stop')).toBeInTheDocument()
    expect(stop).not.toHaveBeenCalled()
  })

  test.each(['Enter', ' '])('holding %j starts one check and stops none, and the next press stops it', async (key) => {
    const start = answers({ done: false })
    const stop = vi.spyOn(api, 'stopOrderCheck').mockResolvedValue({ stopped: true })
    await renderPage()
    const link = button('Link routes')
    act(() => link.focus())
    await userEvent.keyboard(`{${key}>6/}`)
    expect(button('Stop')).toBe(link)
    expect(start).toHaveBeenCalledTimes(1)
    expect(stop).not.toHaveBeenCalled()
    await userEvent.keyboard(`{${key}>6/}`)
    expect(button('Link routes')).toBe(link)
    expect(start).toHaveBeenCalledTimes(1)
    expect(stop).toHaveBeenCalledTimes(1)
  })

  test('holding Tab goes past the button', async () => {
    await renderPage()
    expect(fireEvent.keyDown(button('Link routes'), { key: 'Tab', repeat: true })).toBe(true) // not prevented
  })

  test('the focus stays on the button when a check ends by itself', async () => {
    answers({})
    const answer = deferred<OrderCheck>()
    vi.mocked(api.getOrderCheck).mockReturnValue(answer.promise)
    await renderPage()
    await check()
    const stop = button('Stop')
    await act(async () => answer.resolve({ done: true, answers: 3, error: null, links: [LINK], unproven: [] }))
    expect(selected()).toHaveTextContent('Ran A')
    expect(button('Link routes')).toBe(stop)
    expect(stop).toHaveFocus()
    expect(isLocked(nameField())).toBe(false)
  })

  test('leaving the page stops a running check', async () => {
    answers({ done: false })
    const stop = vi.spyOn(api, 'stopOrderCheck').mockResolvedValue({ stopped: true })
    await renderPage()
    await check()
    await waitFor(() => expect(button('Stop')).toBeInTheDocument())
    cleanup()
    expect(stop).toHaveBeenCalledExactlyOnceWith('s', 'c1')
  })

  test('leaving Routes for Glossary stops a running check', async () => {
    answers({ done: false })
    const stop = vi.spyOn(api, 'stopOrderCheck').mockResolvedValue({ stopped: true })
    const router = await renderPage()
    await check()
    await act(() => router.navigate('/p/s/reference?tab=glossary'))
    expect(screen.getByText('The glossary')).toBeInTheDocument()
    expect(stop).toHaveBeenCalledExactlyOnceWith('s', 'c1')
  })

  test('a check the server no longer holds ends with its text', async () => {
    vi.spyOn(api, 'startOrderCheck').mockResolvedValue({ id: 'c1' })
    vi.spyOn(api, 'getOrderCheck').mockRejectedValue(new api.ApiError(404, { detail: 'This check has ended.' }))
    await renderPage()
    await check()
    expect(await findToast()).toHaveTextContent('This check has ended.')
    expect(screen.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
  })

  test('a single route has nothing to check', async () => {
    const ask = vi.spyOn(api, 'startOrderCheck')
    await renderPage([ROUTES[0]])
    expect(button('Link routes')).toHaveAttribute('aria-disabled', 'true')
    await check()
    expect(ask).not.toHaveBeenCalled()
  })
})
