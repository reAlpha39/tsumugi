import { describe, expect, test } from 'vitest'
import { agentNote, objection } from './notes'

// The same sentences as in backend/tests/test_reference_home.py: a new one goes in both files.
const APP_SENTENCES = [
  '(Accepted automatically: 5 of 5 lines say "lamp keeper".)', '(Accepted by the judge: Fine.)', '(Flagged by the judge: Two renderings.)',
  '(Flagged by the name check: Unknown name.)', '(Answered by b: a refused it.)', '(Answered with the fallback.)', '(English from character 澪)',
  '(Merged into 澪: the speaker is that character now)', '(Now the speaking style for 澪)',
  '(澪 answers 3 of 4 calls)', '(澪(幼少) answers 3 of 4 calls)',
]

describe('agentNote', () => {
  test.each(APP_SENTENCES)('ends where the app begins: %s', (sentence) => {
    expect(agentNote(`A title (see line 4). ${sentence} (Accepted by the judge: Later.)`)).toBe('A title (see line 4).')
  })

  test('keeps any other bracket, and a source written without brackets', () => {
    expect(agentNote('A title (see line 4).')).toBe('A title (see line 4).')
    expect(agentNote('English from character 澪')).toBe('English from character 澪')
    expect(agentNote('English from character 澪 (Accepted by the judge: Fine.)')).toBe('English from character 澪')
    expect(agentNote(null)).toBe('')
  })

  test.each(APP_SENTENCES)('a note that is only %s gives what stands inside', (sentence) => {
    expect(agentNote(sentence)).toBe(sentence.slice(1, -1))
  })

  test.each([
    ['(Accepted by the judge: Same (both lines).)', 'Accepted by the judge: Same (both lines).'],
    ['(Answered by b: a refused (twice).) (Accepted by the judge: Fine.)', 'Answered by b: a refused (twice).'],
  ])('with nothing of its own, %s gives its first sentence', (stored, text) => {
    expect(agentNote(stored)).toBe(text)
  })
})

describe('objection', () => {
  const note = 'Seen twice. (Flagged by the judge: From the note.)'

  test.each([
    [{ gate: 'The check refused it.', reason: 'All samples agree.' }, 'The check refused it.'],
    [{ reason: 'Two renderings.' }, 'Two renderings.'],
    [{}, 'From the note.'],
    [undefined, 'From the note.'],
  ])('with the verdict %j is "%s"', (judged, text) => {
    expect(objection({ note, payload: { judged } })).toBe(text)
  })

  test.each([
    ['Seen twice. (Flagged by the name check: Not a name (a title).)', 'Not a name (a title).'],
    ['(Flagged by the judge: Two (or three) renderings.) (Answered by b: a refused it.)', 'Two (or three) renderings.'],
    ['(Flagged by the judge: Same name.) (澪 answers 3 of 4 calls)', 'Same name.'],
    ['Seen twice.', ''],
    ['(Flagged by the judge: )', ''],
    ['(Flagged by the judge: ) (Answered with the fallback.)', ''],
    [null, ''],
  ])('without a verdict reads the note %j', (stored, text) => {
    expect(objection({ note: stored, payload: {} })).toBe(text)
  })
})
