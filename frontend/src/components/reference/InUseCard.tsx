import type { JSX } from 'react'
import { Link } from 'react-router'
import type { ReferenceInUse } from '../../types'
import { SideCard, type SideRow } from '../common/SideCard'
import { referencePath, type ReferenceView } from './referenceUrl'
import { plural } from './runLine'

function rowsOf(slug: string, u: ReferenceInUse): SideRow[] {
  const link = (view: ReferenceView, label: string) => (
    <Link to={referencePath(slug, view)} className="font-medium text-indigo hover:underline">{label}</Link>
  )
  return [
    [link('glossary', 'Glossary'), plural(u.glossary, 'entry', 'entries')],
    [link('characters', 'Characters'), u.characters.toLocaleString('en-US') + (u.auto_named ? `, ${u.auto_named.toLocaleString('en-US')} named automatically` : '')],
    [link('style-guide', 'Style guide'), u.style_guide_chars ? `${u.style_guide_chars.toLocaleString('en-US')} of ${u.style_guide_max.toLocaleString('en-US')} characters` : 'Not set'],
    [link('routes', 'Routes'), u.routes ? `${plural(u.routes, 'route', 'routes')}, ${plural(u.route_scripts, 'script', 'scripts')}` : 'None'],
  ]
}

export function InUseCard({ slug, inUse }: { slug: string; inUse: ReferenceInUse | null }): JSX.Element {
  return <SideCard title="In use now" rows={inUse && rowsOf(slug, inUse)} />
}
