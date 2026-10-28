import { describe, expect, it } from 'vitest'
import type { TemplateText, TryCell } from '../../types'
import { initialStage, isDirty, current, withEdit, resetToDefault, afterDiscard, afterSave, columnLabel, needsSaveWarning, parseLineIds, withTryStarted, withCells } from './studioState'

const saved = Object.freeze({ system: 'system', user: 'user' })
const edit = Object.freeze({ system: 'new', user: 'user' })
const cell = (column: number, status: TryCell['status'] = 'done'): TryCell => Object.freeze({ line_id: 1, column, status, action: null, text: null, note: null, detail: null, reason: null, tokens_in: null, tokens_out: null })
const frozen = () => Object.freeze({ ...initialStage(saved), edit, idsText: '#1', selected: 1, tryId: 'try', columns: Object.freeze([saved, edit]) as unknown as TemplateText[], cells: Object.freeze([cell(0), cell(1, 'no_answer')]) as unknown as TryCell[] })

describe('studio state', () => {
  it('initializes and reads dirty/current state', () => {
    const s = initialStage(saved)
    expect(s).toEqual({ saved, edit: null, idsText: '', selected: null, tryId: null, columns: [], cells: [] })
    expect(isDirty(s)).toBe(false)
    expect(current(s)).toEqual(saved)
    expect(isDirty({ ...s, edit: { ...saved } })).toBe(false)
    expect(isDirty(frozen())).toBe(true)
    expect(current(frozen())).toEqual(edit)
  })
  it('edits and resets without mutating frozen state', () => {
    const s = frozen()
    expect(withEdit(s, 'user', 'changed').edit).toEqual({ system: 'new', user: 'changed' })
    expect(resetToDefault(s, saved).edit).toEqual(saved)
    expect(s.edit).toEqual(edit)
  })
  it('discards only the edit column and its cells', () => {
    const s = frozen()
    expect(afterDiscard(s)).toEqual({ ...s, edit: null, columns: [saved], cells: [cell(0)] })
    expect(s.columns).toHaveLength(2)
  })
  it('promotes matching edit results on save and clears stale results', () => {
    const s = frozen()
    expect(afterSave(s, edit)).toEqual({ ...s, saved: edit, edit: null, columns: [edit], cells: [cell(0, 'no_answer')] })
    expect(afterSave(s, saved)).toEqual({ ...s, saved, edit: null, columns: [], cells: [] })
    expect(afterSave(initialStage(saved), saved).columns).toEqual([])
    expect(s.cells[1].column).toBe(1)
  })
  it('labels stale results and warns only for the current edit column', () => {
    const s = frozen()
    expect(columnLabel(s, 0)).toBe('Saved template')
    expect(columnLabel(s, 1)).toBe('Unsaved edit')
    expect(needsSaveWarning(s)).toBe(true)
    const stale = withEdit(s, 'system', 'later')
    expect(columnLabel(stale, 1)).toBe('Unsaved edit, older text')
    expect(needsSaveWarning(stale)).toBe(false)
    expect(needsSaveWarning({ ...s, cells: [cell(0, 'no_answer')] })).toBe(false)
  })
  it('starts tries and replaces cells without mutating inputs', () => {
    const s = frozen()
    const columns = Object.freeze([saved]) as unknown as TemplateText[]
    const started = withTryStarted(s, 'next', columns)
    expect(started).toEqual({ ...s, tryId: 'next', columns, cells: [] })
    const cells = Object.freeze([cell(0)]) as unknown as TryCell[]
    expect(withCells(started, cells)).toEqual({ ...started, cells })
    expect(s.tryId).toBe('try')
  })
  it('parses ids, rejects bad tokens, deduplicates and detects the cap', () => {
    expect(parseLineIds('#3346 #3384, 2931\n#3346 foo')).toEqual({ ids: [3346, 3384, 2931], bad: ['foo'], tooMany: false })
    expect(parseLineIds(',, # ##1 -1 1234567890123456 001 1')).toEqual({ ids: [1], bad: ['#', '##1', '-1', '1234567890123456'], tooMany: false })
    expect(parseLineIds(Array.from({ length: 21 }, (_, i) => i + 1).join(' ')).tooMany).toBe(true)
    expect(parseLineIds('')).toEqual({ ids: [], bad: [], tooMany: false })
  })
})
