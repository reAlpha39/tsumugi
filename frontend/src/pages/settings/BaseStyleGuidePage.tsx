import { useEffect, useState, type JSX } from 'react'
import { BusyButton } from '../../components/common/BusyButton'
import { Card } from '../../components/common/Card'
import { primaryButton, secondaryButton } from '../../components/common/buttons'
import { detailMessage } from '../../components/common/errors'
import { textarea } from '../../components/settings/fieldStyles'
import { SectionPage } from '../../components/settings/SectionPage'
import { useSettings } from '../../components/settings/settingsContext'
import { useBaseline, useReportDirty } from '../../components/settings/useDirty'
import { getBaseStyleGuide, putBaseStyleGuide } from '../../services/api'
import type { BaseStyleGuideOut } from '../../types'

function BaseStyleGuideForm({
  value,
  onDirtyChange,
}: {
  value: BaseStyleGuideOut
  onDirtyChange?: (dirty: boolean) => void
}) {
  const [defaultText, setDefaultText] = useState(value.default_text)
  const [text, setText] = useState(value.text)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { dirty, markSaved } = useBaseline(text)
  useReportDirty(dirty, onDirtyChange)

  const send = async (body: string | null) => {
    setBusy(true)
    setSaved(false)
    setError(null)
    try {
      const out = await putBaseStyleGuide(body)
      setText(out.text)
      setDefaultText(out.default_text)
      markSaved(out.text)
      setSaved(true)
    } catch (err) {
      setError(detailMessage(err, 'Could not save the base style guide.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="px-5 py-4">
      <textarea
        aria-label="Base style guide"
        className={`${textarea} min-h-[12rem] h-[calc(100vh-18rem)]`}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="mt-2 flex items-center gap-3">
        <BusyButton className={primaryButton} disabled={busy} onClick={() => send(text)}>
          Save base style guide
        </BusyButton>
        <button type="button" className={secondaryButton} disabled={busy || text === defaultText} onClick={() => void send(null)}>
          Restore default
        </button>
        {saved && <span role="status">Saved</span>}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-crimson">
          {error}
        </p>
      )}
    </Card>
  )
}

export function BaseStyleGuidePage(): JSX.Element {
  const { setDirty } = useSettings()
  const [data, setData] = useState<BaseStyleGuideOut | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let current = true
    getBaseStyleGuide().then(
      (value) => {
        if (current) setData(value)
      },
      () => {
        if (current) setFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [])

  return (
    <SectionPage
      title="Base style guide"
      help="New projects start from this guide on their first Reference run; the runner fills in the text in < >. It applies to every project."
      failed={failed}
    >
      {data && <BaseStyleGuideForm value={data} onDirtyChange={setDirty} />}
    </SectionPage>
  )
}
