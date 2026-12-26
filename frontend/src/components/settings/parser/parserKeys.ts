export type ParserControl = 'toggle' | 'tags' | 'names' | 'pairs' | 'pattern' | 'tagAttr' | 'object' | 'number' | 'macros'
export type ParserGroupId = 'messages' | 'speakers' | 'writing' | 'choices' | 'exe'

export interface ParserGroup {
  id: ParserGroupId
  label: string
  when: 'reimport' | 'build'
}

export interface ParserKeySpec {
  key: string
  label: string
  help: string
  group: ParserGroupId
  control: ParserControl
  defaultValue: unknown
  defaultWords: string
  addLabel?: string
  min?: number
  max?: number
  engines?: readonly string[] // offered only on these engines; absent means every engine
}

export const PARSER_GROUPS: readonly ParserGroup[] = [
  { id: 'messages', label: 'Messages', when: 'reimport' },
  { id: 'speakers', label: 'Speakers', when: 'reimport' },
  { id: 'writing', label: 'Writing speakers back', when: 'build' },
  { id: 'choices', label: 'Choices and text', when: 'reimport' },
  { id: 'exe', label: 'Game exe', when: 'build' },
]

export const PARSER_KEYS: readonly ParserKeySpec[] = [
  {
    key: 'boundary_tags', label: 'Message ends', help: 'Tags that end a message.',
    group: 'messages', control: 'tags', defaultValue: ['p', 'cm', 'er'], defaultWords: 'p, cm, er', addLabel: '+ Tag',
  },
  {
    key: 'blank_line_ends_message', label: 'Blank line ends a message', help: 'For scripts with no end tag between messages.',
    group: 'messages', control: 'toggle', defaultValue: false, defaultWords: 'off',
  },
  {
    key: 'skip_blocks', label: 'Skipped blocks', help: 'Code between these tags is never read.',
    group: 'messages', control: 'pairs', defaultValue: [['iscript', 'endscript'], ['macro', 'endmacro']],
    defaultWords: 'iscript … endscript, macro … endmacro', addLabel: '+ Pair',
  },
  {
    key: 'speaker_pattern', label: 'Speaker in the text', help: 'A pattern; group 1 is the name.',
    group: 'speakers', control: 'pattern', defaultValue: '^【(.+?)】', defaultWords: '^【(.+?)】',
  },
  {
    key: 'speaker_tag', label: 'Speaker tag', help: 'The tag and attribute that name the speaker.',
    group: 'speakers', control: 'tagAttr', defaultValue: null, defaultWords: 'none',
  },
  {
    key: 'speaker_tag_pattern', label: 'Speaker tag name', help: "A pattern on a tag's own name, as in [【澪】].",
    group: 'speakers', control: 'pattern', defaultValue: null, defaultWords: 'none',
  },
  {
    key: 'speaker_tag_export', label: 'Write English into the speaker tag', help: 'Off when the game looks the character up by this name.',
    group: 'writing', control: 'toggle', defaultValue: true, defaultWords: 'on',
  },
  {
    key: 'speaker_tag_shown_after_slash', label: 'Write the shown name after a slash', help: '莉愛 becomes 莉愛/Ria. Wins over the switch above.',
    group: 'writing', control: 'toggle', defaultValue: false, defaultWords: 'off',
  },
  {
    key: 'speaker_tag_keep', label: 'Names never written', help: 'Speakers the game hides; they stay as written.',
    group: 'writing', control: 'names', defaultValue: [], defaultWords: 'none', addLabel: '+ Name',
  },
  {
    key: 'choice_pairs', label: 'Choice tags', help: 'The text between these tags is a choice.',
    group: 'choices', control: 'pairs', defaultValue: [['link', 'endlink']], defaultWords: 'link … endlink', addLabel: '+ Pair',
  },
  {
    key: 'text_attrs', label: 'Text attributes', help: 'Tag attributes that hold text to translate.',
    group: 'choices', control: 'tags', defaultValue: [], defaultWords: 'none', addLabel: '+ Attribute',
  },
  {
    key: 'semantic_macros', label: 'Meaningful macros',
    help: 'Use meanings verified in the game; required variables stay protected. A first-person tag is written in English as I, me or my. Saving rechecks QC.',
    group: 'choices', control: 'macros', defaultValue: {}, defaultWords: 'none', addLabel: '+ Add tag', engines: ['hibiki'],
  },
  {
    key: 'tag_classes', label: 'Ruby tag class', help: 'Opens the JSON editor; it is an object.',
    group: 'choices', control: 'object',
    defaultValue: { keep: ['voice', 'wait', 'playse', 'font', 'resetfont', 'l', 'p'], reflow: ['r'], ruby: ['ruby'] },
    defaultWords: 'ruby',
  },
  {
    key: 'hibiki_row_cap', label: 'English row limit',
    help: 'Patches the game exe at Build so English rows can run to the box edge; Uninstall restores it. Set Text box width to match (50 for 61).',
    group: 'exe', control: 'number', defaultValue: null, defaultWords: 'off', min: 32, max: 255, engines: ['hibiki'],
  },
]

export const EXTRACTION_KEYS: readonly string[] = [
  'siglus_const_profile',
  'siglus_font',
  'siglus_game_font',
  'advhd_reader',
  'game_symbols',
  'bgi_default_font_size',
  'cs2_normal_chars',
]

export const DEFAULTS_SENTENCE = 'Messages end at p, cm or er; a speaker is read from 【name】 at the start of a line; choices are link … endlink.'

export function offeredOn(spec: ParserKeySpec, engine: string): boolean {
  return !spec.engines || spec.engines.includes(engine)
}

export function specFor(key: string): ParserKeySpec | undefined {
  return PARSER_KEYS.find((spec) => spec.key === key)
}
