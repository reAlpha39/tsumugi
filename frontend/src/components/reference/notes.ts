// Where the app's own sentences start on a proposal's note; the same rule as `agent_note` in app/reference_home.py.
const APP_SENTENCE = /\((?:Accepted automatically:|Accepted by|Flagged by|Answered by|Answered with|Merged into|Now the speaking style for|English from character )|\((?:[^()]|\([^()]*\))* answers \d+ of \d+ calls\)/

/** The agent's own words: the note up to the first sentence the app added. */
export function agentNote(note: string | null): string {
  return (note ?? '').split(APP_SENTENCE, 1)[0].trim()
}

/** Why a flagged proposal is doubted: judged.gate, else judged.reason, else the text of "(Flagged by x: text)" at the end of the note. */
export function objection({ note, payload }: { note: string | null; payload: object }): string {
  const { judged } = payload as { judged?: { gate?: string; reason?: string } }
  if (judged?.gate || judged?.reason) return judged.gate || judged.reason || ''
  const [, ...flags] = (note ?? '').split(/\(Flagged by [^:]*: /)
  // Another app sentence can follow the flag's own bracket.
  return agentNote(flags.at(-1) ?? '').replace(/\)$/, '')
}
