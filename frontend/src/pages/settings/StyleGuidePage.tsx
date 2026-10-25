import { useState, type JSX } from 'react'
import { useParams } from 'react-router'
import { Card } from '../../components/common/Card'
import { textarea } from '../../components/settings/fieldStyles'
import { SaveRow, useProjectSave } from '../../components/settings/projectSave'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { useSettingsData } from '../../components/settings/useSettingsData'
import { updateProject } from '../../services/api'
import type { ProjectOut } from '../../types'

function StyleGuideSection({
  project,
  onDirtyChange,
}: {
  project: ProjectOut
  onDirtyChange?: (dirty: boolean) => void
}) {
  const state = useProjectSave()
  const [text, setText] = useState(project.style_guide)
  const { dirty, markSaved } = useBaseline(text)
  useReportDirty(dirty, onDirtyChange)

  const onSave = async () => {
    const saved = await state.save(() => updateProject(project.id, { style_guide: text }))
    if (saved) {
      markSaved(text)
    }
  }

  return (
    <Card className="px-5 py-4">
      <textarea
        aria-label="Style guide"
        rows={6}
        className={textarea}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <SaveRow label="Save style guide" state={state} onSave={() => void onSave()} />
    </Card>
  )
}

export function StyleGuidePage(): JSX.Element {
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, failed } = useSettingsData(slug)
  const { setDirty: reportToSettings } = useSettings()
  const [dirty, setDirty] = useState(false)
  useReportDirty(dirty, reportToSettings)

  return (
    <SectionPage
      title="Style guide"
      help="Sent with every chunk. Set the tone and say which cultural terms to keep, such as honorifics."
      failed={failed}
    >
      {data && <StyleGuideSection project={data.project} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}
