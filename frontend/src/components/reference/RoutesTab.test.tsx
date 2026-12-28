import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { ReferencePage } from '../../pages/ReferencePage'
import * as api from '../../services/api'
import { renderWithDataRouter } from '../../test/dataRouter'
import { deferred } from '../../test/deferred'
import { prepareJob, project } from '../../test/factories'
import { findToast, mountToaster } from '../../test/toast'
import type { ReferenceState, StoryRoute } from '../../types'
import { FILES, ROUTES } from '../routes/routeFixtures'

const STATE: ReferenceState = {
  job: null, audit_job: null, tabs: { glossary: 0, characters: 0, style_guide: 0, audit: 0 }, accept_all: 0, reject_all: 0, declined: 0,
}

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

async function renderPage(routes: StoryRoute[] = ROUTES, files = FILES) {
  vi.spyOn(api, 'getReferenceState').mockResolvedValue(STATE)
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { routes }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files)
  const { router } = open()
  await screen.findByRole('region', { name: 'Route list' })
  return router
}

const button = (name: string) => screen.getByRole('button', { name })
const list = () => within(screen.getByRole('region', { name: 'Route list' }))
const cards = () => list().queryAllByRole('listitem').map((card) => within(card).getAllByRole('button')[0].firstElementChild?.textContent)
const selected = () => list().getAllByRole('button').find((card) => card.getAttribute('aria-current') === 'true')
const pick = (name: string) => userEvent.click(list().getByRole('button', { name: new RegExp(`^${name}`) }))
const nameField = () => screen.getByRole('textbox', { name: 'Name' })
const expectUnsaved = (unsaved: boolean) => {
  for (const name of ['Save', 'Discard']) {
    expect(button(name)).not.toHaveAttribute('disabled') // the focus would fall off a natively disabled button
    if (unsaved) expect(button(name)).not.toHaveAttribute('aria-disabled')
    else expect(button(name)).toHaveAttribute('aria-disabled', 'true')
  }
}

