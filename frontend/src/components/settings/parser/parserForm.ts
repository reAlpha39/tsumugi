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
    if ((control === 'object' || control === 'macros') && !isPlainObject(value)) return `${key} must be an object`
    if (control === 'macros' && !Object.values(value as object).every((meaning) => MEANINGS.has(meaning))) return `${key} meanings must be "first_person"`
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
  return message.match(/(?:unknown|invalid value for) parser_config key: ([^\s]+)|^(semantic_macros) conflicts/)?.slice(1).find(Boolean) ?? null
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

const MEANINGS = new Set(['first_person'])
const NAME_VARIABLES = new Set(['名前', '苗字'])
type MacroRow = [string, string]

// The macros control edits rows, so a repeated or empty tag stays visible until it is fixed; the config holds a mapping.
export function macroRows(value: unknown): MacroRow[] {
  if (Array.isArray(value)) return value as MacroRow[]
  return isPlainObject(value) ? Object.entries(value) as MacroRow[] : []
}

// The backend's simple tag rules; structural tags and collisions with the game's source are left to the server.
export function macroRowProblem(rows: MacroRow[], index: number): string | null {
  const tag = rows[index][0]
  if (tag === '') return 'Fill in or remove the empty tag.'
  if (/[\s[\]]/.test(tag)) return 'Write the tag name alone, with no spaces or brackets.'
  if (NAME_VARIABLES.has(tag)) return '名前 and 苗字 are name variables; they stay protected.'
  if (rows.findIndex(([other]) => other === tag) !== index) return 'Each tag can be listed once.'
  return null
}

export function macroProblems(config: Record<string, unknown>): Record<string, string> {
  const problems: Record<string, string> = {}
  for (const { key, control } of PARSER_KEYS) {
    if (control !== 'macros' || !Array.isArray(config[key])) continue
    const rows = macroRows(config[key])
    const problem = rows.map((_, index) => macroRowProblem(rows, index)).find(Boolean)
    if (problem) problems[key] = problem
  }
  return problems
}

// Macro rows back to the mapping the config holds; an empty mapping stays, so Edit as JSON shows the added key.
export function configFromForm(config: Record<string, unknown>): Record<string, unknown> {
  const macros = PARSER_KEYS.filter(({ key, control }) => control === 'macros' && Array.isArray(config[key]))
  return { ...config, ...Object.fromEntries(macros.map(({ key }) => [key, Object.fromEntries(macroRows(config[key]))])) }
}

// An empty number field or an empty macro mapping means off: the key is left out of the saved config.
export function savedConfig(config: Record<string, unknown>): Record<string, unknown> {
  const mapped = configFromForm(config)
  const off = (key: string, control: string) => (control === 'number' && mapped[key] === null)
    || (control === 'macros' && isPlainObject(mapped[key]) && Object.keys(mapped[key]).length === 0)
  const empty = new Set(PARSER_KEYS.filter(({ key, control }) => off(key, control)).map(({ key }) => key))
  return Object.fromEntries(Object.entries(mapped).filter(([key]) => !empty.has(key)))
}
