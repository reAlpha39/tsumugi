import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { FILES, ROUTES } from '../../components/routes/routeFixtures'
import * as api from '../../services/api'
import { renderWithDataRouter } from '../../test/dataRouter'
import { deferred } from '../../test/deferred'
import { project } from '../../test/factories'
import { findToast, mountToaster } from '../../test/toast'
import type { StoryRoute } from '../../types'
import { settingsRoute } from './settingsRoute'

const SUGGESTED: StoryRoute[] = [
  { name: 'Common', before: [], scripts: [5] },
  { name: 'Nana', before: ['Common'], scripts: [2, 3, 4] },
]

beforeEach(mountToaster)

async function renderPage(routes: StoryRoute[] = ROUTES, files = FILES) {
  vi.spyOn(api, 'getProject').mockResolvedValue(project({}, { routes }))
  vi.spyOn(api, 'getFiles').mockResolvedValue(files)
  const { router } = renderWithDataRouter(
    <Routes>
      <Route path="/p/:slug">{settingsRoute}</Route>
      <Route path="/p/:slug/overview" element={<div>Overview</div>} />
    </Routes>,
    '/p/s/settings/routes',
  )
  await screen.findByRole('region', { name: 'Route list' })
  return router
}

const button = (name: string) => screen.getByRole('button', { name })
const list = () => within(screen.getByRole('region', { name: 'Route list' }))
const rows = () => list().getAllByRole('button').map((row) => row.firstElementChild?.textContent)
const selectedRow = () => list().getAllByRole('button').find((row) => row.getAttribute('aria-current') === 'true')
const pick = (name: string) => userEvent.click(list().getByRole('button', { name: new RegExp(`^${name}`) }))
const nameField = () => screen.getByRole('textbox', { name: 'Name' })
const expectUnsaved = (unsaved: boolean) => {
  for (const name of ['Save', 'Discard']) {
    expect(button(name)).not.toHaveAttribute('disabled') // the focus would fall off a natively disabled button
    if (unsaved) expect(button(name)).not.toHaveAttribute('aria-disabled')
    else expect(button(name)).toHaveAttribute('aria-disabled', 'true')
  }
}

test('Routes stands in the settings after Pipeline and opens on the first route', async () => {
  await renderPage()
  expect(screen.getByRole('link', { name: 'Routes' })).toHaveAttribute('href', '/p/s/settings/routes')
  expect(screen.getByRole('heading', { level: 2, name: 'Routes' })).toBeInTheDocument()
  expect(rows()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Not in a route'])
  expect(selectedRow()).toHaveTextContent('Prologue')
  expect(nameField()).toHaveValue('Prologue')
  expectUnsaved(false)
})

test('a project without routes shows its scripts under Not in a route', async () => {
  await renderPage([])
  expect(rows()).toEqual(['Not in a route'])
  expect(selectedRow()).toHaveTextContent('5 scripts, 3,343 lines')
  expect(screen.getByText('nana_a_01')).toBeInTheDocument()
})

test('a script no route holds, such as a new one, shows under Not in a route', async () => {
  await renderPage(ROUTES, [...FILES, { ...FILES[4], id: 6, relative_path: 'after_story.ks.scn' }])
  await pick('Not in a route')
  expect(screen.getAllByRole('listitem').map((row) => row.textContent)).toEqual(expect.arrayContaining(['after_story40 lines', 'extra40 lines']))
})

test('a script that left the project is no unsaved edit', async () => {
  await renderPage([{ ...ROUTES[1], before: [], scripts: [2, 99, 3] }])
  expect(selectedRow()).toHaveTextContent('2 scripts, 610 lines')
  expectUnsaved(false)
})

test('Could not load the settings when the scripts cannot be read', async () => {
  vi.spyOn(api, 'getProject').mockResolvedValue(project())
  vi.spyOn(api, 'getFiles').mockRejectedValue(new Error('down'))
  renderWithDataRouter(<Routes><Route path="/p/:slug">{settingsRoute}</Route></Routes>, '/p/s/settings/routes')
  expect(await screen.findByText('Could not load the settings.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Add route' })).not.toBeInTheDocument()
})

describe('editing', () => {
  test('Add route makes an empty route at the end, selects it and is ready for its name', async () => {
    await renderPage()
    await userEvent.click(button('Add route'))
    expect(rows()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Unnamed', 'Not in a route'])
    expect(selectedRow()).toHaveTextContent('Unnamed')
    expect(nameField()).toHaveFocus()
    await userEvent.keyboard('Tukiko')
    expect(selectedRow()).toHaveTextContent('Tukiko')
    expectUnsaved(true)
  })

  test('Delete route selects the next one, gives it the focus and frees the scripts', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.click(button('Delete route'))
    expect(rows()).toEqual(['Prologue', 'Ran A', 'Not in a route'])
    expect(selectedRow()).toHaveTextContent('Ran A')
    expect(selectedRow()).toHaveFocus()
    await userEvent.click(button('Delete route')) // the last one: the route before it
    expect(selectedRow()).toHaveTextContent('Prologue')
    await userEvent.click(button('Delete route')) // the only one
    expect(selectedRow()).toHaveTextContent('Not in a route5 scripts, 3,343 lines')
    expect(selectedRow()).toHaveFocus()
  })

  test('ticks are gone when another route is selected', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.click(screen.getByRole('checkbox', { name: 'nana_a_01' }))
    await pick('Prologue')
    await pick('Nana A')
    expect(screen.getByRole('checkbox', { name: 'nana_a_01' })).not.toBeChecked()
  })

  test('the focus goes to the selected row when the last script leaves the route', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Select all' }))
    await userEvent.click(button('Move'))
    expect(selectedRow()).toHaveTextContent('Prologue')
    expect(selectedRow()).toHaveFocus()
    expect(list().getByRole('button', { name: /^Nana A/ })).toHaveTextContent('4 scripts, 3,303 lines')
  })
})

