// Where the app's own sentences start on a proposal's note; the same rule as `agent_note` in app/reference_home.py.
const APP_SENTENCE = /\((?:Accepted automatically:|Accepted by|Flagged by|Answered by|Answered with|Merged into|Now the speaking style for|English from character )|\((?:[^()]|\([^()]*\))* answers \d+ of \d+ calls\)/

/** The note up to the first sentence the app added. */
export const ownWords = (note: string | null): string => (note ?? '').split(APP_SENTENCE, 1)[0].trim()

/** The agent's own words; with none, what stands inside the brackets of the app's first sentence. */
export function agentNote(note: string | null): string {
  const own = ownWords(note)
  const first = APP_SENTENCE.exec(note ?? '')
  if (own || !first) return own
  const rest = note!.slice(first.index + 1)
  const after = rest.search(APP_SENTENCE)
  return rest.slice(0, after < 0 ? undefined : after).trim().replace(/\)$/, '')
}

/** Why a flagged proposal is doubted: judged.gate, else judged.reason, else the text of "(Flagged by x: text)" at the end of the note. */
export function objection({ note, payload }: { note: string | null; payload: object }): string {
  const { judged } = payload as { judged?: { gate?: string; reason?: string } }
  const verdict = judged?.gate || judged?.reason
  if (verdict) return verdict
  const [, ...flags] = (note ?? '').split(/\(Flagged by [^:]*: /)
  // Another app sentence can follow the flag's own bracket.
  return ownWords(flags.at(-1) ?? '').replace(/\)$/, '')
}
