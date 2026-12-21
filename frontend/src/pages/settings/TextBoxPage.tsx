import { useContext, useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { control, fieldLabel, input } from '../../components/settings/fieldStyles'
import { PartCard } from '../../components/settings/PartCard'
import { ParserSection } from '../../components/settings/parser/ParserSection'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { EngineContext } from '../../context'
import { getProject, updateProject } from '../../services/api'
import type { ProjectOut } from '../../types'

/** Engines whose imports do not read Kirikiri parser keys. */
const PARSER_IS_KIRIKIRIS = new Set(['bgi', 'artemis'])

const MIN_FONT_SIZE = 8
const MAX_FONT_SIZE = 200

function TextBoxSection({
  project,
  hasFontSize,
  onSaved,
  onDirtyChange,
}: {
  project: ProjectOut
  /** BGI draws each message at a font size the build can lower. */
  hasFontSize: boolean
  onSaved: () => void
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const [chars, setChars] = useState(String(project.chars_per_line))
  const [lines, setLines] = useState(String(project.lines_per_box))
  const savedSize = project.parser_config.bgi_default_font_size
  const [fontSize, setFontSize] = useState(typeof savedSize === 'number' ? String(savedSize) : '')

  const { dirty, markSaved } = useBaseline({ chars, lines, fontSize })
  useReportDirty(dirty, onDirtyChange)

  const onSave = async () => {
    const chars_per_line = Number(chars)
    const lines_per_box = Number(lines)
    if (![chars_per_line, lines_per_box].every((n) => Number.isInteger(n) && n >= 1)) {
      state.fail('Both sizes must be whole numbers of at least 1.')
      return
    }
    const size = fontSize.trim()
    const bgi_default_font_size = size === '' ? null : Number(size)
    if (hasFontSize && bgi_default_font_size !== null && !(Number.isInteger(bgi_default_font_size) && bgi_default_font_size >= MIN_FONT_SIZE && bgi_default_font_size <= MAX_FONT_SIZE)) {
      state.fail(`The default font size must be a whole number from ${MIN_FONT_SIZE} to ${MAX_FONT_SIZE}.`)
      return
    }
    // A parser_config save re-checks every translated line, so send it only when the size changed.
    const sendsConfig = hasFontSize && bgi_default_font_size !== (typeof savedSize === 'number' ? savedSize : null)
    const { bgi_default_font_size: _old, ...rest } = project.parser_config
    const parser_config = bgi_default_font_size === null ? rest : { ...rest, bgi_default_font_size }
    const saved = await state.save(() =>
      updateProject(project.id, sendsConfig ? { chars_per_line, lines_per_box, parser_config } : { chars_per_line, lines_per_box }),
    )
    if (!saved) return
    markSaved({ chars, lines, fontSize: size })
    if (sendsConfig) onSaved()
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
        {hasFontSize && (
          <label className="flex flex-col gap-1">
            <span className={fieldLabel}>Default font size</span>
            <input type="number" className={`${control} w-28`} placeholder="Optional" value={fontSize} onChange={(e) => setFontSize(e.target.value)} />
          </label>
        )}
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
      failed={failed}
    >
      {data && (
        <>
          <TextBoxSection
            project={data.project}
            hasFontSize={engine === 'bgi'}
            onSaved={refreshProject}
            onDirtyChange={setBoxDirty}
          />
          {engine === 'siglus' && (
            <MessageFontSection project={data.project} onSaved={refreshProject} onDirtyChange={setFontDirty} />
          )}
          {/* The parser keys are read by the Kirikiri parser; a BGI or Artemis import never looks at them. */}
          {PARSER_IS_KIRIKIRIS.has(engine) ? (
            <PartCard id="parser" title="Parser">
              <p className="text-muted">
                The parser settings are Kirikiri&apos;s. This game&apos;s scripts come from Extract with bundled tools
                {engine === 'bgi' ? '.' : ', so the message box size above is all that applies.'}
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
