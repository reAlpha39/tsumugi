import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { auditProposal } from '../../test/factories'
import type { AuditGroup, AuditPayload, AuditProposal } from '../../types'
import { AuditCard } from './AuditCard'

const group = (spelling: string, line_ids: number[]): AuditGroup => ({ spelling, spellings: [spelling], count: line_ids.length, line_ids })
const withPayload = (id: number, patch: Partial<AuditPayload>, top: Partial<AuditProposal> = {}) => {
  const base = auditProposal(id)
  return auditProposal(id, { ...top, payload: { ...base.payload, ...patch } })
}

function mount(item: AuditProposal, busy = false) {
  const handlers = {
    onAccept: vi.fn(), onReject: vi.fn(), onRestore: vi.fn(), onRollback: vi.fn(),
  }
  render(<MemoryRouter><AuditCard slug="dc5" item={item} busy={busy} {...handlers} /></MemoryRouter>)
  return { ...handlers, card: screen.getByRole('article', { name: `${item.key} audit proposal` }) }
}

const five = ['Aa', 'Bb', 'Cc', 'Dd', 'Ee'].map((s, i) => group(s, [i * 10 + 1, i * 10 + 2]))

describe('AuditCard', () => {
  it('shows each rendering with its count and line links', () => {
    const { card } = mount(withPayload(1, { groups: [group('Haneyasumi', [812, 813, 814]), group('Hayasume', [903])] }))
    expect(within(card).getByText('"Haneyasumi"')).toBeInTheDocument()
    expect(within(card).getByText('3 lines')).toBeInTheDocument()
    expect(within(card).getByText('1 line')).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: '#812' })).toHaveAttribute('href', '/p/dc5/lines?line=812')
  })

  it('shows the first twelve links and how many more', () => {
    const ids = Array.from({ length: 15 }, (_, i) => 100 + i)
    const { card } = mount(withPayload(1, { groups: [group('Haneyasumi', ids)] }))
    expect(within(card).getAllByRole('link')).toHaveLength(12)
    expect(within(card).getByText('and 3 more')).toBeInTheDocument()
  })

  it('shows the not-found lines', () => {
    const { card } = mount(withPayload(1, { not_found: [977] }))
    expect(within(card).getByText('Not found in 1 line')).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: '#977' })).toBeInTheDocument()
  })

  it('shows the note', () => {
    const { card } = mount(auditProposal(1, { note: 'Two spellings of one place.' }))
    expect(within(card).getByText('Note')).toBeInTheDocument()
    expect(within(card).getByText('Two spellings of one place.')).toBeInTheDocument()
  })

  it('says why a proposal waits', () => {
    const cases: [AuditPayload['decision'], string][] = [
      ['no_majority', 'No rendering has a clear majority.'],
      ['not_found', 'Too many lines leave it out or render it another way.'],
      ['majority', 'Most lines agree, but the run did not settle it.'],
      ['consistent', 'Every line agrees, but the run stopped before accepting it.'],
    ]
    for (const [decision, text] of cases) {
      const { card } = mount(withPayload(1, { decision }))
      expect(within(card).getByText(text)).toBeInTheDocument()
      document.body.innerHTML = ''
    }
    const flagged = withPayload(2, { judged: { verdict: 'flag', reason: 'Reads as a title' } }, { status: 'flagged' })
    expect(mount(flagged).card).toHaveTextContent('Flagged by the judge: Reads as a title')
  })

  it('a consistent or majority proposal with not-found lines says why those lines hold it back', () => {
    const text = 'Some lines leave the term out (often a name said as he, she or you). Pick a rendering if those lines should use it, or reject the term.'
    for (const decision of ['consistent', 'majority'] as const) {
      const { card } = mount(withPayload(1, { decision, not_found: [977] }))
      expect(within(card).getByText(text)).toBeInTheDocument()
      expect(within(card).queryByText(/stopped before accepting|did not settle/)).not.toBeInTheDocument()
      document.body.innerHTML = ''
    }
    const { card } = mount(withPayload(1, { decision: 'consistent', not_found: [977], rolled_back: true }))
    expect(within(card).getByText(/^Rolled back:/)).toBeInTheDocument()
    expect(within(card).queryByText(text)).not.toBeInTheDocument()
  })

  it('a majority whose other renderings only clip the main one says why it waits', () => {
    const text = 'The other renderings are shorter forms of the main one. Use the main one, or keep them as flexible if the short forms read right.'
    const { card } = mount(withPayload(1, { decision: 'majority', short_forms: ["Valentine's"] }))
    expect(within(card).getByText(text)).toBeInTheDocument()
    expect(within(card).queryByText(/did not settle/)).not.toBeInTheDocument()
  })

  it('says the code check first when the judge was gated', () => {
    const flagged = withPayload(3, { judged: { verdict: 'flag', reason: 'Unsure', gate: 'Changes meaning' } }, { status: 'flagged' })
    const text = mount(flagged).card.textContent ?? ''
    expect(text).toContain('Why it was flagged: Changes meaning')
    expect(text.indexOf('Changes meaning')).toBeLessThan(text.indexOf('Flagged by the judge: Unsure'))
  })

  it('shows Waiting for a pending proposal', () => {
    const { card } = mount(auditProposal(1))
    expect(within(card).getByText('Waiting')).toBeInTheDocument()
  })

  it('Use this accepts that rendering as a fixed entry', async () => {
    const { card, onAccept } = mount(auditProposal(1))
    await userEvent.click(within(card).getByRole('button', { name: 'Use Hayasume' }))
    expect(onAccept).toHaveBeenCalledWith(1, { english: 'Hayasume', kind: 'fixed' })
  })

  it('Keep selected as flexible accepts the selection with the first in group order as the main form', async () => {
    const { card, onAccept } = mount(auditProposal(1))
    await userEvent.click(within(card).getByRole('checkbox', { name: 'Hayasume' }))
    await userEvent.click(within(card).getByRole('checkbox', { name: 'Haneyasumi' }))
    await userEvent.click(within(card).getByRole('button', { name: 'Keep selected as flexible' }))
    expect(onAccept).toHaveBeenCalledWith(1, { english: 'Haneyasumi', kind: 'flexible', forms: ['Hayasume'] })
  })

  it('Keep selected needs two to four renderings', async () => {
    const { card } = mount(withPayload(1, { groups: five }))
    const keep = within(card).getByRole('button', { name: 'Keep selected as flexible' })
    expect(keep).toBeDisabled()
    const boxes = within(card).getAllByRole('checkbox')
    await userEvent.click(boxes[0])
    expect(keep).toBeDisabled()
    await userEvent.click(boxes[1])
    expect(keep).toBeEnabled()
    expect(within(card).queryByText('At most 4 renderings.')).not.toBeInTheDocument()
    for (const box of boxes.slice(2)) await userEvent.click(box)
    expect(keep).toBeDisabled()
    expect(within(card).getByText('At most 4 renderings.')).toBeInTheDocument()
  })

  it('Not a term rejects', async () => {
    const { card, onReject } = mount(auditProposal(1))
    await userEvent.click(within(card).getByRole('button', { name: 'Not a term' }))
    expect(onReject).toHaveBeenCalledWith(1)
  })

  it('a waiting proposal with no rendering offers only Not a term', () => {
    const { card } = mount(withPayload(1, { groups: [], decision: 'not_found' }))
    expect(within(card).getAllByRole('button').map((b) => b.textContent)).toEqual(['Not a term'])
  })

  it('disables the actions while busy', () => {
    const { card } = mount(auditProposal(1), true)
    expect(within(card).getByRole('button', { name: 'Not a term' })).toBeDisabled()
    expect(within(card).getByRole('button', { name: 'Use Hayasume' })).toBeDisabled()
  })

  it('an accepted proposal says who accepted it and offers Roll back', async () => {
    const accepted = (patch: Partial<AuditPayload>) =>
      withPayload(1, { english: 'Haneyasumi', forms: ['Hayasume'], kind: 'flexible', ...patch }, { status: 'accepted' })
    const first = mount(accepted({ accepted_by: 'audit' }))
    expect(within(first.card).getByText('Accepted automatically')).toBeInTheDocument()
    expect(within(first.card).getByText('Flexible')).toBeInTheDocument()
    expect(first.card).toHaveTextContent('Haneyasumi')
    expect(first.card).toHaveTextContent('Hayasume')
    await userEvent.click(within(first.card).getByRole('button', { name: 'Roll back' }))
    expect(first.onRollback).toHaveBeenCalledWith(1)
    document.body.innerHTML = ''
    expect(mount(accepted({ accepted_by: 'judge', judged: { verdict: 'accept', reason: 'ok' } })).card).toHaveTextContent('Accepted by the judge')
    document.body.innerHTML = ''
    const afterFlag = mount(accepted({ judged: { verdict: 'flag', reason: 'Unsure' } }))
    expect(within(afterFlag.card).getByText('Accepted by you')).toBeInTheDocument()
    document.body.innerHTML = ''
    const byYou = mount(accepted({ kind: 'fixed' }))
    expect(within(byYou.card).getByText('Accepted by you')).toBeInTheDocument()
    expect(within(byYou.card).getByText('Fixed')).toBeInTheDocument()
  })

  it('Roll back is disabled with its reason when the entry was edited', () => {
    const edited = withPayload(1, { live: { state: 'edited' } }, { status: 'accepted' })
    const { card } = mount(edited)
    expect(within(card).getByRole('button', { name: 'Roll back' })).toBeDisabled()
    expect(within(card).getByText('Edited in Glossary since it was accepted. Change it there.')).toBeInTheDocument()
  })

  it('an edited fixed entry with an empty forms list shows the normal edited reason', () => {
    const fixed = withPayload(1, { kind: 'fixed', forms: [], live: { state: 'edited' } }, { status: 'accepted' })
    const { card } = mount(fixed)
    expect(within(card).getByText('Edited in Glossary since it was accepted. Change it there.')).toBeInTheDocument()
    expect(within(card).queryByText("A flexible entry can't be rolled back; change it in Settings > Glossary.")).not.toBeInTheDocument()
  })

  it('an edited flexible entry says it cannot be rolled back and where to change it', () => {
    const flexible = withPayload(1, { kind: 'flexible', forms: ['Hayasume'], live: { state: 'edited' } }, { status: 'accepted' })
    const { card } = mount(flexible)
    expect(within(card).getByRole('button', { name: 'Roll back' })).toBeDisabled()
    expect(within(card).getByText("A flexible entry can't be rolled back; change it in Settings > Glossary.")).toBeInTheDocument()
    expect(within(card).queryByText('Edited in Glossary since it was accepted. Change it there.')).not.toBeInTheDocument()
  })

  it('a rolled-back proposal says the audit will not ask again', () => {
    const { card } = mount(withPayload(1, { decision: 'consistent', rolled_back: true }))
    expect(within(card).getByText('Rolled back: the audit will not ask about this term again; decide it here.')).toBeInTheDocument()
    expect(within(card).queryByText('Every line agrees, but the run stopped before accepting it.')).not.toBeInTheDocument()
  })

  it('a rejected proposal offers Restore and a declined one nothing', async () => {
    const rejected = mount(auditProposal(1, { status: 'rejected' }))
    expect(within(rejected.card).getByText('Rejected')).toBeInTheDocument()
    await userEvent.click(within(rejected.card).getByRole('button', { name: 'Restore' }))
    expect(rejected.onRestore).toHaveBeenCalledWith(1)
    document.body.innerHTML = ''
    const declined = mount(auditProposal(2, { status: 'declined' }))
    expect(within(declined.card).getByText('Declined')).toBeInTheDocument()
    expect(within(declined.card).queryAllByRole('button')).toHaveLength(0)
  })

  it('the Japanese term is marked lang ja', () => {
    const { card } = mount(auditProposal(1))
    expect(within(card).getByRole('heading', { level: 2 })).toHaveAttribute('lang', 'ja')
  })
})
