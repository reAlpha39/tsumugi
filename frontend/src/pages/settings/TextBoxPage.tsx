import { useContext, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { control, fieldLabel, textarea } from '../../components/settings/fieldStyles'
import { PartCard } from '../../components/settings/PartCard'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { EngineContext } from '../../context'
import { updateProject } from '../../services/api'
import type { ProjectOut } from '../../types'

// The parser settings that decide where messages start and end; the lines only follow them after a re-import.
const REGION_SETTINGS: [key: string, words: string][] = [
  ['boundary_tags', 'boundary tags'],
  ['blank_line_ends_message', 'blank-line messages'],
  ['skip_blocks', 'skip blocks'],
  ['speaker_pattern', 'speaker pattern'],
  ['speaker_tag', 'speaker tag'],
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

function ParserSection({
  project,
  onDirtyChange,
}: {
  project: ProjectOut
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const [text, setText] = useState(JSON.stringify(project.parser_config, null, 2))
  const [current, setCurrent] = useState(project.parser_config) // as last saved
  const [reimport, setReimport] = useState<string | null>(null)

  const { dirty, markSaved } = useBaseline(text)
  useReportDirty(dirty, onDirtyChange)

  const onSave = async () => {
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      state.fail('The parser settings are not valid JSON.')
      return
    }
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      state.fail('The parser settings must be a JSON object.')
      return
    }
    const saved = await state.save(() => updateProject(project.id, { parser_config: parsed as Record<string, unknown> }))
    if (!saved) return
    const normalized = JSON.stringify(saved.parser_config, null, 2)
    setText(normalized)
    markSaved(normalized)
    const changed = regionChanges(current, saved.parser_config)
    setReimport(changed && `Import again below to apply the new ${changed}.`)
    setCurrent(saved.parser_config)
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
      <SaveRow label="Save parser" state={state} onSave={() => void onSave()} note={reimport} />
    </PartCard>
  )
}

export function TextBoxPage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty } = useSettings()
  const engine = useContext(EngineContext)
  const [boxDirty, setBoxDirty] = useState(false)
  const [parserDirty, setParserDirty] = useState(false)
  useReportDirty(boxDirty || parserDirty, setDirty)

  return (
    <SectionPage
      title="Text box and parser"
      help="The size of the game's message box, and the settings that decide where messages start and end."
      failed={failed}
    >
      {data && (
        <>
          <TextBoxSection project={data.project} onDirtyChange={setBoxDirty} />
          {/* The parser keys are read by the Kirikiri parser; a BGI or Artemis import never looks at them. */}
          {PARSER_IS_KIRIKIRIS.has(engine) ? (
            <PartCard id="parser" title="Parser">
              <p className="text-muted">
                The parser settings are Kirikiri&apos;s. This game&apos;s scripts come from Extract with bundled tools,
                so the message box size above is all that applies.
              </p>
            </PartCard>
          ) : (
            <ParserSection project={data.project} onDirtyChange={setParserDirty} />
          )}
        </>
      )}
    </SectionPage>
  )
}