describe('Save and Discard', () => {
  test('nothing is sent before Save, and Save sends the whole list', async () => {
    const update = vi.spyOn(api, 'updateProject').mockImplementation(async (_, body) => project({}, { routes: body.routes }))
    await renderPage()
    await userEvent.type(nameField(), ' 1')
    await userEvent.click(button('Move Prologue 1 down'))
    expect(update).not.toHaveBeenCalled()
    await userEvent.click(button('Save'))
    expect(update).toHaveBeenCalledExactlyOnceWith('s', { routes: [
      { name: 'Nana A', before: ['Prologue 1'], scripts: [2, 3, 4] },
      { name: 'Prologue 1', before: [], scripts: [1] },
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
    vi.spyOn(api, 'updateProject').mockResolvedValue(project({}, { routes: [ROUTES[1], { ...ROUTES[0], name: 'Trimmed' }, ROUTES[2]] }))
    await renderPage()
    await userEvent.click(button('Move Prologue down'))
    await userEvent.type(nameField(), '  ')
    await userEvent.click(button('Save'))
    await waitFor(() => expect(nameField()).toHaveValue('Trimmed'))
    expect(rows()).toEqual(['Nana A', 'Trimmed', 'Ran A', 'Not in a route'])
    expect(selectedRow()).toHaveTextContent('Trimmed')
    expectUnsaved(false)
  })

  test('a refused Save shows the text of the server and keeps the edits', async () => {
    vi.spyOn(api, 'updateProject').mockRejectedValue(new api.ApiError(422, { detail: 'Two routes are named "Nana A".' }))
    await renderPage()
    await userEvent.clear(nameField())
    await userEvent.type(nameField(), 'Nana A')
    await userEvent.click(button('Save'))
    expect(await findToast()).toHaveTextContent('Two routes are named "Nana A".')
    expect(rows()).toEqual(['Nana A', 'Nana A', 'Ran A', 'Not in a route'])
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
    expect(rows()).toEqual(['Prologue1', 'Nana A', 'Ran A', 'Not in a route'])
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await act(async () => answer.resolve(project({}, { routes: [{ ...ROUTES[0], name: 'Prologue1' }, ...ROUTES.slice(1)] })))
    expect(nameField().closest('[inert]')).toBeNull()
  })

  test('an edit taken back by hand is no unsaved edit', async () => {
    await renderPage()
    await userEvent.click(button('Move Prologue down'))
    expectUnsaved(true)
    await userEvent.click(button('Move Prologue up'))
    expectUnsaved(false)
  })

  test('Discard brings back the saved routes and keeps the focus', async () => {
    await renderPage()
    await pick('Nana A')
    await userEvent.type(nameField(), 'x')
    await userEvent.click(button('Delete route'))
    await userEvent.click(button('Add route'))
    await userEvent.click(button('Discard'))
    expect(rows()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Not in a route'])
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
    await waitFor(() => expect(rows()).toEqual(['Common', 'Nana', 'Not in a route']))
    expect(asked).toHaveBeenCalledExactlyOnceWith('s')
    expect(selectedRow()).toHaveTextContent('Common')
    expect(button('Suggest from script names')).toHaveFocus()
    expectUnsaved(true)
    expect(update).not.toHaveBeenCalled()
    await userEvent.click(button('Discard'))
    expect(rows()).toEqual(['Not in a route'])
  })

  test('with routes it asks first: Cancel keeps them, Replace takes the suggestion', async () => {
    const asked = suggest(SUGGESTED)
    await renderPage()
    await userEvent.click(button('Suggest from script names'))
    const question = within(screen.getByRole('alertdialog', { name: 'Replace the routes with a suggestion?' }))
    await userEvent.click(question.getByRole('button', { name: 'Cancel' }))
    expect(asked).not.toHaveBeenCalled()
    expect(rows()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Not in a route'])
    expect(button('Suggest from script names')).toHaveFocus()

    await userEvent.click(button('Suggest from script names'))
    await userEvent.click(button('Replace'))
    await waitFor(() => expect(rows()).toEqual(['Common', 'Nana', 'Not in a route']))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(button('Suggest from script names')).toHaveFocus()
  })

  test('an empty suggestion says so and changes nothing', async () => {
    suggest([])
    await renderPage()
    await userEvent.click(button('Suggest from script names'))
    await userEvent.click(button('Replace'))
    expect(await findToast()).toHaveTextContent('The script names suggest no routes.')
    expect(rows()).toEqual(['Prologue', 'Nana A', 'Ran A', 'Not in a route'])
    expectUnsaved(false)
  })

  test('a failed suggestion says so and changes nothing', async () => {
    vi.spyOn(api, 'suggestRoutes').mockRejectedValue(new api.ApiError(500, null))
    await renderPage([])
    await userEvent.click(button('Suggest from script names'))
    expect(await findToast()).toHaveTextContent('Could not suggest routes.')
    expect(rows()).toEqual(['Not in a route'])
  })
})
