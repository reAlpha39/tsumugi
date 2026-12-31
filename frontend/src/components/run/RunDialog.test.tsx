import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../../services/api'
import type { RunRoutes, ScriptCount } from '../../types'
import { RunDialog } from './RunDialog'

const script = (id: number, left: number, over: Partial<ScriptCount> = {}): ScriptCount =>
  ({ id, left, review: 0, polish: 0, both: 0, blocks: false, ...over })

const ANSWER: RunRoutes = {
  routes: [
    { name: 'Common', before: [], scripts: [1] },
    { name: 'Aki', before: ['Common'], scripts: [2] },
    { name: 'Haru', before: ['Common'], scripts: [3] },
    { name: 'Epilogue', before: ['Aki', 'Haru'], scripts: [4] },
  ],
  route_review: true,
  scripts: [
    script(1, 0, { review: 100, both: 100 }),
    script(2, 6100, { blocks: true }),
    script(3, 5900, { blocks: true }),
    script(4, 2500),
    script(5, 400),
  ],
}

type Props = Parameters<typeof RunDialog>[0]

function show(over: Partial<Props> = {}, answer: RunRoutes | Promise<RunRoutes> = ANSWER) {
  const read = vi.spyOn(api, 'getRunRoutes').mockReturnValue(Promise.resolve(answer))
  const props: Props = { slug: 's', reviewReady: false, fluencyReady: false, busy: false, onRun: vi.fn(), onClose: vi.fn(), ...over }
  const view = render(<RunDialog {...props} />)
  return { ...view, props, read, user: userEvent.setup(), again: (next: Partial<Props>) => view.rerender(<RunDialog {...props} {...next} />) }
}
const loaded = () => screen.findByRole('checkbox', { name: 'Aki' })
const box = (name: string) => screen.getByRole('checkbox', { name })
const noBox = (name: string) => screen.queryByRole('checkbox', { name })
const button = (name: string) => screen.getByRole('button', { name })
const footer = () => button('Cancel').parentElement!
const NONE = { review_accepted: false, fluency_accepted: false }
const REVIEW = 'Review accepted lines'
const POLISH = 'Polish accepted lines'

test('nothing is ticked, Whole game has the focus, and the run button is off', async () => {
  const { read } = show()
  expect(box('Whole game')).toHaveFocus()
  await loaded()
  expect(read).toHaveBeenCalledWith('s')
  expect(box('Whole game')).toHaveFocus()
  for (const name of ['Whole game', 'Aki', 'Haru', 'Epilogue', 'Scripts not in a route']) expect(box(name)).not.toBeChecked()
  expect(button('Run')).toBeDisabled()
  expect(footer()).toHaveTextContent(/^0 lines/)
})

test('the groups, their numbers, and no box for a finished route', async () => {
  show()
  await loaded()
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Ready to run', 'Needs another route first', 'Finished'])
  expect(screen.getByText('14,900 lines')).toBeInTheDocument()
  for (const n of ['6,100', '5,900', '400', '2,500']) expect(screen.getByText(n)).toBeInTheDocument()
  expect(noBox('Common')).toBeNull()
  expect(screen.getByRole('listitem', { name: 'Common' })).toHaveTextContent(/^Common$/)
  expect(box('Epilogue')).toHaveAccessibleDescription('Needs Aki, Haru 2,500 lines')
  expect(box('Aki')).toHaveAccessibleDescription('6,100 lines')
  expect(box('Whole game')).toHaveAccessibleDescription('14,900 lines')
})

test('an empty group is not shown', async () => {
  show({}, { ...ANSWER, route_review: false, scripts: ANSWER.scripts.map((s) => ({ ...s, left: 1 })) })
  await loaded()
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Ready to run'])
})

