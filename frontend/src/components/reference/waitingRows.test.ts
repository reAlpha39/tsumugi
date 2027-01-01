import { describe, expect, test } from 'vitest'
import { auditProposal, contextProposal, proposal, styleGuideProposal } from '../../test/factories'
import { serveWaiting } from '../../test/waiting'
import type { AuditGroup, AuditProposal, GlossaryProposal, Proposal, ReferenceCounts } from '../../types'
import { character, characterProposal, familyProposal, identityProposal, speakerTag } from './characterFixtures'
import { flag, pendingForm } from './entryFixtures'
import { loadWaiting, type WaitingPage } from './waitingRows'

const none: ReferenceCounts = { glossary: 0, characters: 0, style_guide: 0, audit: 0 }
const all: ReferenceCounts = { glossary: 1, characters: 1, style_guide: 1, audit: 1 }

const term = (id: number, key: string, english: string, over: Partial<GlossaryProposal> = {}, category: 'concept' | 'person' = 'concept') =>
  proposal(id, { key, ...over, payload: { ...proposal(id).payload, english, category } })
const group = (spelling: string): AuditGroup => ({ spelling, spellings: [spelling], count: 1, line_ids: [1] })
const audited = (id: number, spellings: string[], over: Partial<AuditProposal> = {}, term_lines = 4) =>
  auditProposal(id, { ...over, payload: { ...auditProposal(id).payload, groups: spellings.map(group), term_lines } })

const read = (page: WaitingPage) => loadWaiting('s', all)[page]!

