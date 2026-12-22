import { PARSER_GROUPS, PARSER_KEYS, specFor } from './parserKeys'
import { BlockControl } from './blockControls'

export function ParserBlocks({ config, problems, onChange, onEditJson }: {
  config: Record<string, unknown>
  problems: Record<string, string>
  onChange: (next: Record<string, unknown>) => void
  onEditJson: () => void
}) {
  const order = PARSER_KEYS.filter(({ key }) => Object.hasOwn(config, key))
  return <div className="grid gap-3">
    {order.map(({ key }) => {
      const spec = specFor(key)!
      const group = PARSER_GROUPS.find(({ id }) => id === spec.group)!
      const change = (value: unknown) => onChange({ ...config, [key]: value })
      return <section key={key} data-testid={`parser-block${key ? `-${key}` : ''}`} data-parser-key={key} className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-start gap-3 rounded-card border border-rule bg-surface p-4 xl:grid-cols-[minmax(13rem,1fr)_minmax(18rem,2fr)_auto_auto]">
        <div><h3 className="font-medium">{spec.label}</h3><p className="text-meta text-muted">Default: {spec.defaultWords}</p><p className="font-mono text-meta text-muted">{spec.key}</p></div>
        <div className="col-span-3 row-start-2 xl:col-span-1 xl:col-start-2 xl:row-start-1 xl:pt-1"><BlockControl invalid={Boolean(problems[key])} spec={spec} value={config[key]} onChange={change} onEditJson={onEditJson} /></div>
        <span className={group.when === 'reimport' ? 'inline-flex w-fit rounded-full border border-rule bg-paper px-2 py-1 text-meta text-muted' : 'inline-flex w-fit rounded-full border border-indigo-line bg-indigo-tint px-2 py-1 text-meta text-indigo'}>{key === 'semantic_macros' ? 'On save' : group.when === 'reimport' ? 'After a re-import' : 'On the next Build'}</span>
        <button type="button" title="Remove, back to the default" aria-label="Remove, back to the default" className="text-muted" onClick={() => { const next = { ...config }; delete next[key]; onChange(next) }}>×</button>
        {problems[key] && <p className="col-span-3 text-body text-crimson xl:col-span-1 xl:col-start-2">{problems[key]}</p>}
      </section>
    })}
  </div>
}
