import { useEffect, useRef, useState } from 'react'
import { primaryButton } from '../../common/buttons'
import { detailMessage } from '../../common/errors'
import { textarea } from '../fieldStyles'
import { PartCard } from '../PartCard'
import { SaveRow, useProjectSave } from '../projectSave'
import { useBaseline, useReportDirty } from '../useDirty'
import { detectSpeakers, getProject, updateProject } from '../../../services/api'
import type { ProjectOut, SpeakerDetection } from '../../../types'
import { AddSettingMenu } from './AddSettingMenu'
import { configFromForm, emptyProblems, formProblem, keyFromSaveError, macroProblems, numberProblems, savedConfig } from './parserForm'
import { EXTRACTION_KEYS, PARSER_KEYS, DEFAULTS_SENTENCE, specFor } from './parserKeys'
import { ParserBlocks } from './ParserBlocks'
import { showError } from '../../common/toast'

const REGION_SETTINGS: [string, string][] = [['boundary_tags','boundary tags'],['blank_line_ends_message','blank-line messages'],['skip_blocks','skip blocks'],['speaker_pattern','speaker pattern'],['speaker_tag','speaker tag'],['speaker_tag_pattern','speaker tag pattern'],['choice_pairs','choice pairs'],['text_attrs','text attributes']]
function regionChanges(before: Record<string, unknown>, after: Record<string, unknown>): string | null {
  const differs = (a: unknown,b: unknown) => JSON.stringify(a) !== JSON.stringify(b)
  const ruby = (c: Record<string, unknown>) => (c.tag_classes as {ruby?: unknown}|undefined)?.ruby
  const words = REGION_SETTINGS.filter(([key]) => differs(before[key], after[key])).map(([, word]) => word)
  if (differs(ruby(before), ruby(after))) words.push('ruby tag class')
  return words.length ? words.length === 1 ? words[0] : `${words.slice(0,-1).join(', ')} and ${words.at(-1)}` : null
}
function DetectSpeakers({ found, onDetect, onApply }: { found: SpeakerDetection|null; onDetect: () => void; onApply: (keys: Record<string,unknown>) => void }) {
  const hasKeys = found !== null && found.applies && Object.keys(found.keys).length > 0
  return <div className="mt-3"><div className="flex items-center gap-3"><button type="button" className="rounded-control border border-rule bg-surface px-3 py-1.5" onClick={onDetect}>Detect speakers</button>{hasKeys && <button type="button" className={primaryButton} onClick={() => onApply(found.keys)}>Apply</button>}</div>{found && <p className="mt-1 text-muted">{found.applies ? found.summary : found.reason}</p>}</div>
}
export function ParserSection({ project, onSaved, onDirtyChange }: { project: ProjectOut; onSaved: () => void; onDirtyChange?: (dirty: boolean) => void }) {
  const initial = project.parser_config
  const state = useProjectSave()
  const [draft, setDraft] = useState<Record<string,unknown>>(initial)
  const [text, setText] = useState(JSON.stringify(initial,null,2))
  const [mode, setMode] = useState<'form'|'json'>('form')
  const [current, setCurrent] = useState(initial)
  const [reimport, setReimport] = useState<string|null>(null)
  const [found, setFound] = useState<SpeakerDetection|null>(null)
  const [problems, setProblems] = useState<Record<string,string>>({})
  const [textProblem, setTextProblem] = useState<string|null>(null)
  const pendingFocus = useRef<string|null>(null)
  useEffect(() => { if (pendingFocus.current) { document.querySelector<HTMLElement>(`[data-parser-key="${pendingFocus.current}"] input[type=checkbox], [data-parser-key="${pendingFocus.current}"] input[aria-label], [data-parser-key="${pendingFocus.current}"] button:not([aria-label])`)?.focus(); pendingFocus.current = null } }, [draft, mode])
  const { dirty, markSaved } = useBaseline(mode === 'form' ? JSON.stringify(draft) : text)
  useReportDirty(dirty, onDirtyChange)
  const parse = (): Record<string,unknown>|string => {
    let value: unknown
    try { value = JSON.parse(text) } catch { return 'The parser settings are not valid JSON.' }
    if (!value || typeof value !== 'object' || Array.isArray(value)) return 'The parser settings must be a JSON object.'
    return value as Record<string,unknown>
  }
  const finish = (saved: ProjectOut) => {
    setDraft(saved.parser_config); const normalized = JSON.stringify(saved.parser_config,null,2); setText(normalized); markSaved(mode === 'form' ? JSON.stringify(saved.parser_config) : normalized);
    const changed = regionChanges(current,saved.parser_config); setReimport(changed && `Import again below to apply the new ${changed}.`); setCurrent(saved.parser_config); setFound(null); setProblems({}); onSaved()
  }
  const save = async (apply?: Record<string,unknown>) => {
    let next: Record<string,unknown>
    if (mode === 'json') { const parsed = parse(); if (typeof parsed === 'string') { state.fail(parsed); return } next = savedConfig({...parsed,...apply}) }
    else {
      const merged = {...draft,...apply}; const fixes = {...numberProblems(merged),...macroProblems(merged)}; const marked = {...emptyProblems(merged),...fixes}; setProblems(marked)
      if (Object.keys(marked).length) { state.fail(Object.keys(fixes).length ? 'Fix the values marked below first.' : 'Fill in or remove the empty values first.'); return }
      next = savedConfig(merged)
    }
    const saved = await state.save(async () => {
      // An extraction job may have rewritten these keys since the page loaded; keep the stored value unless this page changed it.
      const latest = (await getProject(project.id)).parser_config
      for (const key of EXTRACTION_KEYS) {
        if (Object.hasOwn(next, key) === Object.hasOwn(current, key) && JSON.stringify(next[key]) === JSON.stringify(current[key])) {
          if (Object.hasOwn(latest, key)) next[key] = latest[key]
          else delete next[key]
        }
      }
      return updateProject(project.id,{parser_config:next})
    }); if (saved) finish(saved)
  }
  const detect = async () => { setFound(null); try { setFound(await detectSpeakers(project.id)) } catch (err) { showError(detailMessage(err,'Could not detect speakers.')) } }
  const toJson = () => { const next = JSON.stringify(configFromForm(draft),null,2); setText(next); markSaved(JSON.stringify(current,null,2)); setMode('json') }
  const toForm = () => { const value = parse(); if (typeof value === 'string') { setTextProblem(value); return } const issue = formProblem(value); if (issue) { setTextProblem(issue); return } setTextProblem(null); setDraft(value); markSaved(JSON.stringify(current)); setMode('form') }
  const add = (key: string) => {
    const next = {...draft,[key]: structuredClone(specFor(key)?.defaultValue)}
    setDraft(next)
    pendingFocus.current = key
    if (key === 'tag_classes') { setText(JSON.stringify(next,null,2)); markSaved(JSON.stringify(current,null,2)); setMode('json') }
  }
  const extracted = new Set(EXTRACTION_KEYS)
  const visibleDraft = Object.fromEntries(Object.entries(draft).filter(([key]) => !extracted.has(key)))
  const hasBlocks = PARSER_KEYS.some(({key}) => Object.hasOwn(draft,key))
  const apiErrorKey = keyFromSaveError(state.refused)
  return <PartCard title="Parser"><div className="mb-3 flex items-center justify-end gap-2">{mode === 'form' ? <><AddSettingMenu config={draft} engine={project.engine} onAdd={add}/><button type="button" className="text-indigo underline" onClick={toJson}>Edit as JSON</button></> : <button type="button" className="text-indigo underline" onClick={toForm}>Edit as form</button>}</div>
    {mode === 'form' ? <>{hasBlocks ? <ParserBlocks config={visibleDraft} problems={{...problems,...(apiErrorKey ? {[apiErrorKey]: state.refused!} : {})}} onChange={(next) => setDraft({...next,...Object.fromEntries(Object.entries(draft).filter(([key]) => extracted.has(key)))})} onEditJson={toJson}/> : <div className="py-2"><p className="font-semibold">Every setting uses its default.</p><p className="mt-1 text-muted">{DEFAULTS_SENTENCE} Add a setting to change one.</p></div>}</> : <><textarea aria-label="Parser settings" rows={12} spellCheck={false} className={textarea} value={text} onChange={(e) => { setText(e.target.value); setTextProblem(null) }}/>{textProblem && <p className="mt-1 text-crimson">{textProblem}</p>}</>}
    {project.reads_ks && <DetectSpeakers found={found} onDetect={() => void detect()} onApply={(keys) => void save(keys)}/>}<SaveRow label="Save parser" state={state} onSave={() => void save()} note={reimport} disabled={!hasBlocks && !dirty}/></PartCard>
}
