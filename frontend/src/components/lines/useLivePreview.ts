import { useEffect, useState } from 'react'
import { previewLine } from '../../services/api'
import type { Preview } from '../../types'

const PREVIEW_DELAY_MS = 250

/** The game window for the text in the box: the saved preview, or the server's answer for the edit being typed. */
export function useLivePreview(slug: string, line: { id: number; preview: Preview } | null, text: string, dirty: boolean): Preview | null {
  const [live, setLive] = useState<{ id: number; preview: Preview } | null>(null)
  const id = line?.id
  useEffect(() => {
    if (!dirty || id === undefined) return
    let current = true
    const timer = setTimeout(() => {
      previewLine(slug, id, text).then(
        (preview) => { if (current) setLive({ id, preview }) },
        () => {}, // the last answer stays on screen; Save reports a real problem
      )
    }, PREVIEW_DELAY_MS)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [slug, id, text, dirty])
  return dirty && live !== null && live.id === id ? live.preview : (line?.preview ?? null)
}
