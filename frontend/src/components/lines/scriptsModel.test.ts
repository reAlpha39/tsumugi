import { describe, expect, it } from 'vitest'
import type { FileOut } from '../../types'
import { agentNote, isAgentChange, sceneProgress } from './scriptsModel'

describe('agent notes', () => {
  it.each([
    ['review', 'Review checked'], ['fluency', 'Fluency rewrote'], ['escalate', 'Escalate rewrote'],
    ['autofix', 'Auto-fix changed it'], ['route_review', 'Read-through rewrote'], ['rereview', 'Re-review changed it'], ['human', 'You edited'], ['draft', null], [null, null],
  ])('maps %s', (stage, note) => expect(agentNote(stage)).toBe(note))
  it.each(['review', 'fluency', 'escalate', 'autofix', 'route_review', 'rereview'])('recognizes %s as an agent change', (stage) => expect(isAgentChange(stage)).toBe(true))
  it.each(['human', 'draft', null])('does not count %s as an agent change', (stage) => expect(isAgentChange(stage)).toBe(false))
})

describe('scene progress', () => {
  const file = (lines: number, by_status: FileOut['by_status']): FileOut => ({ id: 1, relative_path: 'scene.ks', lines, by_status, triage: 0 })
  it('shows all accepted', () => expect(sceneProgress(file(412, { accepted: 400, reviewed: 10, approved: 2 }))).toEqual({ accepted: 412, drafted: 0, text: 'All accepted' }))
  it('shows not started', () => expect(sceneProgress(file(290, {}))).toEqual({ accepted: 0, drafted: 0, text: 'Not started' }))
  it('shows partial progress', () => expect(sceneProgress(file(126, { accepted: 100, reviewed: 3, approved: 1, drafted: 14 }))).toEqual({ accepted: 104, drafted: 14, text: '104 accepted, 14 drafted of 126' }))
})