test('ticked routes are counted, named on the button and sent with their scripts', async () => {
  const { user, props } = show()
  await loaded()
  await user.click(box('Scripts not in a route'))
  expect(button('Run')).toBeEnabled()
  await user.click(box('Haru'))
  expect(button('Run 1 route')).toBeEnabled()
  await user.click(box('Aki'))
  expect(footer()).toHaveTextContent(/^12,400 lines/)
  await user.click(button('Run 2 routes'))
  expect(props.onRun).toHaveBeenCalledWith({ file_ids: [2, 3, 5] }, NONE)
})

test('one line is "1 line"', async () => {
  const { user } = show({}, { ...ANSWER, scripts: [script(2, 1), script(3, 0)] })
  await loaded()
  await user.click(box('Aki'))
  expect(footer()).toHaveTextContent(/^1 line(?!s)/)
})

test('a row that needs others ticks them, and unticking one of them unticks it', async () => {
  const { user } = show()
  await loaded()
  await user.click(box('Epilogue'))
  expect(box('Aki')).toBeChecked()
  expect(box('Haru')).toBeChecked()
  await user.click(box('Aki'))
  expect(box('Epilogue')).not.toBeChecked()
  expect(box('Haru')).toBeChecked()
  await user.click(box('Epilogue'))
  await user.click(box('Epilogue'))
  expect(box('Aki')).toBeChecked()
})

test('Whole game ticks every box and sends no file_ids', async () => {
  const { user, props } = show()
  await loaded()
  await user.click(box('Whole game'))
  for (const name of ['Aki', 'Haru', 'Epilogue', 'Scripts not in a route']) expect(box(name)).toBeChecked()
  expect(footer()).toHaveTextContent(/^14,900 lines/)
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
  await user.click(box('Whole game'))
  expect(box('Aki')).not.toBeChecked()
  expect(button('Run')).toBeDisabled()
})

test('ticking every box ticks Whole game; unticking one takes it off and leaves the rest', async () => {
  const { user } = show()
  await loaded()
  await user.click(box('Scripts not in a route'))
  await user.click(box('Epilogue'))
  expect(box('Whole game')).toBeChecked()
  await user.click(box('Haru'))
  expect(box('Whole game')).not.toBeChecked()
  expect(box('Aki')).toBeChecked()
  expect(box('Scripts not in a route')).toBeChecked()
  expect(box('Epilogue')).not.toBeChecked()
})

test('before the numbers: bars, no number, both options on offer, and Whole game can start a run', async () => {
  const { user, props } = show({ reviewReady: true, fluencyReady: true }, new Promise<RunRoutes>(() => {}))
  expect(document.querySelector('.shown-late')).toBeInTheDocument()
  expect(box(REVIEW)).toBeEnabled()
  expect(box(POLISH)).toBeEnabled()
  await user.click(box('Whole game'))
  expect(footer().textContent).not.toMatch(/line/)
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
})

test('Whole game pressed before the answer stays ticked, and one row can then be taken out', async () => {
  let answer: (value: RunRoutes) => void = () => {}
  const { user, props } = show({}, new Promise<RunRoutes>((resolve) => (answer = resolve)))
  await user.click(box('Whole game'))
  await act(async () => answer(ANSWER))
  expect(box('Whole game')).toBeChecked()
  expect(box('Aki')).toBeChecked()
  await user.click(box('Haru'))
  await user.click(button('Run 1 route'))
  expect(props.onRun).toHaveBeenCalledWith({ file_ids: [2, 5] }, NONE)
})

test('a failed read says so, and Whole game still works', async () => {
  const failed = Promise.reject(new Error('down'))
  failed.catch(() => {})
  const { user, props } = show({}, failed)
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not count the lines.')
  expect(box('Whole game')).not.toBeChecked()
  expect(screen.getAllByRole('checkbox')).toHaveLength(1)
  expect(footer().textContent).not.toMatch(/line/)
  await user.click(box('Whole game'))
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
})

test('a project without routes starts with Whole game ticked and no groups', async () => {
  const { user, props } = show({}, { routes: [], route_review: true, scripts: [script(1, 12)] })
  expect(await screen.findAllByText('12 lines')).toHaveLength(2) // the row and the footer
  expect(box('Whole game')).toBeChecked()
  expect(screen.queryByRole('heading', { level: 3 })).toBeNull()
  expect(screen.getAllByRole('checkbox')).toHaveLength(1)
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
})