test('Routes is the last tab of Reference, has no count and opens on the first route', async () => {
  await renderPage()
  expect(screen.getAllByRole('tab').at(-1)).toBe(screen.getByRole('tab', { name: 'Routes', selected: true }))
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
  expect(screen.getAllByRole('listitem').map((row) => row.textContent)).toEqual(expect.arrayContaining(['1after_story40 lines', '2extra40 lines']))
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
  expect(await screen.findByText('Could not load the routes.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add route' })).not.toBeInTheDocument()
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
    expect(screen.getByRole('checkbox', { name: 'Prologue' })).not.toBeChecked()
    expectUnsaved(true)
  })

  test('the plus on a card makes a route that reads that one first', async () => {
    await renderPage()
    await userEvent.click(button('Add a route after Prologue'))
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Unnamed', 'Ran A'])
    expect(nameField()).toHaveFocus()
    expect(screen.getByRole('checkbox', { name: 'Prologue' })).toBeChecked()
  })

  test('Delete route selects the one before it, gives it the focus and frees the scripts', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.click(button('Delete route'))
    expect(cards()).toEqual(['Prologue', 'Ran A'])
    expect(selected()).toHaveTextContent('Prologue')
    expect(selected()).toHaveFocus()
    await userEvent.click(button('Delete route')) // nothing before it: the first one left
    expect(selected()).toHaveTextContent('Ran A')
    await userEvent.click(button('Delete route')) // the only one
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
    expect(await screen.findByRole('status')).toHaveTextContent('Saved')
    expectUnsaved(false)
    expect(button('Save')).toHaveFocus()
    await userEvent.type(nameField(), '2')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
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
    expect(nameField().closest('[inert]')).not.toBeNull()
    await userEvent.click(button('Save'))
    await userEvent.click(button('Discard'))
    await userEvent.click(button('Add route'))
    await userEvent.click(button('Suggest from script names'))
    expect(update).toHaveBeenCalledTimes(1)
    expect(cards()).toEqual(['Prologue1', 'Nana A', 'Ran A'])
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await act(async () => answer.resolve(project({}, { routes: [{ ...ROUTES[0], name: 'Prologue1' }, ...ROUTES.slice(1)] })))
    expect(nameField().closest('[inert]')).toBeNull()
  })

  test('an edit taken back by hand is no unsaved edit', async () => {
    await renderPage()
    await pick('Ran A')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Nana A' }))
    expectUnsaved(true)
    await userEvent.click(screen.getByRole('checkbox', { name: 'Nana A' }))
    expectUnsaved(false)
  })

  test('Discard brings back the saved routes and keeps the focus', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.type(nameField(), 'x')
    await userEvent.click(button('Delete route'))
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

describe('Suggest from script names', () => {
  const suggest = (routes: StoryRoute[]) => vi.spyOn(api, 'suggestRoutes').mockResolvedValue({ routes })

  test('without routes it fills the page at once, as unsaved edits', async () => {
    const asked = suggest(SUGGESTED)
    const update = vi.spyOn(api, 'updateProject')
    await renderPage([])
    await userEvent.click(button('Suggest from script names'))
    await waitFor(() => expect(cards()).toEqual(['Common', 'Nana']))
    expect(asked).toHaveBeenCalledExactlyOnceWith('s')
    expect(selected()).toHaveTextContent('Common')
    expect(button('Suggest from script names')).toHaveFocus()
    expectUnsaved(true)
    expect(update).not.toHaveBeenCalled()
    await userEvent.click(button('Discard'))
    expect(cards()).toEqual([])
  })

  test('with routes it asks first: Cancel keeps them, Replace takes the suggestion', async () => {
    const asked = suggest(SUGGESTED)
    await renderPage()
    await userEvent.click(button('Suggest from script names'))
    const question = within(screen.getByRole('alertdialog', { name: 'Replace the routes with a suggestion?' }))
    await userEvent.click(question.getByRole('button', { name: 'Cancel' }))
    expect(asked).not.toHaveBeenCalled()
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
    expect(button('Suggest from script names')).toHaveFocus()

    await userEvent.click(button('Suggest from script names'))
    await userEvent.click(button('Replace'))
    await waitFor(() => expect(cards()).toEqual(['Common', 'Nana']))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(button('Suggest from script names')).toHaveFocus()
  })

  test('an empty suggestion says so and changes nothing', async () => {
    suggest([])
    await renderPage()
    await userEvent.click(button('Suggest from script names'))
    await userEvent.click(button('Replace'))
    expect(await findToast()).toHaveTextContent('The script names suggest no routes.')
    expect(cards()).toEqual(['Prologue', 'Nana A', 'Ran A'])
    expectUnsaved(false)
  })

  test('a failed suggestion says so and changes nothing', async () => {
    vi.spyOn(api, 'suggestRoutes').mockRejectedValue(new api.ApiError(500, null))
    await renderPage([])
    await userEvent.click(button('Suggest from script names'))
    expect(await findToast()).toHaveTextContent('Could not suggest routes.')
    expect(cards()).toEqual([])
  })
})

test('a Reference run that goes on reads the page again, and the edits stay', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    await renderPage()
    const state = vi.spyOn(api, 'getReferenceState').mockResolvedValue({ ...STATE, job: prepareJob({ status: 'running' }) })
    vi.spyOn(api, 'startPrepare').mockResolvedValue({} as Awaited<ReturnType<typeof api.startPrepare>>)
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    await user.type(nameField(), ' 1')
    await user.click(button('Run Reference'))
    await act(() => vi.advanceTimersByTimeAsync(5000))
    expect(state.mock.calls.length).toBeGreaterThan(1)
    expect(nameField()).toHaveValue('Prologue 1')
    expectUnsaved(true)
  } finally {
    vi.useRealTimers()
  }
})
