import type { TemplateText, TryCell } from '../../types'

export interface StageState {
  saved: TemplateText
  edit: TemplateText | null
  idsText: string
  selected: number | null
  tryId: string | null
  columns: TemplateText[]
  cells: TryCell[]
}

const equal = (a: TemplateText, b: TemplateText) => a.system === b.system && a.user === b.user

export function initialStage(saved: TemplateText): StageState {
  return { saved, edit: null, idsText: '', selected: null, tryId: null, columns: [], cells: [] }
}
export function isDirty(s: StageState): boolean { return s.edit !== null && !equal(s.edit, s.saved) }
export function current(s: StageState): TemplateText { return s.edit ?? s.saved }
export function withEdit(s: StageState, part: 'system' | 'user', text: string): StageState {
  return { ...s, edit: { ...current(s), [part]: text } }
}
export function resetToDefault(s: StageState, def: TemplateText): StageState { return { ...s, edit: { ...def } } }
export function afterDiscard(s: StageState): StageState {
  return { ...s, edit: null, columns: s.columns.slice(0, 1), cells: s.cells.filter(cell => cell.column === 0) }
}
export function afterSave(s: StageState, saved: TemplateText): StageState {
  if (s.columns[1] && equal(s.columns[1], saved)) {
    return { ...s, saved, edit: null, columns: [saved], cells: s.cells.filter(cell => cell.column === 1).map(cell => ({ ...cell, column: 0 })) }
  }
  return { ...s, saved, edit: null, columns: [], cells: [] }
}
export function columnLabel(s: StageState, column: number): string {
  if (column === 0) return 'Saved template'
  return s.columns[1] && equal(s.columns[1], current(s)) ? 'Unsaved edit' : 'Unsaved edit, older text'
}
export function needsSaveWarning(s: StageState): boolean {
  return !!s.columns[1] && equal(s.columns[1], current(s)) && s.cells.some(cell => cell.column === 1 && cell.status === 'no_answer')
}
export function parseLineIds(text: string): { ids: number[]; bad: string[]; tooMany: boolean } {
  const ids: number[] = []
  const bad: string[] = []
  for (const token of text.split(/[\s,]+/).filter(Boolean)) {
    const value = token.startsWith('#') ? token.slice(1) : token
    if (!/^\d{1,15}$/.test(value)) { bad.push(token); continue }
    const id = Number(value)
    if (!ids.includes(id)) ids.push(id)
  }
  return { ids, bad, tooMany: ids.length > 20 }
}
export function withTryStarted(s: StageState, tryId: string, columns: TemplateText[]): StageState {
  return { ...s, tryId, columns: [...columns], cells: [] }
}
export function withCells(s: StageState, cells: TryCell[]): StageState { return { ...s, cells: [...cells] } }