test('with no box at all Whole game holds its own tick', async () => {
  const { user } = show({ reviewReady: true }, { ...ANSWER, scripts: [script(1, 0, { review: 3 }), script(2, 0)] })
  await screen.findByRole('listitem', { name: 'Aki' })
  expect(box('Whole game')).not.toBeChecked()
  await user.click(box(REVIEW))
  await user.click(box(REVIEW))
  expect(box('Whole game')).not.toBeChecked()
  await user.click(box('Whole game'))
  expect(box('Whole game')).toBeChecked()
})

test('an option shows only when its runner is set, and each on its own', async () => {
  const { again } = show()
  await loaded()
  expect(noBox(REVIEW)).toBeNull()
  expect(noBox(POLISH)).toBeNull()
  again({ reviewReady: true })
  expect(box(REVIEW)).not.toBeChecked()
  expect(noBox(POLISH)).toBeNull()
  again({ fluencyReady: true })
  expect(noBox(REVIEW)).toBeNull()
  expect(box(POLISH)).not.toBeChecked()
})

test('an option with no line for it is disabled', async () => {
  show({ reviewReady: true, fluencyReady: true })
  await loaded()
  expect(box(REVIEW)).toBeEnabled()
  expect(box(POLISH)).toBeDisabled()
})

test('each option is sent true only when ticked and its runner is set', async () => {
  const answer = { ...ANSWER, scripts: ANSWER.scripts.map((s) => ({ ...s, review: 1, polish: 1, both: 2 })) }
  const { user, props, again } = show({ reviewReady: true, fluencyReady: true }, answer)
  await loaded()
  await user.click(box('Whole game'))
  const run = async () => {
    await user.click(button('Run whole game'))
    return vi.mocked(props.onRun).mock.lastCall![1]
  }
  expect(await run()).toEqual(NONE)
  await user.click(box(POLISH))
  expect(await run()).toEqual({ review_accepted: false, fluency_accepted: true })
  await user.click(box(REVIEW))
  expect(await run()).toEqual({ review_accepted: true, fluency_accepted: true })
  await user.click(box(POLISH))
  expect(await run()).toEqual({ review_accepted: true, fluency_accepted: false })
  await user.click(box(POLISH))
  again({ fluencyReady: false })
  expect(await run()).toEqual({ review_accepted: true, fluency_accepted: false })
})

test('an option ticked while loading counts as off when the answer holds no line for it', async () => {
  let answer: (value: RunRoutes) => void = () => {}
  const { user, props } = show({ fluencyReady: true }, new Promise<RunRoutes>((resolve) => (answer = resolve)))
  await user.click(box(POLISH))
  await user.click(box('Whole game'))
  await act(async () => answer(ANSWER))
  expect(box(POLISH)).not.toBeChecked()
  expect(box(POLISH)).toBeDisabled()
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
})

test('a runner that goes away and comes back leaves its option unticked', async () => {
  const answer = { ...ANSWER, scripts: ANSWER.scripts.map((s) => ({ ...s, review: 1, polish: 1, both: 2 })) }
  const { user, again } = show({ reviewReady: true, fluencyReady: true }, answer)
  await loaded()
  await user.click(box(REVIEW))
  await user.click(box(POLISH))
  again({ fluencyReady: false })
  expect(box(REVIEW)).toBeChecked()
  again({ fluencyReady: true })
  expect(box(POLISH)).not.toBeChecked()
  expect(box(REVIEW)).toBeChecked()
  await user.click(box(POLISH))
  again({ reviewReady: false })
  again({ reviewReady: true })
  expect(box(REVIEW)).not.toBeChecked()
  expect(box(POLISH)).toBeChecked()
})

