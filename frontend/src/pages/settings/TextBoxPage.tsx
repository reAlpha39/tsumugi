import { useContext, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { primaryButton, secondaryButton } from '../../components/common/buttons'
import { detailMessage } from '../../components/common/errors'
import { control, fieldLabel, input, textarea } from '../../components/settings/fieldStyles'
import { PartCard } from '../../components/settings/PartCard'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { EngineContext } from '../../context'
import { detectSpeakers, getProject, updateProject } from '../../services/api'
import type { ProjectOut, SpeakerDetection } from '../../types'

// The parser settings that decide where messages start and end; the lines only follow them after a re-import.
const REGION_SETTINGS: [key: string, words: string][] = [
  ['boundary_tags', 'boundary tags'],
  ['blank_line_ends_message', 'blank-line messages'],
  ['skip_blocks', 'skip blocks'],
  ['speaker_pattern', 'speaker pattern'],
  ['speaker_tag', 'speaker tag'],
  ['speaker_tag_pattern', 'speaker tag pattern'],
  ['speaker_tag_export', 'speaker tag export'],
  ['choice_pairs', 'choice pairs'],
  ['text_attrs', 'text attributes'],
]

/** The engines whose imports never read the Kirikiri parser keys: their scripts come out of the bundled-tool job. */
const PARSER_IS_KIRIKIRIS = new Set(['bgi', 'artemis'])

/** The region-shaping settings that differ, in words: "boundary tags and skip blocks". */
function regionChanges(before: Record<string, unknown>, after: Record<string, unknown>): string | null {
  const differs = (a: unknown, b: unknown) => JSON.stringify(a) !== JSON.stringify(b)
  const ruby = (config: Record<string, unknown>) => (config.tag_classes as { ruby?: unknown } | undefined)?.ruby
  const words = REGION_SETTINGS.filter(([key]) => differs(before[key], after[key])).map(([, w]) => w)
  if (differs(ruby(before), ruby(after))) words.push('ruby tag class')
  if (!words.length) return null
  return words.length === 1 ? words[0] : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`
}

function TextBoxSection({
  project,
  onDirtyChange,
}: {
  project: ProjectOut
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const [chars, setChars] = useState(String(project.chars_per_line))
  const [lines, setLines] = useState(String(project.lines_per_box))

  const { dirty, markSaved } = useBaseline({ chars, lines })
  useReportDirty(dirty, onDirtyChange)

  const onSave = async () => {
    const chars_per_line = Number(chars)
    const lines_per_box = Number(lines)
    if (![chars_per_line, lines_per_box].every((n) => Number.isInteger(n) && n >= 1)) {
      state.fail('Both sizes must be whole numbers of at least 1.')
      return
    }
    const saved = await state.save(() => updateProject(project.id, { chars_per_line, lines_per_box }))
    if (saved) {
      markSaved({ chars, lines })
    }
  }

  return (
    <PartCard title="Text box">
      <div className="flex gap-4">
        <label className="flex flex-col gap-1">
          <span className={fieldLabel}>Characters per line</span>
          <input type="number" className={`${control} w-28`} value={chars} onChange={(e) => setChars(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1">
          <span className={fieldLabel}>Lines per box</span>
          <input type="number" className={`${control} w-28`} value={lines} onChange={(e) => setLines(e.target.value)} />
        </label>
      </div>
      <SaveRow label="Save text box" state={state} onSave={onSave} />
    </PartCard>
  )
}

/** Siglus draws its messages in one font; an English-friendly one is named here and written into the built Gameexe. */
function MessageFontSection({
  project,
  onSaved,
  onDirtyChange,
}: {
  project: ProjectOut
  onSaved: () => void
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const config = project.parser_config
  const savedFont = typeof config.siglus_font === 'string' ? config.siglus_font : ''
  const [font, setFont] = useState(savedFont)
  const { dirty, markSaved } = useBaseline(font)
  useReportDirty(dirty, onDirtyChange)

  // The saved font changed from outside this field (the Parser editor): show it instead of the old text.
  const [seenFont, setSeenFont] = useState(savedFont)
  if (savedFont !== seenFont) {
    setSeenFont(savedFont)
    setFont(savedFont)
    markSaved(savedFont)
  }

  const onSave = async () => {
    const chosen = font.trim()
    // The config is read again here: an extraction that finished since the page opened stored keys this copy lacks.
    const saved = await state.save(async () => {
      const { siglus_font: _old, ...rest } = (await getProject(project.id)).parser_config
      return updateProject(project.id, { parser_config: chosen ? { ...rest, siglus_font: chosen } : rest })
    })
    if (!saved) return
    setFont(chosen)
    markSaved(chosen)
    onSaved()
  }

  const gameFont = typeof config.siglus_game_font === 'string' ? config.siglus_game_font : ''
  return (
    <PartCard title="Font">
      <input
        type="text"
        aria-label="Message font"
        aria-describedby="message-font-hint"
        className={`${input} max-w-sm`}
        placeholder={gameFont}
        value={font}
        onChange={(e) => setFont(e.target.value)}
      />
      <p id="message-font-hint" className="mt-1 text-muted">Pick a monospaced font such as ＭＳ ゴシック if English letters overlap in game</p>
      <SaveRow label="Save message font" state={state} onSave={() => void onSave()} />
    </PartCard>
  )
}

/** Reads the speaker convention out of the project's scripts and offers to save it; the finding is advice, not a save. */
function DetectSpeakers({
  found,
  onDetect,
  onApply,
}: {
  found: SpeakerDetection | null
  onDetect: () => void
  onApply: (keys: Record<string, unknown>) => void
}) {
  const hasKeys = found !== null && found.applies && Object.keys(found.keys).length > 0
  return (
    <div className="mt-3">
      <div className="flex items-center gap-3">
        <button type="button" className={secondaryButton} onClick={onDetect}>
          Detect speakers
        </button>
        {hasKeys && (
          <button type="button" className={primaryButton} onClick={() => onApply(found.keys)}>
            Apply
          </button>
        )}
      </div>
      {found && <p className="mt-1 text-muted">{found.applies ? found.summary : found.reason}</p>}
    </div>
  )
}

function ParserSection({
  project,
  onSaved,
  onDirtyChange,
}: {
  project: ProjectOut
  onSaved: () => void
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const [text, setText] = useState(JSON.stringify(project.parser_config, null, 2))
  const [current, setCurrent] = useState(project.parser_config) // as last saved
  const [reimport, setReimport] = useState<string | null>(null)
  const [found, setFound] = useState<SpeakerDetection | null>(null)

  const { dirty, markSaved } = useBaseline(text)
  useReportDirty(dirty, onDirtyChange)

  /** The editor's JSON as an object, or the reason it is not one (shown as the save failure). */
  const parseEditor = (): Record<string, unknown> | string => {
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      return 'The parser settings are not valid JSON.'
    }
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      return 'The parser settings must be a JSON object.'
    }
    return parsed as Record<string, unknown>
  }

  const onSave = async (apply?: Record<string, unknown>) => {
    const editor = parseEditor()
    if (typeof editor === 'string') {
      state.fail(editor)
      return
    }
    const parsed = { ...editor, ...apply }
    const saved = await state.save(() => updateProject(project.id, { parser_config: parsed }))
    if (!saved) return
    const normalized = JSON.stringify(saved.parser_config, null, 2)
    setText(normalized)
    markSaved(normalized)
    const changed = regionChanges(current, saved.parser_config)
    setReimport(changed && `Import again below to apply the new ${changed}.`)
    setCurrent(saved.parser_config)
    setFound(null)
    onSaved()
  }

  const onDetect = async () => {
    setFound(null)
    try {
      setFound(await detectSpeakers(project.id))
    } catch (err) {
      state.fail(detailMessage(err, 'Could not detect speakers.'))
    }
  }

  return (
    <PartCard title="Parser">
      <textarea
        aria-label="Parser settings"
        rows={12}
        spellCheck={false}
        className={textarea}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <p className="mt-1 text-muted">
        Boundary tags, skip blocks, the speaker pattern and tag, choice pairs, text attributes and the ruby tag class take
        effect after a re-import.
      </p>
      {project.reads_ks && <DetectSpeakers found={found} onDetect={() => void onDetect()} onApply={(keys) => void onSave(keys)} />}
      <SaveRow label="Save parser" state={state} onSave={() => void onSave()} note={reimport} />
    </PartCard>
  )
}

export function TextBoxPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed, refreshProject } = useSettingsData(slug)
  const { setDirty } = useSettings()
  const engine = useContext(EngineContext)
  const [boxDirty, setBoxDirty] = useState(false)
  const [parserDirty, setParserDirty] = useState(false)
  const [fontDirty, setFontDirty] = useState(false)
  useReportDirty(boxDirty || parserDirty || fontDirty, setDirty)
  const parserConfig = data?.project.parser_config
  const fontKeys = `${String(parserConfig?.siglus_font ?? '')}|${String(parserConfig?.siglus_game_font ?? '')}`
  const [parserKey, setParserKey] = useState(fontKeys)
  if (parserKey !== fontKeys && !parserDirty) setParserKey(fontKeys)

  return (
    <SectionPage
      title="Text box and parser"
      help="The size of the game's message box, and the settings that decide where messages start and end."
      failed={failed}
    >
      {data && (
        <>
          <TextBoxSection project={data.project} onDirtyChange={setBoxDirty} />
          {engine === 'siglus' && (
            <MessageFontSection project={data.project} onSaved={refreshProject} onDirtyChange={setFontDirty} />
          )}
          {/* The parser keys are read by the Kirikiri parser; a BGI or Artemis import never looks at them. */}
          {PARSER_IS_KIRIKIRIS.has(engine) ? (
            <PartCard id="parser" title="Parser">
              <p className="text-muted">
                The parser settings are Kirikiri&apos;s. This game&apos;s scripts come from Extract with bundled tools,
                so the message box size above is all that applies.
              </p>
            </PartCard>
          ) : (
            // Keyed on the font keys so a font save, which rewrites them, gives the editor the saved copy;
            // the key waits while the editor holds unsaved JSON.
            <ParserSection
              key={parserKey}
              project={data.project}
              onSaved={refreshProject}
              onDirtyChange={setParserDirty}
            />
          )}
        </>
      )}
    </SectionPage>
  )
}
