import { describe, expect, it } from 'vitest'
import { resultCells } from './resultCells'

describe('resultCells', () => {
  it('is empty for a pipeline run', () => {
    expect(resultCells('pipeline', { accepted: 3 })).toEqual([])
  })

  it('shows a Reference run, with the judge only when it ran', () => {
    const base = { asked: 1200, proposed: 14, declined: 2 }
    expect(resultCells('prepare', base)).toEqual([
      { label: 'Asked', value: '1,200' },
      { label: 'Proposed', value: '14' },
      { label: 'Declined', value: '2' },
    ])
    const judged = resultCells('prepare', { ...base, judge: { asked: 9, accepted: 5, edited: 1, flagged: 2, failed: 1 } })
    expect(judged.slice(3)).toEqual([{ label: 'Judge', value: '5 accepted, 1 edited, 2 flagged, 1 failed', tone: 'crimson' }])
    const quiet = resultCells('prepare', { ...base, judge: { asked: 4, accepted: 4, edited: 0, flagged: 0, failed: 0 } })
    expect(quiet.slice(3)).toEqual([{ label: 'Judge', value: '4 accepted' }])
    const none = resultCells('prepare', { ...base, judge: { asked: 0, accepted: 0, edited: 0, flagged: 0, failed: 0 } })
    expect(none.slice(3)).toEqual([{ label: 'Judge', value: '0 accepted' }])
  })

  it('shows an Audit terms run', () => {
    expect(resultCells('audit', { audit: { checked: 846, accepted: 22, judged: 8, declined: 3, waiting: 15, sent_back: 16 } })).toEqual([
      { label: 'Checked', value: '846' },
      { label: 'Accepted', value: '22' },
      { label: 'Settled by the Judge', value: '8' },
      { label: 'Declined', value: '3' },
      { label: 'Left for you', value: '15' },
      { label: 'Sent back', value: '16' },
    ])
  })

  it('leaves out a count the run has not written yet', () => {
    expect(resultCells('names', { names: { named: 39 } })).toEqual([{ label: 'Named', value: '39' }])
  })

  it('shows a Name speakers run', () => {
    expect(resultCells('names', { names: { named: 92, unnamed: 8 } })).toEqual([
      { label: 'Named', value: '92' },
      { label: 'Left unnamed', value: '8' },
    ])
  })

  it('shows an Extract run, unreadable scripts in crimson', () => {
    expect(resultCells('extract', { import: { new: 750, kept: 36409, moved: 0, orphaned: 0, unreadable: ['setup'] } })).toEqual([
      { label: 'New', value: '750' },
      { label: 'Kept', value: '36,409' },
      { label: 'Moved', value: '0' },
      { label: 'Orphaned', value: '0' },
      { label: 'Unreadable', value: '1', tone: 'crimson' },
    ])
  })

  it('is empty for a run from before its result was kept', () => {
    expect(resultCells('names', { runners: {} })).toEqual([])
    expect(resultCells('extract', {})).toEqual([])
    expect(resultCells('audit', { runners: {} })).toEqual([])
  })

  it('is empty for a Reference run that failed before its first batch', () => {
    expect(resultCells('prepare', { runners: {} })).toEqual([])
  })
})
