import { useState, type KeyboardEvent } from 'react'
import type { ParserKeySpec } from './parserKeys'
import { macroRowProblem, macroRows } from './parserForm'

function AddInput({ label, add }: { label: string; add: (value: string) => void }) {
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState('')
  if (!open) return <button type="button" className="text-indigo underline underline-offset-2" onClick={() => setOpen(true)}>{label}</button>
  return <input autoFocus aria-label={label} className="w-32 rounded-md border border-rule bg-input px-2 py-1 text-sm" value={value}
    onChange={(event) => setValue(event.target.value)} onKeyDown={(event) => {
      if (event.key === 'Enter') { event.preventDefault(); const next = value.trim(); if (next) { add(next); setValue('') } }
      if (event.key === 'Escape') { event.preventDefault(); setOpen(false); setValue('') }
    }} />
}

function Chips({ values, addLabel, mono, invalid, onChange }: { values: string[]; addLabel: string; mono: boolean; invalid: boolean; onChange: (next: string[]) => void }) {
  return <div className="flex flex-wrap items-center gap-2">
    {values.map((value, index) => <span key={`${value}-${index}`} className={`inline-flex items-center gap-1 rounded-full border ${invalid ? "border-crimson" : "border-rule"} bg-paper px-2 py-1 text-sm`}>
      <span className={mono ? "font-mono" : undefined}>{value}</span><button type="button" aria-label={`Remove ${value}`} className="text-muted" onClick={() => onChange(values.filter((_, i) => i !== index))}>×</button>
    </span>)}
    <AddInput label={addLabel} add={(value) => { if (!values.includes(value)) onChange([...values, value]) }} />
  </div>
}

