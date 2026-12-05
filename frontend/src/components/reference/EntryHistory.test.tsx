import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { accepted, audited, entry, listed, origin, pendingForm } from './entryFixtures'
import { EntryHistory } from './EntryHistory'

const show = (over: Partial<Parameters<typeof EntryHistory>[0]> = {}) => {
  const onRollBack = vi.fn()
  render(
    <MemoryRouter>
      <EntryHistory slug="s" entry={entry()} origin={origin()} forms={[]} busy={false} onRollBack={onRollBack} {...over} />
    </MemoryRouter>,
  )
  return onRollBack
}

test('an unedited entry reads As accepted with a Roll back that rolls the proposal back', async () => {
  const onRollBack = show()
  expect(screen.getByText('Now')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Roll back' }))
  expect(onRollBack).toHaveBeenCalledWith(expect.objectContaining({ id: 3 }))
  expect(screen.getByText(/Proposed/)).toHaveTextContent('Proposed regular, fixed; accepted.')
})

test('an edited entry has no Roll back and says what changed', () => {
  show({ origin: origin({ edited: true }), entry: entry({ target_term: 'patron' }) })
  expect(screen.getByText('After it was accepted')).toBeInTheDocument()
  expect(screen.getByText(/Edited: now/)).toHaveTextContent('Edited: now patron, fixed. Roll back is off while the entry differs from what was accepted.')
  expect(screen.queryByRole('button', { name: 'Roll back' })).not.toBeInTheDocument()
})

test('a flexible edited entry counts its listed forms', () => {
  show({ origin: origin({ edited: true }), entry: entry({ kind: 'flexible', forms: [listed(1, 'patron'), listed(2, 'hint', { status: 'suggested' })] }) })
  expect(screen.getByText(/Edited: now/)).toHaveTextContent('Edited: now flexible with 2 forms.')
})

test('a new form heads the timeline with an ochre dot', () => {
  show({ forms: [pendingForm(92, 'patron')] })
  expect(screen.getByText(/^Fluency · /)).toBeInTheDocument()
  expect(screen.getByText(/Used the form/)).toHaveTextContent('Used the form patron on #40; waiting for you.')
})

test('an audit origin reads Term audit, accepted automatically or by the judge', () => {
  const { unmount } = render(
    <MemoryRouter>
      <EntryHistory slug="s" entry={entry()} origin={origin({ by: 'audit', proposal: audited('audit') })} forms={[]} busy={false} onRollBack={() => {}} />
    </MemoryRouter>,
  )
  expect(screen.getByText(/^Term audit · /)).toBeInTheDocument()
  expect(screen.getByText(/Accepted/)).toHaveTextContent('Accepted regular, automatically.')
  unmount()
  render(
    <MemoryRouter>
      <EntryHistory slug="s" entry={entry()} origin={origin({ by: 'audit', proposal: audited('judge') })} forms={[]} busy={false} onRollBack={() => {}} />
    </MemoryRouter>,
  )
  expect(screen.getByText(/Accepted/)).toHaveTextContent('Accepted regular, by the judge.')
})

test('Why Reference proposed it opens the reason in place', async () => {
  show({ origin: origin({ proposal: accepted({ note: 'Appears in every cafe scene' }) }) })
  expect(screen.queryByText('Appears in every cafe scene')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Why Reference proposed it' }))
  expect(screen.getByText('Appears in every cafe scene')).toBeInTheDocument()
})

test('with no origin the History section is left out', () => {
  show({ origin: null })
  expect(screen.queryByText('History')).not.toBeInTheDocument()
})

test('a line joins each dot to the next one, and the oldest step has none', () => {
  show({ forms: [pendingForm(92, 'patron')] })
  const steps = screen.getAllByRole('listitem')
  expect(steps).toHaveLength(3)
  expect(steps.map((step) => step.querySelectorAll('[data-testid="history-line"]').length)).toEqual([1, 1, 0])
})
