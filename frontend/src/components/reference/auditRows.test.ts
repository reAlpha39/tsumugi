import { expect, test } from 'vitest'
import { auditProposal } from '../../test/factories'
import type { AuditPayload, AuditProposal } from '../../types'
import { acceptedBy, auditPill, auditSubline, buildAuditRows, filterAuditRows, findAuditRow } from './auditRows'

const item = (id: number, status: AuditProposal['status'], patch: Partial<AuditPayload> = {}, top: Partial<AuditProposal> = {}): AuditProposal => {
  const base = auditProposal(id)
  return auditProposal(id, { status, payload: { ...base.payload, ...patch }, ...top })
}
const group = (spelling: string, spellings = [spelling]) => ({ spelling, spellings, count: 1, line_ids: [1] })

test('pending and flagged rows wait; the others go to their group in server order', () => {
  const rows = buildAuditRows([
    item(1, 'accepted'), item(2, 'pending'), item(3, 'declined'), item(4, 'flagged'), item(5, 'rejected'), item(6, 'accepted'), item(7, 'pending'),
  ])
  expect(rows.waiting.map((r) => r.id)).toEqual(['a2', 'a4', 'a7'])
  expect(rows.accepted.map((r) => r.id)).toEqual(['a1', 'a6'])
  expect(rows.declined.map((r) => r.id)).toEqual(['a3'])
  expect(rows.rejected.map((r) => r.id)).toEqual(['a5'])
})

test('the subline joins the spellings with ·', () => {
  expect(auditSubline(item(1, 'pending', { groups: [group('Haneyasumi'), group('Hayasume')] }))).toBe('Haneyasumi · Hayasume')
})

test('an accepted subline reads english · automatically, · by the judge or · by you', () => {
  expect(auditSubline(item(1, 'accepted', { english: 'Ria', accepted_by: 'audit' }))).toBe('Ria · automatically')
  expect(auditSubline(item(2, 'accepted', { english: 'Ria', accepted_by: 'judge' }))).toBe('Ria · by the judge')
  expect(auditSubline(item(3, 'accepted', { english: 'Ria' }))).toBe('Ria · by you')
  expect(acceptedBy(item(4, 'accepted', { accepted_by: 'audit' }))).toBe('automatically')
  expect(acceptedBy(item(5, 'accepted'))).toBe('by you')
})

test('a flagged row has the Flagged pill; an edited accepted row has Edited since accepted', () => {
  expect(auditPill(item(1, 'flagged'))).toEqual({ label: 'Flagged', tone: 'crimson' })
  expect(auditPill(item(2, 'pending'))).toBeNull()
  expect(auditPill(item(3, 'accepted', { live: { state: 'edited' } }))).toEqual({ label: 'Edited since accepted', tone: 'indigo' })
  expect(auditPill(item(4, 'accepted', { live: { state: 'same' } }))).toBeNull()
})

test('search matches the key, the english and any spelling, folding width and case', () => {
  const rows = buildAuditRows([
    item(1, 'pending', { english: 'Ria', groups: [group('Ria')] }, { key: '莉亜' }),
    item(2, 'accepted', { english: 'Weighing', groups: [group('Weighing', ['Weighing', 'Scales'])] }, { key: '天秤' }),
  ])
  const ids = (q: string) => Object.values(filterAuditRows(rows, 'all', q)).flat().map((r) => r.id)
  expect(ids('莉')).toEqual(['a1'])
  expect(ids('ＲＩＡ')).toEqual(['a1'])
  expect(ids('weigh')).toEqual(['a2'])
  expect(ids('SCALES')).toEqual(['a2'])
  expect(ids('zzz')).toEqual([])
})

test('each filter keeps only its group; all keeps the four', () => {
  const rows = buildAuditRows([item(1, 'pending'), item(2, 'accepted'), item(3, 'declined'), item(4, 'rejected')])
  const count = (f: Parameters<typeof filterAuditRows>[1]) => {
    const out = filterAuditRows(rows, f, '')
    return [out.waiting.length, out.accepted.length, out.declined.length, out.rejected.length]
  }
  expect(count('all')).toEqual([1, 1, 1, 1])
  expect(count('waiting')).toEqual([1, 0, 0, 0])
  expect(count('accepted')).toEqual([0, 1, 0, 0])
  expect(count('declined')).toEqual([0, 0, 1, 0])
  expect(count('rejected')).toEqual([0, 0, 0, 1])
})

test('findAuditRow finds a<id> and returns null for a stale id', () => {
  const rows = buildAuditRows([item(1, 'pending'), item(2, 'rejected')])
  expect(findAuditRow(rows, 'a2')?.item.id).toBe(2)
  expect(findAuditRow(rows, 'a9')).toBeNull()
  expect(findAuditRow(rows, null)).toBeNull()
})
