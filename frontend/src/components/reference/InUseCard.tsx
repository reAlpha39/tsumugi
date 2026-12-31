import type { JSX } from 'react'
import type { ReferenceInUse } from '../../types'
import { HomeCard, Rows } from './HomeCard'
import { plural } from './runLine'

const rowsOf = (u: ReferenceInUse) => [
  ['Glossary', plural(u.glossary, 'entry', 'entries')],
  ['Characters', u.characters.toLocaleString('en-US') + (u.auto_named ? `, ${u.auto_named.toLocaleString('en-US')} named automatically` : '')],
  ['Style guide', u.style_guide_chars ? `${u.style_guide_chars.toLocaleString('en-US')} of ${u.style_guide_max.toLocaleString('en-US')} characters` : 'Not set'],
  ['Routes', u.routes ? `${plural(u.routes, 'route', 'routes')}, ${plural(u.route_scripts, 'script', 'scripts')}` : 'None'],
] as const

export function InUseCard({ inUse }: { inUse: ReferenceInUse | null }): JSX.Element {
  return <HomeCard title="In use now">{inUse && <Rows rows={[...rowsOf(inUse)]} />}</HomeCard>
}