describe('a row of each kind', () => {
  test('a glossary proposal', async () => {
    serveWaiting({
      proposals: [
        term(1, '灯守り', 'lamp keeper', { status: 'flagged', note: 'A job. (Flagged by the judge: Two renderings.)' }),
        term(2, '星見坂', 'Hoshimizaka', { note: 'A slope. (澪 answers 3 of 4 calls)' }),
      ],
    })
    expect(await read('glossary')).toEqual([
      { id: 'p1', item: 'p1', japanese: '灯守り', english: 'lamp keeper', why: 'Two renderings.', pill: { label: 'Flagged', tone: 'crimson' } },
      { id: 'p2', item: 'p2', japanese: '星見坂', english: 'Hoshimizaka', why: 'A slope.', pill: { label: 'Proposed', tone: 'ochre' } },
    ])
  })

  test('a new form and a flagged form', async () => {
    serveWaiting({ forms: [pendingForm(4, 'patron', { reason: 'A paying one.' }), pendingForm(6, 'regular one')], flags: [flag(5, 'guest')] })
    expect(await read('glossary')).toEqual([
      { id: 'f4', item: 'f4', japanese: '常連さん', english: 'patron', why: 'A paying one.', pill: { label: 'New form', tone: 'ochre' } },
      { id: 'f6', item: 'f6', japanese: '常連さん', english: 'regular one', why: '', pill: { label: 'New form', tone: 'ochre' } },
      { id: 'x5', item: 'x5', japanese: '常連さん', english: 'guest', why: 'Not the same person', pill: { label: 'Flagged', tone: 'crimson' } },
    ])
  })

  test('a character proposal shows the English name, for a style the one the character has today', async () => {
    serveWaiting({
      proposals: [
        characterProposal({ id: 1, key: '店主' }, { is_new: true, name: 'Shopkeeper', style: 'Polite.', line_count: 18 }),
        characterProposal({ id: 2, key: '澪' }, { held: { name_en: 'Mio (old)', gender: '', notes: '' }, style: 'Brisk.', line_count: 1204 }),
        characterProposal({ id: 3, key: '凪', status: 'flagged' }, { style: 'Curt.', held: { name_en: 'Nagi', gender: '', notes: '' }, judged: { verdict: 'flag', reason: 'She is not curt.' } }),
      ],
      characters: [character({ id: 8, name_jp: '澪', name_en: 'Mio' })],
    })
    expect(await read('characters')).toEqual([
      { id: 'p1', item: 'p1', japanese: '店主', english: 'Shopkeeper', why: 'Polite.', pill: { label: 'New character', tone: 'ochre' } },
      { id: 'p2', item: 'p2', japanese: '澪', english: 'Mio', why: 'Brisk.', pill: { label: 'Style proposed', tone: 'ochre' } },
      { id: 'p3', item: 'p3', japanese: '凪', english: 'Nagi', why: 'She is not curt.', pill: { label: 'Flagged', tone: 'crimson' } },
    ])
  })

  test('a family name, the same person, a person’s name and a speaker without a character', async () => {
    serveWaiting({
      proposals: [familyProposal({ id: 1, note: 'From the roll call.' }), identityProposal({ id: 2 }), term(3, '由岐子', 'Yukiko', { note: 'A girl.' }, 'person')],
      speakers: [speakerTag('常連', 1204), speakerTag('猫', 1)],
    })
    expect(await read('characters')).toEqual([
      { id: 'n1', item: 'n1', japanese: '常坂一登', english: 'Tokisaka', why: 'From the roll call.', pill: { label: 'Family name', tone: 'ochre' } },
      { id: 'i2', item: 'i2', japanese: '桜来 瑞花 = 由岐子', english: '', why: '#5 says so.', pill: { label: 'Same person', tone: 'ochre' } },
      { id: 'g3', item: 'g3', japanese: '由岐子', english: 'Yukiko', why: 'A girl.', pill: { label: 'Proposed', tone: 'ochre' } },
      { id: 't常連', item: 't常連', japanese: '常連', english: '', why: '1,204 lines', pill: { label: 'Unnamed', tone: 'crimson' } },
      { id: 't猫', item: 't猫', japanese: '猫', english: '', why: '1 line', pill: { label: 'Unnamed', tone: 'crimson' } },
    ])
  })

  test('a flagged family name and a flagged same person give the objection', async () => {
    serveWaiting({
      proposals: [
        familyProposal({ id: 1, status: 'flagged', note: '(Flagged by the name check: Unknown name.)' }),
        identityProposal({ id: 2, status: 'flagged', note: '#5 says so. (Flagged by the judge: Two people.)' }),
      ],
    })
    expect((await read('characters')).map((r) => r.why)).toEqual(['Unknown name.', 'Two people.'])
  })

  test('a proposal the Judge flagged without a reason says what it would while it only waits', async () => {
    serveWaiting({
      proposals: [characterProposal({ id: 1, key: '凪', status: 'flagged' }, { style: 'Curt.', judged: { verdict: 'flag', reason: '' } })],
    })
    expect((await read('characters'))[0].why).toBe('Curt.')
  })

  test.each([
    [['clubroom', 'club room', 'club', 'room'], 'clubroom, 3 other renderings'],
    [['clubroom', 'club room'], 'clubroom, 1 other rendering'],
    [['clubroom'], 'clubroom'],
    [[], ''],
  ])('an audit term with the renderings %j says "%s"', async (spellings, english) => {
    serveWaiting({ audit: [audited(1, spellings, { key: '部室' })] })
    expect(await read('audit')).toEqual([{ id: 'a1', item: 'a1', japanese: '部室', english, why: 'No rendering has a clear majority.', pill: null }])
  })

  test('a flagged audit term', async () => {
    serveWaiting({ audit: [audited(1, ['clubroom'], { status: 'flagged', note: '(Flagged by the judge: Two rooms.)' })] })
    expect((await read('audit'))[0]).toMatchObject({ why: 'Two rooms.', pill: { label: 'Flagged', tone: 'crimson' } })
  })

  test.each([
    ['Runs the shop.', 'Runs the shop.'],
    ['(Answered with the fallback.)', 'Answered with the fallback.'],
  ])('a character proposal without a style gives the reason its note %j holds', async (note, why) => {
    serveWaiting({ proposals: [characterProposal({ id: 1, key: '店主', note }, { style: '' })] })
    expect((await read('characters'))[0].why).toBe(why)
  })

  test('a style guide proposal without a note shows its first rule, an old one the first line of its text, and has no item', async () => {
    serveWaiting({
      proposals: [
        // A rolled-back addition keeps an old text beside its rules.
        styleGuideProposal(1, { payload: { rules: ['- Keep honorifics.', '- No slang.'], text: 'Old guide', sample_line_ids: [] } }),
        styleGuideProposal(2, { status: 'flagged', payload: { text: '\nUse British spelling.\nNo slang.', sample_line_ids: [] } }),
        styleGuideProposal(3, { note: 'The text is British.' }),
        styleGuideProposal(4, { status: 'flagged', note: 'x (Flagged by the judge: Too broad.)' }),
      ],
    })
    expect(await read('style-guide')).toEqual([
      { id: 'p1', item: null, japanese: '', english: 'Style guide', why: 'Keep honorifics.', pill: { label: 'Proposed', tone: 'ochre' } },
      { id: 'p2', item: null, japanese: '', english: 'Style guide', why: 'Use British spelling.', pill: { label: 'Flagged', tone: 'crimson' } },
      { id: 'p3', item: null, japanese: '', english: 'Style guide', why: 'The text is British.', pill: { label: 'Proposed', tone: 'ochre' } },
      { id: 'p4', item: null, japanese: '', english: 'Style guide', why: 'Too broad.', pill: { label: 'Flagged', tone: 'crimson' } },
    ])
  })

  test('a sentence of the app gives way to the first rule of a style guide proposal, and stands when there is none', async () => {
    const note = '(Answered with the fallback.)'
    serveWaiting({
      proposals: [
        styleGuideProposal(1, { note, payload: { rules: ['- Keep honorifics.'], sample_line_ids: [] } }),
        styleGuideProposal(2, { note, payload: { text: '', sample_line_ids: [] } }),
      ],
    })
    expect((await read('style-guide')).map((r) => r.why)).toEqual(['Keep honorifics.', 'Answered with the fallback.'])
  })

  test('a Context proposal shows the first line of its text and stands first, as on its page', async () => {
    const payload = { text: 'A romance by the sea.\nIt is summer.', replaces: '', sample_line_ids: [] }
    serveWaiting({ proposals: [styleGuideProposal(1), contextProposal(2, { payload })] })
    const rows = await read('style-guide')
    expect(rows.map((r) => r.english)).toEqual(['Context', 'Style guide'])
    expect(rows[0]).toEqual({ id: 'p2', item: null, japanese: '', english: 'Context', why: 'A romance by the sea.', pill: { label: 'Proposed', tone: 'ochre' } })
  })
})

