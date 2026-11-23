import { EXTRACTION_KEYS, PARSER_KEYS } from './parserKeys'

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false
  const prototype = Object.getPrototypeOf(value)
  return prototype === Object.prototype || prototype === null
}

export function formProblem(config: Record<string, unknown>): string | null {
  const known = new Set([...PARSER_KEYS.map(({ key }) => key), ...EXTRACTION_KEYS])
  const unknown = Object.keys(config).find((key) => !known.has(key))
  if (unknown) return `unknown parser_config key: ${unknown}`

  for (const { key, control } of PARSER_KEYS) {
    if (!(key in config)) continue
    const value = config[key]
    if (control === 'toggle' && typeof value !== 'boolean') return `${key} must be on or off`
    if ((control === 'tags' || control === 'names') && (!Array.isArray(value) || !value.every((item) => typeof item === 'string'))) {
      return `${key} must be a list of names`
    }
    if (control === 'pairs' && (!Array.isArray(value) || !value.every((item) => Array.isArray(item) && item.length === 2 && item.every((side) => typeof side === 'string')))) {
      return `${key} must be a list of pairs`
    }
    if (control === 'pattern' && value !== null && typeof value !== 'string') return `${key} must be text`
    if (control === 'tagAttr' && value !== null && (typeof value !== 'string' || (value.match(/\./g) ?? []).length !== 1)) {
      return `${key} must be "tag.attribute"`
    }
    if (control === 'object' && !isPlainObject(value)) return `${key} must be an object`
    if (control === 'number' && value !== null && typeof value !== 'number') return `${key} must be a number`
  }
  return null
}

export function emptyProblems(config: Record<string, unknown>): Record<string, string> {
  const problems: Record<string, string> = {}
  const message = 'Fill in or remove the empty value.'
  for (const { key, control } of PARSER_KEYS) {
    const value = config[key]
    if (control === 'tags' || control === 'names') {
      if (Array.isArray(value) && value.some((item) => item === '')) problems[key] = message
    } else if (control === 'pairs') {
      if (Array.isArray(value) && value.some((pair) => Array.isArray(pair) && pair.some((side) => side === ''))) problems[key] = message
    } else if (control === 'tagAttr') {
      if (typeof value === 'string' && value.split('.').some((side) => side === '')) problems[key] = message
    } else if (key === 'speaker_pattern' && value === '') {
      problems[key] = message
    }
  }
  return problems
}

export function keyFromSaveError(message: string | null): string | null {
  if (!message) return null
  return message.match(/(?:unknown|invalid value for) parser_config key: ([^\s]+)/)?.[1] ?? null
}

// A number outside its range or not whole; the form shows it on the block and refuses to save.
export function numberProblems(config: Record<string, unknown>): Record<string, string> {
  const problems: Record<string, string> = {}
  for (const { key, control, min, max } of PARSER_KEYS) {
    const value = config[key]
    if (control !== 'number' || typeof value !== 'number') continue
    if (!Number.isInteger(value) || (min !== undefined && value < min) || (max !== undefined && value > max)) {
      problems[key] = `A whole number from ${min} to ${max}.`
    }
  }
  return problems
}

// An empty number field means off: the key is left out of the saved config, never saved as null.
export function savedConfig(config: Record<string, unknown>): Record<string, unknown> {
  const empty = new Set(PARSER_KEYS.filter(({ key, control }) => control === 'number' && config[key] === null).map(({ key }) => key))
  return Object.fromEntries(Object.entries(config).filter(([key]) => !empty.has(key)))
}
