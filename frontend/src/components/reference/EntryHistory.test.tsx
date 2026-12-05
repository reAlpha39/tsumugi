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
  expect(screen.getByText(/Proposed/)).toHaveTextContent('Proposed regular, fixed; accepted')
})

test('an edited entry has no Roll back and says what changed', () => {
  show({ origin: origin({ edited: true }), entry: entry({ target_term: 'patron' }) })
  expect(screen.getByText('After it was accepted')).toBeInTheDocument()
  expect(screen.getByText(/Edited: now/)).toHaveTextContent('Edited: now patron, fixed')
  expect(screen.getByText(/Roll back is off/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Roll back' })).not.toBeInTheDocument()
})

test('a flexible edited entry counts its listed forms', () => {
  show({ origin: origin({ edited: true }), entry: entry({ kind: 'flexible', forms: [listed(1, 'patron'), listed(2, 'hint', { status: 'suggested' })] }) })
  expect(screen.getByText(/Edited: now/)).toHaveTextContent('Edited: now flexible with 2 forms')
})

test('a new form heads the timeline with an ochre dot', () => {
  show({ forms: [pendingForm(92, 'patron')] })
  expect(screen.getByText(/^Fluency · /)).toBeInTheDocument()
  expect(screen.getByText(/Used the form/)).toHaveTextContent('Used the form patron; waiting for you')
  expect(screen.getByRole('link', { name: /#40/ })).toBeInTheDocument()
})

test('an audit origin reads Term audit, accepted automatically or by the judge', () => {
  const { unmount } = render(
    <MemoryRouter>
      <EntryHistory slug="s" entry={entry()} origin={origin({ by: 'audit', proposal: audited('audit') })} forms={[]} busy={false} onRollBack={() => {}} />
    </MemoryRouter>,
  )
  expect(screen.getByText(/^Term audit · /)).toBeInTheDocument()
  expect(screen.getByText(/Accepted/)).toHaveTextContent('Accepted regular, automatically')
  unmount()
  render(
    <MemoryRouter>
      <EntryHistory slug="s" entry={entry()} origin={origin({ by: 'audit', proposal: audited('judge') })} forms={[]} busy={false} onRollBack={() => {}} />
    </MemoryRouter>,
  )
  expect(screen.getByText(/Accepted/)).toHaveTextContent('Accepted regular, by the judge')
})

test('a Reference origin with a note opens its reason in place', async () => {
  show({ origin: origin({ proposal: accepted({ note: 'Appears in every cafe scene' }) }) })
  expect(screen.queryByText('Appears in every cafe scene')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Proposed regular/ }))
  expect(screen.getByText('Appears in every cafe scene')).toBeInTheDocument()
})

test('with no origin the History section is left out', () => {
  show({ origin: null })
  expect(screen.queryByText('History')).not.toBeInTheDocument()
})

test('the steps are timeline items: an ochre new form, the filled current state, a muted origin', () => {
  show({ forms: [pendingForm(92, 'patron')] })
  const dots = screen.getAllByTestId('history-dot')
  expect(dots).toHaveLength(3)
  expect(dots[0]).toHaveClass('border-ochre', 'bg-surface')
  expect(dots[1]).toHaveClass('bg-indigo-solid')
  expect(dots[2]).toHaveClass('border-muted', 'bg-surface')
  expect(screen.getAllByRole('listitem')[0]).toHaveClass('last:before:hidden')
})

test('the current state is green when you accepted or edited the entry, blue when the judge or the audit accepted it', () => {
  const current = (o: Parameters<typeof origin>[0]) => {
    const { unmount } = render(
      <MemoryRouter>
        <EntryHistory slug="s" entry={entry()} origin={origin(o)} forms={[]} busy={false} onRollBack={() => {}} />
      </MemoryRouter>,
    )
    const cls = screen.getAllByTestId('history-dot')[0].className
    unmount()
    return cls.includes('border-moss') ? 'moss' : cls.includes('border-indigo-solid') ? 'indigo' : cls
  }
  const judged = (verdict: string) => accepted({ payload: { ...accepted().payload, judged: { verdict, reason: 'fits' } } })
  expect(current({})).toBe('moss') // you accepted it
  expect(current({ edited: true })).toBe('moss')
  expect(current({ proposal: judged('accept') })).toBe('indigo')
  expect(current({ proposal: judged('edit') })).toBe('indigo')
  expect(current({ proposal: judged('flag') })).toBe('moss') // flagged, then you accepted it
  expect(current({ by: 'audit', proposal: audited('audit') })).toBe('indigo')
  expect(current({ by: 'audit', proposal: audited('judge') })).toBe('indigo')
  expect(current({ by: 'audit', proposal: { ...audited('audit'), payload: { ...audited('audit').payload, accepted_by: undefined } } })).toBe('moss')
})