test('pending and flagged audit terms come in the order of the Audit page', async () => {
  serveWaiting({
    audit: [audited(5, ['a'], {}, 9), audited(3, ['a'], {}, 2), audited(4, ['a'], { status: 'flagged' }, 30), audited(2, ['a'], { status: 'flagged' }, 9)],
  })
  expect((await read('audit')).map((r) => r.id)).toEqual(['a4', 'a2', 'a5', 'a3'])
})

test('only what waits is read', async () => {
  const api = serveWaiting()
  const loads = loadWaiting('s', { ...none, audit: 2 })
  expect(Object.keys(loads)).toEqual(['audit'])
  await loads.audit
  expect(api.getAudit.mock.calls).toEqual([['s', 'pending'], ['s', 'flagged']])
  for (const [name, spy] of Object.entries(api)) if (name !== 'getAudit') expect(spy, name).not.toHaveBeenCalled()

  expect(loadWaiting('s', none)).toEqual({})
  expect(api.getAudit).toHaveBeenCalledTimes(2)
})

test('Glossary and Characters share one read of the glossary proposals, and no page reads its whole lists', async () => {
  const api = serveWaiting()
  await Promise.all(Object.values(loadWaiting('s', all)))
  expect(api.getProposals.mock.calls.map(([, kind]) => kind).sort()).toEqual(['character', 'context', 'family_name', 'glossary', 'identity', 'style_guide'])
  expect(api.getAudit.mock.calls.every(([, status]) => status)).toBe(true)
  expect(api.getGlossary).not.toHaveBeenCalled()
  expect(api.getStyleGuideHistory).not.toHaveBeenCalled()
})

test('a read that fails fails only the groups that need it', async () => {
  const api = serveWaiting({ audit: [audited(1, ['clubroom'])] })
  api.getSpeakers.mockRejectedValue(new Error('down'))
  const loads = loadWaiting('s', all)
  // Nobody awaits Characters here: vitest fails the run on an unhandled rejection.
  expect(await loads.audit).toHaveLength(1)
  expect(await loads.glossary).toEqual([])
  expect(await loads['style-guide']).toEqual([])
})

test('the rows of each page add up to the counts of the server (reference_counts.py)', async () => {
  const decided = (waiting: Proposal[]): Proposal[] =>
    waiting.flatMap((p, i) => [{ ...p, id: 100 + i, status: 'accepted' }, { ...p, id: 200 + i, status: 'rejected' }] as Proposal[])
  const open: Proposal[] = [
    term(1, '灯守り', 'lamp keeper'), term(2, '由岐子', 'Yukiko', { status: 'flagged' }, 'person'),
    characterProposal({ id: 3, key: '店主' }, { is_new: true }), familyProposal({ id: 4 }), identityProposal({ id: 5, status: 'flagged' }),
    styleGuideProposal(6), contextProposal(7, { status: 'flagged' }),
  ]
  serveWaiting({
    proposals: [...open, ...decided(open)],
    forms: [pendingForm(1, 'patron')],
    flags: [flag(2, 'guest')],
    speakers: [speakerTag('店主', 18), speakerTag('猫', 3)], // 店主 already waits as a proposal
    audit: [audited(8, ['a']), audited(9, ['a'], { status: 'flagged' }), audited(10, ['a'], { status: 'accepted' }), audited(11, ['a'], { status: 'rejected' }), audited(12, ['a'], { status: 'declined' })],
  })
  const loads = loadWaiting('s', all)
  const sizes = Object.fromEntries(await Promise.all(Object.entries(loads).map(async ([page, rows]) => [page, (await rows).length])))
  expect(sizes).toEqual({ glossary: 3, characters: 5, 'style-guide': 2, audit: 2 })
})
