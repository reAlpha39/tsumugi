export type RunnerType = 'agy' | 'codex' | 'api'

export type RunnerChoice = {
  name: string
  type: RunnerType
  disabled?: boolean
  label?: string
}

/** Class for a select that carries a RunnerTypeTag: the name stops before the tag. */
export const TAGGED_SELECT = 'pr-16'

export function runnerTypeOf(
  runners: Pick<RunnerChoice, 'name' | 'type'>[],
  name: string | null | undefined,
): RunnerType | null {
  if (!name) return null
  return runners.find((r) => r.name === name)?.type ?? null
}
