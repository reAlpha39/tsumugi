import { CircleAlert, TriangleAlert } from 'lucide-react'
import { useId, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { updateProject } from '../../services/api'
import type { RunnerView } from '../../types'
import { detailMessage } from '../common/errors'
import { NoticeBox } from '../common/NoticeBox'
import { RunnerOptions, RunnerTypeTag } from '../common/RunnerChoices'
import { TAGGED_SELECT, runnerTypeOf, type RunnerType } from '../common/runnerType'
import { PartCard } from './PartCard'
import { showError, showSuccess } from '../common/toast'

interface PipelineStagesProps {
  slug: string
  /** The project's stage -> runner name map as loaded; the saved answer takes over after a change. */
  stageRunners: Record<string, string>
  /** The project's saved "protect standalone honorifics" switch as loaded; the saved answer takes over after a change. */
  standaloneHonorifics: boolean
  /** The project's saved "check re-review restores" switch as loaded; the saved answer takes over after a change. */
  checkRereviewRestores?: boolean
  /** The project's saved Escalate lines per call as loaded; the saved answer takes over after a change. */
  escalateGroupSize?: number
  quotaAction?: 'ask' | 'wait' | 'fallback'
  quotaMaxWaitMin?: number
  /** The project's saved Route review switch as loaded; the saved answer takes over after a change. */
  routeReview?: boolean
  /** The project's saved "include explicit scripts" switch as loaded; the saved answer takes over after a change. */
  routeExplicit?: boolean
  /** Whether the content guard is on, by CLI runner type. */
  contentGuard?: Record<string, boolean>
  /** How many routes the project has saved. */
  routeCount?: number
  runners: RunnerView[]
}

interface StageRunnerSelectProps {
  label: string
  value: string
  disabled: boolean
  runners: RunnerView[]
  onChange: (value: string) => void
  defaultOption?: { value: string; label: string; disabled?: boolean }
  /** Ref forwarded to the underlying select, so a link elsewhere can move focus to it. */
  selectRef?: React.Ref<HTMLSelectElement>
  marked?: boolean
}

function StageRunnerSelect({
  label,
  value,
  disabled,
  runners,
  onChange,
  defaultOption,
  selectRef,
  marked = false,
}: StageRunnerSelectProps) {
  const missing = value !== '' && !runners.some((runner) => runner.name === value)
  const missingId = useId()
  const tagId = useId()
  const type = runnerTypeOf(runners, value)
  const describedBy = [missing ? missingId : null, type ? tagId : null].filter(Boolean).join(' ')

  return (
    <div className="flex items-center gap-2">
      <div className="relative w-full">
        <select
          ref={selectRef}
          aria-label={label}
          aria-describedby={describedBy || undefined}
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          className={[
            'h-8 w-full rounded-control border px-2 text-body disabled:opacity-50',
            type ? TAGGED_SELECT : '',
            marked ? 'border-ochre bg-ochre-tint' : 'border-field bg-input',
          ]
            .filter(Boolean)
            .join(' ')}
        >
          {defaultOption && (
            <option value={defaultOption.value} disabled={defaultOption.disabled}>
              {defaultOption.label}
            </option>
          )}
          {missing && <option value={value}>{value}</option>}
          <RunnerOptions runners={runners} />
        </select>
        {type && <RunnerTypeTag id={tagId} type={type} disabled={disabled} />}
      </div>
      {missing && (
        <span id={missingId} className="flex items-center gap-1 text-crimson">
          <CircleAlert size={14} aria-hidden="true" />
          Missing runner
        </span>
      )}
    </div>
  )
}

function StageRow({ name, sub, description, topRule = true, children }: {
  name: string
  sub?: string
  description: ReactNode
  /** A rule above the row, separating it from the row before. Off for a row that stands alone under its card's heading. */
  topRule?: boolean
  children: ReactNode
}) {
  return (
    <div className={`grid grid-cols-[150px_minmax(0,1fr)_216px] items-start gap-5 py-3.5 @max-[720px]:grid-cols-1 @max-[720px]:gap-2 ${topRule ? 'border-t border-rule first:border-t-0' : ''}`}>
      <div className="pt-1 font-medium">
        <span data-testid="stage-name">{name}</span>
        {sub && <span className="mt-0.5 block text-meta font-normal text-muted">{sub}</span>}
      </div>
      <div className="pt-0.5 text-muted">{description}</div>
      <div className="flex flex-col gap-1">{children}</div>
    </div>
  )
}

/** What becomes of the explicit scripts, which the content guard of the Review runner's CLI decides. */
function ExplicitScriptsNote({ slug, type, contentGuard }: {
  slug: string
  type: RunnerType | null
  contentGuard: Record<string, boolean>
}) {
  const cli = type === 'codex' ? 'Codex' : type === 'agy' ? 'agy' : null // an API runner has no content guard
  return (
    <NoticeBox className="mt-2" action={<Link to={`/p/${slug}/settings/runners`} className="text-indigo hover:underline">Runners</Link>}>
      {cli && type && contentGuard[type]
        ? `The content guard for ${cli} is on, so these scripts stay out of Read-through.`
        : 'Read-through will send these scripts to the runner in full. Check that your provider allows explicit content first.'}
    </NoticeBox>
  )
}

const SETTING = 'Could not save the setting.'

/** One row per stage the pipeline has. A runner choice is saved as soon as it is made. */
export function PipelineStages({ slug, stageRunners, standaloneHonorifics, checkRereviewRestores = true, escalateGroupSize = 5, quotaAction = 'ask', quotaMaxWaitMin = 60, routeReview = false, routeExplicit = false, contentGuard = {}, routeCount = 0, runners }: PipelineStagesProps) {
  const [current, setCurrent] = useState(stageRunners)
  const [seenStageRunners, setSeenStageRunners] = useState(stageRunners)
  if (seenStageRunners !== stageRunners) {
    setSeenStageRunners(stageRunners)
    setCurrent(stageRunners)
  }
  const [honorifics, setHonorifics] = useState(standaloneHonorifics)
  const [restoreCheck, setRestoreCheck] = useState(checkRereviewRestores)
  const [groupSize, setGroupSize] = useState(escalateGroupSize)
  const [readsRoutes, setReadsRoutes] = useState(routeReview)
  const [readsExplicit, setReadsExplicit] = useState(routeExplicit)
  const routeNoteId = useId()
  const explicitNoteId = useId()
  const [busy, setBusy] = useState(false)
  const [quotaChoice, setQuotaChoice] = useState(quotaAction)
  const [waitMinutes, setWaitMinutes] = useState(String(quotaMaxWaitMin))
  const [savedWaitMinutes, setSavedWaitMinutes] = useState(quotaMaxWaitMin)
  const [waitSaving, setWaitSaving] = useState(false)
  const [waitError, setWaitError] = useState<string | null>(null)
  const reviewRef = useRef<HTMLSelectElement>(null)
  const draft = current.draft ?? ''
  const autofix = current.autofix ?? ''
  const review = current.review ?? ''
  const fluency = current.fluency ?? ''
  const escalate = current.escalate ?? ''
  const judge = current.judge ?? ''
  const fallback = current.fallback ?? ''
  const needsReview = fluency !== '' && review === ''
  const reviewType = runnerTypeOf(runners, review)
  const hasReviewRunner = reviewType !== null
  const showsExplicitNote = readsRoutes && readsExplicit
  // Turning Route review off is always possible; a run with it on is refused without a Review runner.
  const routeReviewBlocked = busy || (!readsRoutes && !hasReviewRunner)

  /** Every control here is saved as it is changed, and a toast says how it went. */
  const change = async (failed: string, send: () => Promise<void>) => {
    setBusy(true)
    try {
      await send()
      showSuccess('Saved.')
    } catch (err) {
      showError(detailMessage(err, failed))
    } finally {
      setBusy(false)
    }
  }
  const choose = (stage: string, name: string) =>
    change('Could not save the runner.', async () => {
      setCurrent((await updateProject(slug, { stage_runners: { ...current, [stage]: name } })).stage_runners ?? {})
    })
  const chooseHonorifics = (checked: boolean) =>
    change(SETTING, async () => setHonorifics((await updateProject(slug, { fluency_guard_standalone_honorifics: checked })).fluency_guard_standalone_honorifics))
  const chooseRestoreCheck = (checked: boolean) =>
    change(SETTING, async () => setRestoreCheck((await updateProject(slug, { check_rereview_restores: checked })).check_rereview_restores))
  const chooseRouteReview = async (on: boolean) => {
    if (routeReviewBlocked) return
    await change(SETTING, async () => setReadsRoutes((await updateProject(slug, { route_review: on })).route_review))
  }
  const chooseExplicit = (checked: boolean) =>
    change(SETTING, async () => setReadsExplicit((await updateProject(slug, { route_explicit: checked })).route_explicit))
  const chooseGroupSize = (size: number) =>
    change(SETTING, async () => setGroupSize((await updateProject(slug, { escalate_group_size: size })).escalate_group_size))
  const chooseQuota = (choice: 'ask' | 'wait' | 'fallback') =>
    change(SETTING, async () => {
      await updateProject(slug, { quota_action: choice })
      setQuotaChoice(choice)
    })

  const saveWaitMinutes = async () => {
    const minutes = Number(waitMinutes)
    if (!Number.isFinite(minutes) || minutes < 5 || minutes > 360) {
      setWaitError('Enter a number from 5 to 360.')
      return
    }
    setWaitError(null)
    if (minutes === savedWaitMinutes) return
    setWaitSaving(true)
    try {
      await updateProject(slug, { quota_max_wait_min: minutes })
      setSavedWaitMinutes(minutes)
      showSuccess('Saved.')
    } catch (err) {
      showError(detailMessage(err, SETTING))
    } finally {
      setWaitSaving(false)
    }
  }

  return (
    <div className="@container flex flex-col gap-3.5">
      {needsReview && (
        <div role="status" className="flex items-start gap-2.5 rounded-card border border-need-line bg-need-bg px-4 py-2.5">
          <TriangleAlert size={16} className="mt-0.5 shrink-0 text-ochre-ink" aria-hidden="true" />
          <p>
            <strong className="font-semibold">Review is off while Fluency is on.</strong>{' '}
            Fluency can still change meaning, and nothing re-checks a rewrite against the source.{' '}
            <button type="button" className="text-indigo underline underline-offset-2" onClick={() => reviewRef.current?.focus()}>
              Choose a Review runner
            </button>
            , or turn Fluency off.
          </p>
        </div>
      )}
      <PartCard title="Stages">
        <div className="flex flex-col">
          <StageRow name="Draft" description="Translates every line from the Japanese.">
          <StageRunnerSelect
            label="Draft runner"
            value={draft}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('draft', name)}
            defaultOption={draft === '' ? { value: '', label: 'Choose a runner', disabled: true } : undefined}
          />
        </StageRow>
        <StageRow
          name="Review"
          description="Checks each draft against the Japanese and keeps, rewrites or flags it."
        >
          <StageRunnerSelect
            label="Review runner"
            value={review}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('review', name)}
            defaultOption={{ value: '', label: 'Off, skip review' }}
            selectRef={reviewRef}
            marked={needsReview}
          />
        </StageRow>
        <StageRow
          name="Fluency"
          description={
            <>
              Polishes the English, reading each line's Japanese source.
              <label className="mt-2 flex w-fit items-center gap-1.5 text-meta">
                <input
                  type="checkbox"
                  className="accent-indigo-solid"
                  disabled={busy || fluency === ''}
                  checked={honorifics}
                  onChange={(e) => void chooseHonorifics(e.target.checked)}
                />
                Protect standalone honorifics (Senpai, Sensei)
              </label>
            </>
          }
        >
          <StageRunnerSelect
            label="Fluency runner"
            value={fluency}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('fluency', name)}
            defaultOption={{ value: '', label: 'Off, skip fluency' }}
          />
        </StageRow>
        <StageRow
          name="QC"
          sub="Always on"
          description="Checks each line against the text box and the glossary. Runs after every chunk, free and without a runner."
        >
          <span className="text-meta text-muted">Automatic, no runner</span>
        </StageRow>
        <StageRow name="Auto-fix" description="Repairs the lines that QC flags. Runs once per pass.">
          <StageRunnerSelect
            label="Auto-fix runner"
            value={autofix}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('autofix', name)}
            defaultOption={{ value: '', label: 'Same as Draft' }}
          />
          <span className="text-meta text-muted">Uses the Draft runner</span>
        </StageRow>
        <StageRow
          name="Read-through"
          description={
            <>
              Reads each route once in story order, in place of Review, Re-review and Escalate.
              <label className="mt-2 flex w-fit items-center gap-1.5 text-meta">
                <input
                  type="checkbox"
                  className="accent-indigo-solid"
                  disabled={busy || !readsRoutes}
                  checked={readsExplicit}
                  aria-describedby={showsExplicitNote ? explicitNoteId : undefined}
                  onChange={(e) => void chooseExplicit(e.target.checked)}
                />
                Include explicit scripts
              </label>
              {showsExplicitNote && (
                <div id={explicitNoteId}>
                  <ExplicitScriptsNote slug={slug} type={reviewType} contentGuard={contentGuard} />
                </div>
              )}
            </>
          }
        >
          <button
            type="button"
            role="switch"
            aria-checked={readsRoutes}
            aria-label="Read-through"
            aria-describedby={routeNoteId}
            aria-disabled={routeReviewBlocked || undefined} // not `disabled`: that would drop the keyboard focus
            onClick={() => void chooseRouteReview(!readsRoutes)}
            className="inline-flex h-8 items-center self-start rounded-control aria-disabled:opacity-50"
          >
            <span
              aria-hidden="true"
              className={`relative h-4 w-7 rounded-full border transition-colors ${readsRoutes ? 'border-indigo-solid bg-indigo-solid' : 'border-rule bg-paper'}`}
            >
              <span className={`absolute top-1/2 size-2.5 -translate-y-1/2 rounded-full transition-all ${readsRoutes ? 'left-3.5 bg-surface' : 'left-0.5 bg-muted'}`} />
            </span>
          </button>
          <span
            id={routeNoteId}
            className={`flex items-center gap-1 text-meta ${readsRoutes && !hasReviewRunner ? 'text-crimson' : 'text-muted'}`}
          >
            {readsRoutes && !hasReviewRunner && <CircleAlert size={14} aria-hidden="true" />}
            {hasReviewRunner ? 'Uses the Review runner' : 'Needs a Review runner'}
          </span>
          <Link to={`/p/${slug}/reference?tab=routes`} className="self-start text-meta text-indigo hover:underline">
            {`Routes (${routeCount})`}
          </Link>
        </StageRow>
        <StageRow
          name="Re-review"
          sub="Runs with Review"
          description={
            <>
              Reviews again the lines Auto-fix repaired or Fluency rewrote, so neither can slip a change of meaning past
              Review. Only runs when there are such lines.
              <label className="mt-2 flex w-fit items-center gap-1.5 text-meta">
                <input
                  type="checkbox"
                  className="accent-indigo-solid"
                  disabled={busy || escalate === ''}
                  checked={restoreCheck}
                  onChange={(e) => void chooseRestoreCheck(e.target.checked)}
                />
                Verify re-review restores
              </label>
              <span className="mt-1 block text-meta text-muted">
                {escalate === ''
                  ? 'Set an Escalate runner to use this.'
                  : "Uses the Escalate runner to keep Fluency's line unless it has a material error."}
              </span>
            </>
          }
        >
          <span className="text-meta text-muted">Uses the Review runner</span>
        </StageRow>
        <StageRow
          name="Escalate"
          description={
            <>
              Re-reads each line that still holds a flag or a QC issue, with up to 150 lines of scene before it and 50
              after.
              <span className="mt-1 block">Nothing re-checks its rewrite afterwards.</span>
              <label className="mt-2 flex w-fit items-center gap-1.5 text-meta">
                Escalate lines per call
                <select
                  className="rounded-control border border-field bg-surface py-0.5 pl-1.5"
                  disabled={busy || escalate === ''}
                  value={groupSize}
                  onChange={(e) => void chooseGroupSize(Number(e.target.value))}
                >
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
              </label>
            </>
          }
        >
          <StageRunnerSelect
            label="Escalate runner"
            value={escalate}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('escalate', name)}
            defaultOption={{ value: '', label: 'Off, skip escalation' }}
          />
        </StageRow>
        <StageRow
          name="Judge"
          description="Rules once on term questions from Review, Fluency, Read-through and Escalate, and on Reference proposals. A failed call goes once to the Fallback, but not for Read-through."
        >
          <StageRunnerSelect
            label="Judge runner"
            value={judge}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('judge', name)}
            defaultOption={{ value: '', label: 'Off, new forms wait for you' }}
          />
        </StageRow>
        <StageRow
          name="Fallback"
          description={
            <>
              Takes over in two cases, in a run or on Reference: the runner was blocked by a prompt filter, or it failed after its
              retries. Put it on another provider, so the same block does not stop it too.
              <span className="mt-1 block">Lines it answers say so in their note and History.</span>
            </>
          }
        >
          <StageRunnerSelect
            label="Fallback runner"
            value={fallback}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('fallback', name)}
            defaultOption={{ value: '', label: 'Off, no fallback' }}
          />
          <fieldset className="mt-2 flex flex-col gap-1 text-meta">
            <legend className="mb-1 font-medium text-body">When agy's quota runs out</legend>
            {(['ask', 'wait', 'fallback'] as const).map((choice) => (
              <label key={choice} className="flex items-center gap-1.5">
                <input
                  type="radio"
                  name="quota_action"
                  className="accent-indigo-solid"
                  checked={quotaChoice === choice}
                  disabled={busy || (fallback === '' && choice !== 'wait')}
                  onChange={() => void chooseQuota(choice)}
                />
                {{ ask: 'Ask me', wait: 'Wait', fallback: 'Use the fallback' }[choice]}
              </label>
            ))}
            {fallback === '' && <span className="text-muted">Set a Fallback runner to use it</span>}
          </fieldset>
          <label className="mt-2 flex items-center gap-2 text-meta">
            <span>Wait at most</span>
            <input
              type="number"
              min={5}
              max={360}
              aria-label="Wait at most"
              aria-describedby={waitError ? 'quota-wait-error' : undefined}
              className="h-8 w-20 rounded-control border border-field bg-input px-2 text-body"
              value={waitMinutes}
              disabled={busy || waitSaving}
              onChange={(e) => setWaitMinutes(e.target.value)}
              onBlur={() => void saveWaitMinutes()}
            />
            <span>minutes</span>
          </label>
          {waitError ? (
            <span id="quota-wait-error" className="text-crimson">{waitError}</span>
          ) : (
            <span className="mt-1 block text-meta text-muted">A quota that resets later than this, or names no time, goes to the fallback.</span>
          )}
        </StageRow>
        </div>
      </PartCard>
      <PartCard title="Reference">
        <StageRow
          name="Reference"
          sub="Also names speakers"
          topRule={false}
          description="Reads the scripts and proposes glossary terms, characters and a style guide for you to check on the Reference page, and names the speaker tags no character matched. One careful pass, not the throughput of a whole run."
        >
          <StageRunnerSelect
            label="Reference runner"
            value={current.prepare ?? ''}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('prepare', name)}
            defaultOption={{ value: '', label: 'Same as Draft' }}
          />
        </StageRow>
        <StageRow
          name="Context"
          description="Writes the Context line at the top of the style guide, which tells every prompt what the game is about."
        >
          <StageRunnerSelect
            label="Context runner"
            value={current.context ?? ''}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('context', name)}
            defaultOption={{ value: '', label: 'Same as Reference' }}
          />
        </StageRow>
        <StageRow
          name="Link routes"
          description="Finds which routes another route must read first, for the Routes page."
        >
          <StageRunnerSelect
            label="Link routes runner"
            value={current.reading_order ?? ''}
            disabled={busy}
            runners={runners}
            onChange={(name) => void choose('reading_order', name)}
            defaultOption={{ value: '', label: 'Same as Reference' }}
          />
        </StageRow>
      </PartCard>
    </div>
  )
}