function Pairs({ value, addLabel, invalid, onChange }: { value: string[][]; addLabel: string; invalid: boolean; onChange: (next: string[][]) => void }) {
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const submit = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== 'Enter') return
    event.preventDefault()
    const first = start.trim(), second = end.trim()
    if (first && second) { onChange([...value, [first, second]]); setStart(''); setEnd('') }
  }
  return <div className="flex flex-wrap items-center gap-2">
    {value.map(([first, second], index) => <span key={`${first}-${second}-${index}`} className={`inline-flex items-center gap-1 rounded-full border ${invalid ? "border-crimson" : "border-rule"} bg-paper px-2 py-1 text-sm`}>
      <span className="font-mono">{first} … {second}</span><button type="button" aria-label={`Remove ${first} … ${second}`} className="text-muted" onClick={() => onChange(value.filter((_, i) => i !== index))}>×</button>
    </span>)}
    {open ? <><input autoFocus aria-label="Start tag" className="w-28 rounded-md border border-rule bg-input px-2 py-1 text-sm font-mono" value={start} onChange={(event) => setStart(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') event.preventDefault() }} /><input aria-label="End tag" className="w-28 rounded-md border border-rule bg-input px-2 py-1 text-sm font-mono" value={end} onChange={(event) => setEnd(event.target.value)} onKeyDown={(event) => { submit(event); if (event.key === 'Enter' && start.trim() && end.trim()) setOpen(false) }} /></>
      : <button type="button" className="text-indigo underline underline-offset-2" onClick={() => setOpen(true)}>{addLabel}</button>}
  </div>
}

function TagAttr({ value, invalid, onChange }: { value: string | null; invalid: boolean; onChange: (next: string) => void }) {
  const [tag = '', attribute = ''] = value?.split('.') ?? []
  return <div className="flex items-center gap-1"><input aria-label="Tag" className={`w-24 rounded-md border ${invalid ? "border-crimson" : "border-rule"} bg-input px-2 py-1 text-sm font-mono`} value={tag} onChange={(event) => onChange(`${event.target.value}.${attribute}`)} /><span>.</span><input aria-label="Attribute" className={`w-24 rounded-md border ${invalid ? "border-crimson" : "border-rule"} bg-input px-2 py-1 text-sm font-mono`} value={attribute} onChange={(event) => onChange(`${tag}.${event.target.value}`)} /></div>
}

function Macros({ value, addLabel, invalid, onChange }: { value: unknown; addLabel: string; invalid: boolean; onChange: (next: [string, string][]) => void }) {
  const rows = macroRows(value)
  const set = (index: number, row: [string, string]) => onChange(rows.map((old, i) => i === index ? row : old))
  return <div className="grid gap-2">
    {rows.map(([tag, meaning], index) => <div key={index} className="flex flex-wrap items-center gap-2">
      <span>Tag</span>
      <input aria-label={`Tag ${index + 1}`} className={`w-32 rounded-md border ${invalid && macroRowProblem(rows, index) ? "border-crimson" : "border-rule"} bg-input px-2 py-1 text-sm font-mono`} value={tag} onChange={(event) => set(index, [event.target.value, meaning])} />
      <span>means</span>
      <select aria-label={`Meaning of tag ${index + 1}`} className="rounded-md border border-rule bg-input py-1 pl-2 text-sm" value={meaning} onChange={(event) => set(index, [tag, event.target.value])}>
        <option value="first_person">First person</option>
      </select>
      <button type="button" aria-label={tag ? `Remove tag ${tag}` : 'Remove empty tag'} className="text-muted" onClick={() => onChange(rows.filter((_, i) => i !== index))}>×</button>
    </div>)}
    <div><button type="button" className="text-indigo underline underline-offset-2" onClick={() => onChange([...rows, [rows.length ? '' : '一人称', 'first_person']])}>{addLabel}</button></div>
  </div>
}

export function BlockControl({ spec, value, invalid, onChange, onEditJson }: {
  spec: ParserKeySpec
  value: unknown
  invalid: boolean
  onChange: (next: unknown) => void
  onEditJson: () => void
}) {
  switch (spec.control) {
    case 'toggle': return <label className="inline-flex items-center gap-2"><input type="checkbox" className="accent-indigo-solid" aria-label={spec.label} checked={Boolean(value)} onChange={(event) => onChange(event.target.checked)} /><span>On</span></label>
    case 'tags': case 'names': return <Chips invalid={invalid} mono={spec.control === 'tags'} values={Array.isArray(value) ? value as string[] : []} addLabel={spec.addLabel ?? '+ Add'} onChange={onChange} />
    case 'pairs': return <Pairs invalid={invalid} value={Array.isArray(value) ? value as string[][] : []} addLabel={spec.addLabel ?? '+ Pair'} onChange={onChange} />
    case 'pattern': return <input aria-label={spec.label} className={`w-full rounded-md border ${invalid ? "border-crimson" : "border-rule"} bg-input px-2 py-1 text-sm font-mono`} value={typeof value === 'string' ? value : ''} onChange={(event) => onChange(event.target.value === '' && spec.key === 'speaker_tag_pattern' ? null : event.target.value)} />
    case 'tagAttr': return <TagAttr invalid={invalid} value={typeof value === 'string' ? value : null} onChange={onChange} />
    case 'number': return <input type="number" inputMode="numeric" min={spec.min} max={spec.max} step={1} aria-label={spec.label} className={`w-24 rounded-md border ${invalid ? "border-crimson" : "border-rule"} bg-input px-2 py-1 text-sm`} value={typeof value === 'number' ? value : ''} onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))} />
    case 'macros': return <Macros invalid={invalid} value={value} addLabel={spec.addLabel ?? '+ Add tag'} onChange={onChange} />
    case 'object': {
      const ruby = value && typeof value === 'object' ? (value as Record<string, unknown>).ruby : null
      const summary = Array.isArray(ruby) ? `ruby: ${ruby.join(', ')}` : 'custom'
      return <div className="flex items-center gap-3"><span>{summary}</span><button type="button" className="text-indigo underline underline-offset-2" onClick={onEditJson}>Edit as JSON</button></div>
    }
  }
}
