import { useEffect, useMemo, useState } from 'react'
import { detailMessage } from '../common/errors'
import { renderPrompt } from '../../services/api'
import type { PromptStage, RenderOut, TemplateText } from '../../types'
import { PROMPT_BOX_HEIGHT } from './layout'
import { promptMarks } from './promptMarks'

interface Response {
  stamp: string
  result: { saved: RenderOut; edit: RenderOut | null } | null
  error: string | null
}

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
  const scope = JSON.stringify([slug, stage])
  const stamp = JSON.stringify([slug, stage, lineId, runner, savedSystem, savedUser, editSystem, editUser])
  // The last render of each stage, so a stage tab shows its own prompt at once when it is opened again.
  const [responses, setResponses] = useState<Record<string, Response>>({})
  const response = responses[scope]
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
          if (active) setResponses((all) => ({ ...all, [scope]: { stamp, result: { saved: savedRender, edit: editRender ?? null }, error: null } }))
        },
        (failure) => {
          if (active) setResponses((all) => ({ ...all, [scope]: { stamp, result: null, error: detailMessage(failure, 'Could not render prompt.') } }))
        },
      )
    }, 300)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [slug, stage, lineId, runner, savedSystem, savedUser, editSystem, editUser, scope, stamp])
  // This stage's last render stays on screen, dimmed, while the next one is pending, so typing or a tab switch
  // does not blank the pane; another stage's render is never shown, and no usable line id shows nothing.
  const shown = response && /^\d{1,15}$/.test(lineId) ? response : null
  const result = shown?.result ?? null
  const error = shown?.error ?? null
  const pending = shown !== null && shown.stamp !== stamp
  const rendered = result?.edit ?? result?.saved
  const marks = useMemo(
    () => (result?.edit ? promptMarks(result.saved[part], result.edit[part]) : null),
    [result, part],
  )
  return (
    <div>
      <div className="mb-1 flex min-h-8 flex-wrap items-center gap-2">
        <label htmlFor="prompt-line" className="text-meta font-semibold">
          Prompt for line
        </label>
        <input
          id="prompt-line"
          aria-label="Line for the prompt"
          className="w-28 rounded-control border border-field bg-surface px-2 font-mono"
          placeholder="Pick a line"
          value={lineId}
          onChange={(e) => onLineId(e.target.value)}
        />
        {rendered && (
          <span
            className={`ml-auto text-meta ${
              rendered.limit !== null && rendered.chars > rendered.limit ? 'text-crimson' : 'text-muted'
            } ${pending ? 'opacity-50' : ''}`}
          >
            {rendered.chars.toLocaleString('en-US')}
            {rendered.limit !== null ? ` of ${rendered.limit.toLocaleString('en-US')}` : ''} characters
          </span>
        )}
      </div>
      <div
        role="region"
        aria-label="Rendered prompt"
        aria-busy={pending}
        tabIndex={0}
        className={`${PROMPT_BOX_HEIGHT} overflow-y-auto whitespace-pre-wrap break-words rounded-control border border-rule bg-input px-2.5 py-2 text-body ${
          pending ? 'opacity-50' : ''
        }`}
      >
        {error ? (
          <div role="alert">{error}</div>
        ) : (
          result &&
          (marks
            ? marks.map((mark, index) =>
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
            : result.saved[part])
        )}
      </div>
    </div>
  )
}