test('an option adds lines and boxes; turning it off drops the tick of a route with nothing left', async () => {
  const { user } = show({ reviewReady: true })
  await loaded()
  await user.click(box(REVIEW))
  expect(screen.getByText('15,000 lines')).toBeInTheDocument()
  await user.click(box('Common'))
  await user.click(box('Aki'))
  await user.click(box(REVIEW))
  expect(noBox('Common')).toBeNull()
  expect(box('Aki')).toBeChecked()
  await user.click(box(REVIEW))
  expect(box('Common')).not.toBeChecked()
})

test('Whole game stays ticked when an option changes', async () => {
  const { user } = show({ reviewReady: true })
  await loaded()
  await user.click(box('Whole game'))
  await user.click(box(REVIEW))
  expect(box('Whole game')).toBeChecked()
  expect(box('Common')).toBeChecked()
  await user.click(box(REVIEW))
  expect(box('Whole game')).toBeChecked()
})

test('an option turned off that leaves every box ticked shows Whole game ticked, and the row comes back unticked', async () => {
  const { user } = show({ reviewReady: true })
  await loaded()
  await user.click(box(REVIEW))
  await user.click(box('Scripts not in a route'))
  await user.click(box('Epilogue'))
  expect(box('Whole game')).not.toBeChecked()
  await user.click(box(REVIEW))
  expect(box('Whole game')).toBeChecked()
  expect(button('Run whole game')).toBeEnabled()
  await user.click(box(REVIEW))
  expect(box('Common')).not.toBeChecked()
  expect(box('Whole game')).not.toBeChecked()
})

/** Aki is the one route left; Common is finished but has accepted lines to review. */
const ONE_LEFT: RunRoutes = { ...ANSWER, routes: ANSWER.routes.slice(0, 2), scripts: ANSWER.scripts.slice(0, 2) }

test.each([
  ['the route first', ['Aki', REVIEW]],
  ['the option first', [REVIEW, 'Aki']],
])('with one route left, %s: only that route runs', async (_case, presses) => {
  const { user, props } = show({ reviewReady: true }, ONE_LEFT)
  await loaded()
  for (const name of presses) await user.click(box(name))
  expect(box('Common')).not.toBeChecked()
  expect(box('Whole game')).not.toBeChecked()
  await user.click(button('Run 1 route'))
  expect(props.onRun).toHaveBeenCalledWith({ file_ids: [2] }, { review_accepted: true, fluency_accepted: false })
})

test('every box ticked one by one is the whole game, and unticking it clears them', async () => {
  const { user, props } = show({}, ONE_LEFT)
  await loaded()
  await user.click(box('Aki'))
  expect(box('Whole game')).toBeChecked()
  expect(footer()).toHaveTextContent(/^6,100 lines/)
  await user.click(button('Run whole game'))
  expect(props.onRun).toHaveBeenCalledWith({}, NONE)
  await user.click(box('Whole game'))
  expect(box('Aki')).not.toBeChecked()
  expect(button('Run')).toBeDisabled()
})

test('no box can be changed while a start is under way, and the ticks stay', async () => {
  const { again, user } = show({ reviewReady: true, fluencyReady: true }, {
    ...ANSWER, scripts: ANSWER.scripts.map((s) => ({ ...s, review: 1, polish: 1, both: 2 })),
  })
  await loaded()
  await user.click(box('Aki'))
  again({ busy: true })
  for (const each of screen.getAllByRole('checkbox')) expect(each).toBeDisabled()
  again({ busy: false })
  for (const each of screen.getAllByRole('checkbox')) expect(each).toBeEnabled()
  expect(box('Aki')).toBeChecked()
})

test('the run button is off while a start is under way', async () => {
  const { again, user } = show()
  await loaded()
  await user.click(box('Aki'))
  again({ busy: true })
  expect(button('Run 1 route')).toBeDisabled()
})

test('closing drops the ticks without a question', async () => {
  const { user, props } = show()
  await loaded()
  await user.click(box('Aki'))
  await user.click(button('Cancel'))
  expect(props.onClose).toHaveBeenCalled()
  expect(screen.queryByText('Discard changes?')).toBeNull()
})
