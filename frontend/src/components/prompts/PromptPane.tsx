import { useEffect, useState } from 'react'
import { detailMessage } from '../common/errors'
import { renderPrompt } from '../../services/api'
import type { PromptStage, RenderOut, TemplateText } from '../../types'
import { promptMarks } from './promptMarks'

export function PromptPane({
  slug,
  stage,
  part,
  lineId,
  onLineId,
  saved,
  edit,
  runner,
}: {
  slug: string
  stage: PromptStage
  part: 'system' | 'user'
  lineId: string
  onLineId: (id: string) => void
  saved: TemplateText
  edit: TemplateText | null
  runner: string | null
}) {
  const savedSystem = saved.system
  const savedUser = saved.user
  const editSystem = edit?.system
  const editUser = edit?.user
  const stamp = JSON.stringify([slug, stage, lineId, runner, savedSystem, savedUser, editSystem, editUser])
  const [response, setResponse] = useState<{
    stamp: string
    result: { saved: RenderOut; edit: RenderOut | null } | null
    error: string | null
  } | null>(null)
  useEffect(() => {
    let active = true
    if (!/^\d{1,15}$/.test(lineId)) return () => { active = false }
    const timer = setTimeout(() => {
      const line_id = Number(lineId)
      const renders = [renderPrompt(slug, stage, { system: savedSystem, user: savedUser, line_id, runner })]
      if (editSystem !== undefined && editUser !== undefined) {
        renders.push(renderPrompt(slug, stage, { system: editSystem, user: editUser, line_id, runner }))
      }
      Promise.all(renders).then(
        ([savedRender, editRender]) => {
          if (active) setResponse({ stamp, result: { saved: savedRender, edit: editRender ?? null }, error: null })
        },
        (failure) => {
          if (active) setResponse({ stamp, result: null, error: detailMessage(failure, 'Could not render prompt.') })
        },
      )
    }, 300)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [slug, stage, lineId, runner, savedSystem, savedUser, editSystem, editUser, stamp])
  const result = response?.stamp === stamp ? response.result : null
  const error = response?.stamp === stamp ? response.error : null
  const rendered = result?.edit ?? result?.saved
  return (
    <div>
      <div className="mb-2 flex items-center gap-2">
        <label htmlFor="prompt-line">Prompt for line</label>
        <input
          id="prompt-line"
          aria-label="Line for the prompt"
          className="w-24 rounded-control border border-rule bg-surface px-2 font-mono"
          placeholder="Pick a line"
          value={lineId}
          onChange={(e) => onLineId(e.target.value)}
        />
        {rendered && (
          <span
            className={`ml-auto text-meta ${
              rendered.limit !== null && rendered.chars > rendered.limit ? 'text-crimson' : 'text-muted'
            }`}
          >
            {rendered.chars.toLocaleString()}
            {rendered.limit !== null ? ` of ${rendered.limit.toLocaleString()}` : ''} characters
          </span>
        )}
      </div>
      {error ? (
        <div role="alert">{error}</div>
      ) : (
        result && (
          <div className="whitespace-pre-wrap break-words">
            {result.edit
              ? promptMarks(result.saved[part], result.edit[part]).map((mark, index) =>
                  mark.kind === 'same' ? (
                    <span key={index}>{mark.text}</span>
                  ) : (
                    <mark
                      key={index}
                      className={mark.kind === 'ins' ? 'bg-add-strong text-ink' : 'bg-del-strong text-ink'}
                    >
                      {mark.text}
                    </mark>
                  ),
                )
              : result.saved[part]}
          </div>
        )
      )}
    </div>
  )
}
