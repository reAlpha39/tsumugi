import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { Card } from '../../components/common/Card'
import { textarea } from '../../components/settings/fieldStyles'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { updateProject } from '../../services/api'
import type { ProjectOut } from '../../types'

function StyleGuideSection({ project }: { project: ProjectOut }) {
  const state = useProjectSave()
  const [text, setText] = useState(project.style_guide)
  const onSave = () => void state.save(() => updateProject(project.id, { style_guide: text }))

  return (
    <Card className="px-5 py-4">
      <textarea
        aria-label="Style guide"
        rows={6}
        className={textarea}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <SaveRow label="Save style guide" state={state} onSave={onSave} />
    </Card>
  )
}

export function StyleGuidePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)

  return (
    <SectionPage
      title="Style guide"
      help="Sent with every chunk. Set the tone and say which cultural terms to keep, such as honorifics."
      failed={failed}
    >
      {data && <StyleGuideSection project={data.project} />}
    </SectionPage>
  )
}
