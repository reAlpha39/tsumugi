import { describe, expect, test } from 'vitest'
import { DEFAULTS_SENTENCE, EXTRACTION_KEYS, PARSER_GROUPS, PARSER_KEYS } from './parserKeys'
import { configFromForm, emptyProblems, formProblem, keyFromSaveError, macroProblems, numberProblems, savedConfig } from './parserForm'

const daunyasan = {
  blank_line_ends_message: true,
  speaker_tag: 'Talk.name',
  speaker_tag_export: false,
  speaker_tag_shown_after_slash: true,
  speaker_tag_keep: ['心の声'],
}

const defaults = Object.fromEntries(PARSER_KEYS.map(({ key, defaultValue }) => [key, defaultValue]))

describe('parser form rules', () => {
  test('accepts empty, existing project and complete default configs', () => {
    expect(formProblem({})).toBeNull()
    expect(formProblem(daunyasan)).toBeNull()
    expect(formProblem({ ...defaults, siglus_font: 'ＭＳ ゴシック' })).toBeNull()
  })

  test('keeps Japanese and slash-containing names intact through JSON', () => {
    const config = { speaker_tag_keep: ['トモコさん/？？？', '女子生徒Ａ・Ｂ', 'Female Student A'] }
    expect(formProblem(config)).toBeNull()
    expect(JSON.parse(JSON.stringify(config))).toEqual(config)
  })

  test('reports each unsupported value in schema order', () => {
    expect(formProblem({ speaker_tag_keep: '心の声' })).toBe('speaker_tag_keep must be a list of names')
    expect(formProblem({ boundary_tags: [1] })).toBe('boundary_tags must be a list of names')
    expect(formProblem({ skip_blocks: [['a']] })).toBe('skip_blocks must be a list of pairs')
    expect(formProblem({ speaker_pattern: 3 })).toBe('speaker_pattern must be text')
    expect(formProblem({ speaker_tag: 'Talk' })).toBe('speaker_tag must be "tag.attribute"')
    expect(formProblem({ tag_classes: [] })).toBe('tag_classes must be an object')
    expect(formProblem({ blank_line_ends_message: 'yes' })).toBe('blank_line_ends_message must be on or off')
    expect(formProblem({ bogus: 1 })).toBe('unknown parser_config key: bogus')
  })

  test('allows nullable pattern and extraction settings', () => {
    expect(formProblem({ speaker_pattern: null, speaker_tag_pattern: null, speaker_tag: null,
      siglus_const_profile: 2, siglus_game_font: null, advhd_reader: 'cp932-3', hibiki_row_cap: 61 })).toBeNull()
    expect(EXTRACTION_KEYS).toContain('siglus_font')
    expect(EXTRACTION_KEYS).toContain('game_symbols')
    expect(EXTRACTION_KEYS).not.toContain('hibiki_row_cap')
  })

  test('the English row limit is a whole number from 32 to 255; empty is off and drops the key', () => {
    const macros = { semantic_macros: { 一人称: 'first_person' } }
    const set = { ...macros, hibiki_row_cap: 61 }
    expect(formProblem(set)).toBeNull()
    expect(numberProblems(set)).toEqual({})
    expect(savedConfig(set)).toEqual(set)
    expect(formProblem({ ...macros, hibiki_row_cap: null })).toBeNull()
    expect(savedConfig({ ...macros, hibiki_row_cap: null })).toEqual(macros)
    for (const bad of [31, 256, 61.5]) {
      expect(numberProblems({ hibiki_row_cap: bad })).toEqual({ hibiki_row_cap: 'A whole number from 32 to 255.' })
    }
    expect(formProblem({ hibiki_row_cap: '61' })).toBe('hibiki_row_cap must be a number')
    expect(savedConfig(macros)).toEqual(macros)
  })

  test('meaningful macro rows save as a mapping; no rows or an empty mapping drops the key', () => {
    const rows = { semantic_macros: [['一人称', 'first_person'], ['自分', 'first_person']], hibiki_row_cap: 61 }
    expect(macroProblems(rows)).toEqual({})
    expect(savedConfig(rows)).toEqual({ semantic_macros: { 一人称: 'first_person', 自分: 'first_person' }, hibiki_row_cap: 61 })
    expect(savedConfig({ semantic_macros: { 一人称: 'first_person' }, hibiki_row_cap: 61 })).toEqual({ semantic_macros: { 一人称: 'first_person' }, hibiki_row_cap: 61 })
    expect(savedConfig({ semantic_macros: [], speaker_tag_export: false })).toEqual({ speaker_tag_export: false })
    expect(savedConfig({ semantic_macros: {}, speaker_tag_export: false })).toEqual({ speaker_tag_export: false })
    expect(configFromForm({ semantic_macros: [] })).toEqual({ semantic_macros: {} })
    expect(configFromForm(rows)).toEqual({ semantic_macros: { 一人称: 'first_person', 自分: 'first_person' }, hibiki_row_cap: 61 })
  })

  test('refuses an empty, spaced, bracketed, name-variable or repeated macro tag', () => {
    const problem = (tags: string[]) => macroProblems({ semantic_macros: tags.map((tag) => [tag, 'first_person']) }).semantic_macros
    expect(problem([''])).toBe('Fill in or remove the empty tag.')
    for (const bad of ['一 人称', '一人称\u3000', '[一人称]', '一人称]']) expect(problem([bad])).toBe('Write the tag name alone, with no spaces or brackets.')
    expect(problem(['名前'])).toBe('名前 and 苗字 are name variables; they stay protected.')
    expect(problem(['一人称', '一人称'])).toBe('Each tag can be listed once.')
    expect(problem(['一人称', 'self-name_2'])).toBeUndefined()
  })

  test('a meaningful macro mapping opens in the form only with known meanings', () => {
    expect(formProblem({ semantic_macros: { 一人称: 'first_person' } })).toBeNull()
    expect(formProblem({ semantic_macros: { 一人称: 'I' } })).toBe('semantic_macros meanings must be "first_person"')
    expect(formProblem({ semantic_macros: [['一人称', 'first_person']] })).toBe('semantic_macros must be an object')
  })

  test('marks empty chips and incomplete pairs, attributes and patterns', () => {
    expect(emptyProblems({ boundary_tags: ['p', ''], skip_blocks: [['a', '']], speaker_tag: 'Talk.', speaker_pattern: '' })).toEqual({
      boundary_tags: 'Fill in or remove the empty value.',
      skip_blocks: 'Fill in or remove the empty value.',
      speaker_tag: 'Fill in or remove the empty value.',
      speaker_pattern: 'Fill in or remove the empty value.',
    })
    expect(emptyProblems(daunyasan)).toEqual({})
  })

  test('extracts the parser key from save errors', () => {
    expect(keyFromSaveError('invalid value for parser_config key: speaker_pattern')).toBe('speaker_pattern')
    expect(keyFromSaveError('unknown parser_config key: bogus')).toBe('bogus')
    expect(keyFromSaveError('semantic_macros conflicts with a tag class or structural tag')).toBe('semantic_macros')
    expect(keyFromSaveError('Could not save.')).toBeNull()
    expect(keyFromSaveError(null)).toBeNull()
  })

  test('schema keys are unique and belong to a declared group', () => {
    expect(new Set(PARSER_KEYS.map(({ key }) => key)).size).toBe(PARSER_KEYS.length)
    expect(PARSER_KEYS.every(({ group }) => PARSER_GROUPS.some(({ id }) => id === group))).toBe(true)
    expect(DEFAULTS_SENTENCE).toContain('Messages end at p, cm or er')
  })
})
