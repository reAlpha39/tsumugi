import type {
  AuditStatus,
  AuditOut,
  ReferenceState,
  ReferenceHomeData,
  AgyUsageSnapshot,
  AssistantMode, AssistantSettings, AssistantSettingsOut, BaseStyleGuideOut, ChatState, PageContext,
  AutofixResult,
  PromptStage, PromptStageOut, TemplateText, RenderOut, TryOut,
  CharacterBody,
  CharacterOut,
  DumpFinish,
  DumpStatus,
  EventOut,
  FileOut,
  GamePatch,
  GlossaryBody,
  RowUpdate,
  GlossaryForm,
  GlossaryOut,
  EntryFlag,
  PendingForm,
  TermNoteOut,
  HistoryEntry,
  HostSettings,
  ImportSummary,
  SpeakerDetection,
  JobOut,
  LineCounts,
  LineDetail,
  LineOut,
  LinesPage,
  LinesParams,
  NeedsCounts,
  PatchBuilt,
  Preview,
  ProjectIn,
  ProjectOut,
  ProjectPatch,
  Proposal,
  ProposalEdit,
  ProposalKind,
  ProposalsOut,
  OverviewData,
  Readiness,
  RecheckPreview,
  RecheckResult,
  RunnerUpdate,
  RunnerView,
  RunListPage,
  RunRoutes,
  RunScope,
  SettingsOut,
  SpeakerOut,
  SpotCheck,
  SpotItem,
  SpotVerdict,
  OrderCheck,
  StoryRoute,
  VndbHit,
  VndbImportOut,
  StyleGuideHistoryItem,
  StyleGuideHistoryOut,
} from '../types'

export class ApiError extends Error {
  status: number
  body: unknown

  constructor(status: number, body: unknown) {
    super(`HTTP ${status}`)
    this.status = status
    this.body = body
  }

  /** The backend's `{detail: "..."}`; components branch on it. */
  get detail(): string | undefined {
    const detail = (this.body as { detail?: unknown } | null)?.detail
    return typeof detail === 'string' ? detail : undefined
  }
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 204) return undefined as T
  if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => null))
  return (await res.json()) as T
}

function query(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value)) // the backend answers 422 for an empty file_id=
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

const base = (slug: string) => `/api/projects/${slug}`

// Projects and import
export const listProjects = () => request<ProjectOut[]>('GET', '/api/projects')
export const deleteProject = (slug: string) => request<void>('DELETE', base(slug))
export const createProject = (body: ProjectIn) => request<ProjectOut>('POST', '/api/projects', body)
export const getProject = (slug: string) => request<ProjectOut>('GET', base(slug))
export const updateProject = (slug: string, body: ProjectPatch) => request<ProjectOut>('PATCH', base(slug), body)
export const updateGame = (slug: string, body: GamePatch) => request<ProjectOut>('PATCH', `${base(slug)}/game`, body)
export const detectSpeakers = (slug: string) => request<SpeakerDetection>('GET', `${base(slug)}/speakers/detect`)
export const importProject = (slug: string, encrypted?: boolean) =>
  request<ImportSummary>('POST', `${base(slug)}/import`, { encrypted: encrypted ?? null })
export const getFiles = (slug: string) => request<FileOut[]>('GET', `${base(slug)}/files`)
/** The routes the scripts suggest; saves nothing. */
export const suggestRoutes = (slug: string) => request<{ routes: StoryRoute[] }>('GET', `${base(slug)}/routes/suggest`)
/** What these routes, saved or not, still have to read first, by the Link routes runner; saves nothing. */
export const startOrderCheck = (slug: string, routes: StoryRoute[]) => request<{ id: string }>('POST', `${base(slug)}/routes/order`, { routes })
export const getOrderCheck = (slug: string, id: string) => request<OrderCheck>('GET', `${base(slug)}/routes/order/${encodeURIComponent(id)}`)
export const stopOrderCheck = (slug: string, id: string) => request<{ stopped: boolean }>('POST', `${base(slug)}/routes/order/${encodeURIComponent(id)}/stop`)

// Dump by playing
export const getDump = (slug: string) => request<DumpStatus>('GET', `${base(slug)}/dump`)
export const startDump = (slug: string) => request<DumpStatus>('POST', `${base(slug)}/dump/start`)
export const finishDump = (slug: string) => request<DumpFinish>('POST', `${base(slug)}/dump/finish`)

// Let an agent extract: the running job, if any, and starting one. Its live log and Stop are the jobs routes'.
export type ExtractApproval = { id: number; program: string; sha256: string; url: string | null; args: string[]; reason: string; state: 'pending' }
export const getExtract = (slug: string) => request<{ job_id: number | null; method?: 'agent' | 'cxdec' | null; runner: string | null; mode: 'approval' | 'yolo'; approval: ExtractApproval | null }>('GET', `${base(slug)}/extract`)
export const answerExtractApproval = (slug: string, body: { job_id: number; approval_id: number; allow: boolean }) => request<void>('POST', `${base(slug)}/extract/approval`, body)
export const putExtractRunner = (slug: string, runner: string | null) => request<{ runner: string | null }>('PUT', `${base(slug)}/extract/runner`, { runner })
export const putExtractMode = (slug: string, mode: 'approval' | 'yolo') => request<{ mode: 'approval' | 'yolo' }>('PUT', `${base(slug)}/extract/mode`, { mode })
export const startCxdecExtract = (slug: string) => request<{ job_id: number }>('POST', `${base(slug)}/extract/cxdec`)
export const startExtract = (slug: string) => request<{ job_id: number }>('POST', `${base(slug)}/extract`)

// Lines
export const getLines = (slug: string, params: LinesParams = {}) =>
  request<LinesPage>('GET', `${base(slug)}/lines${query({ ...params })}`)
export const getLineCounts = (slug: string, params: { file_id?: number; q?: string } = {}) =>
  request<LineCounts>('GET', `${base(slug)}/lines/counts${query({ ...params })}`)
export const getLineDetail = (slug: string, id: number) => request<LineDetail>('GET', `${base(slug)}/lines/${id}/detail`)
export const editLine = (slug: string, id: number, translation: string) =>
  request<LineOut>('PATCH', `${base(slug)}/lines/${id}`, { translation })
export const previewLine = (slug: string, id: number, translation: string) =>
  request<Preview>('POST', `${base(slug)}/lines/${id}/preview`, { translation })
export const approveLine = (slug: string, id: number) => request<LineOut>('POST', `${base(slug)}/lines/${id}/approve`)
export const retranslateLine = (slug: string, id: number) =>
  request<LineOut>('POST', `${base(slug)}/lines/${id}/retranslate`)
export const autofixLine = (slug: string, id: number) =>
  request<AutofixResult>('POST', `${base(slug)}/lines/${id}/autofix`)
export const getLineHistory = (slug: string, id: number) =>
  request<{ entries: HistoryEntry[] }>('GET', `${base(slug)}/lines/${id}/history`)
export const getNeedsCounts = (slug: string) =>
  request<NeedsCounts>('GET', `${base(slug)}/triage/counts`)
export const fixPunctuation = (slug: string, lineId: number) =>
  request<LineOut>('POST', `${base(slug)}/lines/${lineId}/qc/fix-punctuation`)
export const dismissQcIssue = (slug: string, lineId: number, rule: string, key?: string) =>
  request<LineOut>('POST', `${base(slug)}/lines/${lineId}/qc/dismiss`, { rule, key: key ?? '' })
export const previewQcRecheck = (slug: string) =>
  request<RecheckPreview>('POST', `${base(slug)}/qc/recheck/preview`)
export const applyQcRecheck = (slug: string) =>
  request<RecheckResult>('POST', `${base(slug)}/qc/recheck`)

// Spot-check
export const getSpotCheck = (slug: string) => request<SpotCheck>('GET', `${base(slug)}/spot-check`)
export const startSpotSample = (slug: string) => request<SpotCheck>('POST', `${base(slug)}/spot-check/sample`)
export const judgeLine = (slug: string, lineId: number, verdict: SpotVerdict, reason: string | null) =>
  request<SpotItem>('POST', `${base(slug)}/spot-check/lines/${lineId}/verdict`, { verdict, reason })

// Runs
export const getRunRoutes = (slug: string) => request<RunRoutes>('GET', `${base(slug)}/pipeline/routes`)
export const runPipeline = (
  slug: string,
  scope: RunScope = {},
  options: { review_accepted?: boolean; fluency_accepted?: boolean } = {},
) => request<{ id: number }>('POST', `${base(slug)}/pipeline`, { scope, options })
export const listJobs = (slug: string, params: { limit?: number; offset?: number } = {}) =>
  request<RunListPage>('GET', `${base(slug)}/jobs${query({ ...params })}`)
export const getLatestJob = (slug: string) => request<JobOut>('GET', `${base(slug)}/jobs/latest`)
export const getJob = (slug: string, id: number) => request<JobOut>('GET', `${base(slug)}/jobs/${id}`)
export const pauseJob = (slug: string, id: number) => request<JobOut>('POST', `${base(slug)}/jobs/${id}/pause`)
export const resumeJob = (slug: string, id: number) => request<JobOut>('POST', `${base(slug)}/jobs/${id}/resume`)
/** Reopens the latest run after a Stop or a failure, at the stage it had reached. */
export const continueJob = (slug: string, id: number) => request<JobOut>('POST', `${base(slug)}/jobs/${id}/continue`)
export const stopJob = (slug: string, id: number) => request<JobOut>('POST', `${base(slug)}/jobs/${id}/stop`)
export const answerQuota = (slug: string, jobId: number, choice: 'wait' | 'fallback') =>
  request<JobOut>('POST', `${base(slug)}/jobs/${jobId}/quota`, { choice })
export const getJobLog = (slug: string, id: number, params: { after?: number; decisions?: boolean; limit?: number } = {}) =>
  request<EventOut[]>('GET', `${base(slug)}/jobs/${id}/log${query({ ...params })}`)

/**
 * Live run updates. Closes itself once the job has finished; the returned function closes it early.
 * When the browser gives up on the stream (the server refused a reconnect, e.g. a 401 after a restart),
 * the job is read once more: its status reaches `onJob`, or the refusal reaches `onError`.
 */
export function openJobStream(
  slug: string,
  id: number,
  after: number,
  handlers: { onLog: (event: EventOut) => void; onJob: (job: JobOut) => void; onError: (err: unknown) => void },
): () => void {
  const source = new EventSource(`${base(slug)}/jobs/${id}/stream?after=${after}`)
  source.addEventListener('log', (e) => handlers.onLog(JSON.parse((e as MessageEvent<string>).data) as EventOut))
  source.addEventListener('job', (e) => {
    const job = JSON.parse((e as MessageEvent<string>).data) as JobOut
    handlers.onJob(job)
    if (job.finished_at) source.close() // otherwise the browser reconnects when the server ends the stream
  })
  source.addEventListener('error', () => {
    if (source.readyState === EventSource.CLOSED) getJob(slug, id).then(handlers.onJob, handlers.onError)
  })
  return () => source.close()
}

// Characters and speakers
export const getCharacters = (slug: string) => request<CharacterOut[]>('GET', `${base(slug)}/characters`)
export const createCharacter = (slug: string, body: Pick<CharacterBody, 'name_jp'> & Partial<CharacterBody>) =>
  request<CharacterOut>('POST', `${base(slug)}/characters`, body)
export const updateCharacter = (slug: string, id: number, body: Partial<CharacterBody> & { update_rows?: number[] }) =>
  request<CharacterOut>('PATCH', `${base(slug)}/characters/${id}`, body)
export const renamePreview = (slug: string, id: number, body: { family_en: string; given_en: string }) =>
  request<RowUpdate[]>('POST', `${base(slug)}/characters/${id}/rename-preview`, body)
export const createCharacterForEntry = (slug: string, entryId: number, body: CharacterBody) =>
  request<{ character: CharacterOut; entry: GlossaryOut }>('POST', `${base(slug)}/glossary/${entryId}/character`, body)
export const deleteCharacter = (slug: string, id: number) => request<void>('DELETE', `${base(slug)}/characters/${id}`)
export const getSpeakers = (slug: string) => request<SpeakerOut[]>('GET', `${base(slug)}/speakers`)

// VNDB
export const searchVndb = (slug: string, q: string) => request<VndbHit[]>('GET', `${base(slug)}/vndb/search${query({ q })}`)
export const importVndb = (slug: string, vndbId: string) => request<VndbImportOut>('POST', `${base(slug)}/vndb/import`, { vndb_id: vndbId })

// Glossary
export const getGlossary = (slug: string) => request<GlossaryOut[]>('GET', `${base(slug)}/glossary`)
export const createGlossaryEntry = (slug: string, body: GlossaryBody) => request<GlossaryOut>('POST', `${base(slug)}/glossary`, body)
export const updateGlossaryEntry = (slug: string, id: number, body: Partial<GlossaryBody>) =>
  request<GlossaryOut>('PATCH', `${base(slug)}/glossary/${id}`, body)
export const deleteGlossaryEntry = (slug: string, id: number) => request<void>('DELETE', `${base(slug)}/glossary/${id}`)
export const addGlossaryForm = (slug: string, entryId: number, body: { text: string; when_note: string }) =>
  request<GlossaryForm>('POST', `${base(slug)}/glossary/${entryId}/forms`, body)
export const keepGlossaryForm = (slug: string, formId: number, body: { when_note: string }) =>
  request<GlossaryForm>('POST', `${base(slug)}/glossary/forms/${formId}/keep`, body)
export const updateGlossaryForm = (slug: string, formId: number, body: { when_note: string }) =>
  request<GlossaryForm>('PATCH', `${base(slug)}/glossary/forms/${formId}`, body)
export const removeGlossaryForm = (slug: string, formId: number) => request<void>('DELETE', `${base(slug)}/glossary/forms/${formId}`)
export const getEntryFlags = (slug: string) => request<EntryFlag[]>('GET', `${base(slug)}/glossary/flags`)
export const getPendingForms = (slug: string) => request<PendingForm[]>('GET', `${base(slug)}/glossary/pending-forms`)
export const getTermNotes = (slug: string, entryId: number) => request<TermNoteOut[]>('GET', `${base(slug)}/glossary/${entryId}/notes`)

// Setup
export const startPrepare = (slug: string, includeDeclined = false) =>
  request<{ id: number }>('POST', `${base(slug)}/prepare`, { include_declined: includeDeclined })
export const startAudit = (slug: string) => request<{ id: number }>('POST', `${base(slug)}/audit`)
export const getReferenceState = (slug: string) => request<ReferenceState>('GET', `${base(slug)}/reference/state`)
export const getReferenceHome = (slug: string) => request<ReferenceHomeData>('GET', `${base(slug)}/reference/home`)
/** Every audit proposal, or those in one status (counts stay project-wide). */
export const getAudit = (slug: string, status?: AuditStatus) =>
  request<AuditOut>('GET', `${base(slug)}/audit${status ? `?status=${status}` : ''}`)
export const getProposals = (slug: string, kind: ProposalKind = 'glossary') =>
  request<ProposalsOut>('GET', `${base(slug)}/proposals${query({ kind })}`)
export const acceptProposal = (slug: string, id: number, edit?: ProposalEdit) =>
  request<Proposal>('POST', `${base(slug)}/proposals/${id}/accept`, edit)
export const rejectProposal = (slug: string, id: number) =>
  request<Proposal>('POST', `${base(slug)}/proposals/${id}/reject`)
export const restoreProposal = (slug: string, id: number) =>
  request<Proposal>('POST', `${base(slug)}/proposals/${id}/restore`)
export const rollbackProposal = (slug: string, id: number) =>
  request<Proposal>('POST', `${base(slug)}/proposals/${id}/rollback`)
export const getStyleGuideHistory = (slug: string) =>
  request<StyleGuideHistoryOut>('GET', `${base(slug)}/style-guide/history`)
export const restoreStyleGuideVersion = (slug: string, id: number) =>
  request<{ style_guide: string; items: StyleGuideHistoryItem[] }>('POST', `${base(slug)}/style-guide/versions/${id}/restore`)
export const acceptAllProposals = (slug: string) =>
  request<{ accepted: number; skipped: number }>('POST', `${base(slug)}/proposals/accept-all`)
export const rejectRemaining = (slug: string) =>
  request<{ rejected: number }>('POST', `${base(slug)}/proposals/reject-remaining`)

// Overview
export const getOverview = (slug: string) => request<OverviewData>('GET', `${base(slug)}/overview`)

// Patch
export const getReadiness = (slug: string) => request<Readiness>('GET', `${base(slug)}/patch/readiness`)
export const buildPatch = (slug: string) => request<PatchBuilt>('POST', `${base(slug)}/patch/build`)
export const installPatch = (slug: string) => request<{ name: string }>('POST', `${base(slug)}/patch/install`)
export const uninstallPatch = (slug: string) => request<void>('POST', `${base(slug)}/patch/uninstall`)
export const launchGame = (slug: string) => request<void>('POST', `${base(slug)}/launch`)

// Settings
export const getAgyUsage = (refresh = false) =>
  request<AgyUsageSnapshot>('GET', `/api/settings/agy-usage${refresh ? '?refresh=true' : ''}`)

export const getSettings = () => request<SettingsOut>('GET', '/api/settings')
export const putRunners = (runners: RunnerUpdate[]) => request<RunnerView[]>('PUT', '/api/settings/runners', runners)
export const putRunnerKey = (name: string, key: string) =>
  request<void>('PUT', `/api/settings/runners/${encodeURIComponent(name)}/key`, { key })
export const deleteRunnerKey = (name: string) =>
  request<void>('DELETE', `/api/settings/runners/${encodeURIComponent(name)}/key`)
export const putLanHostActions = (enabled: boolean) =>
  request<HostSettings>('PUT', '/api/settings/lan-host-actions', { enabled })
export const getCodexUsage = (refresh = false) =>
  request<AgyUsageSnapshot>('GET', `/api/settings/codex-usage${refresh ? '?refresh=true' : ''}`)
export const putCliContentGuard = (cli: 'agy' | 'codex', enabled: boolean) =>
  request<{ cli_content_guard: Record<string, boolean> }>('PUT', '/api/settings/cli-content-guard', { cli, enabled })
export const putCliCustomAgent = (cli: 'agy' | 'codex', enabled: boolean) =>
  request<{ cli_custom_agent: Record<string, boolean> }>('PUT', '/api/settings/cli-custom-agent', { cli, enabled })
export const putHostSettings = (body: Partial<HostSettings>) => request<HostSettings>('PUT', '/api/settings/host', body)
export const regenerateToken = () => request<{ token: string }>('POST', '/api/settings/token/regenerate')

// Prompt Studio
export const getPrompts = (slug: string) => request<{ stages: Record<PromptStage, PromptStageOut> }>('GET', `${base(slug)}/prompts`)
export const savePrompt = (slug: string, stage: PromptStage, body: TemplateText) =>
  request<PromptStageOut>('PUT', `${base(slug)}/prompts/${stage}`, body)
export const renderPrompt = (slug: string, stage: PromptStage, body: TemplateText & { line_id: number; runner: string | null }) =>
  request<RenderOut>('POST', `${base(slug)}/prompts/${stage}/render`, body)
export const randomLines = (slug: string, stage: PromptStage) =>
  request<{ line_ids: number[] }>('GET', `${base(slug)}/prompts/${stage}/random-lines`)
export const startTry = (slug: string, stage: PromptStage, body: { line_ids: number[]; runner: string; templates: TemplateText[] }) =>
  request<{ id: string }>('POST', `${base(slug)}/prompts/${stage}/try`, body)
export const getTry = (slug: string, stage: PromptStage, id: string) =>
  request<TryOut>('GET', `${base(slug)}/prompts/${stage}/try/${encodeURIComponent(id)}`)
export const stopTry = (slug: string, stage: PromptStage, id: string) =>
  request<{ stopped: boolean }>('POST', `${base(slug)}/prompts/${stage}/try/${encodeURIComponent(id)}/stop`)

// Assistant: `after` is the last message id the page holds; the answer carries the rows since then.
const assistant = (slug: string) => `${base(slug)}/assistant`
export const getChat = (slug: string, after = 0) => request<ChatState>('GET', `${assistant(slug)}${query({ after })}`)
export const sendMessage = (slug: string, text: string, context: PageContext | null, after: number) =>
  request<ChatState>('POST', `${assistant(slug)}/messages${query({ after })}`, { text, context })
export const answerCard = (slug: string, cardId: number, answer: 'run' | 'cancel', after: number) =>
  request<ChatState>('POST', `${assistant(slug)}/cards/${cardId}${query({ after })}`, { answer })
export const stopTurn = (slug: string, after: number) => request<ChatState>('POST', `${assistant(slug)}/stop${query({ after })}`)
export const putAssistantMode = (slug: string, mode: AssistantMode) =>
  request<{ mode: AssistantMode }>('PUT', `${assistant(slug)}/mode`, { mode })
export const clearChat = (slug: string) => request<void>('DELETE', assistant(slug))
export const getAssistantSettings = () => request<AssistantSettingsOut>('GET', '/api/settings/assistant')
export const putAssistantSettings = (body: AssistantSettings) => request<AssistantSettingsOut>('PUT', '/api/settings/assistant', body)
export const getBaseStyleGuide = () => request<BaseStyleGuideOut>('GET', '/api/settings/base-style-guide')
/** `null` restores the shipped default. */
export const putBaseStyleGuide = (text: string | null) =>
  request<BaseStyleGuideOut>('PUT', '/api/settings/base-style-guide', { text })
export const clearAllChats = () => request<{ cleared: number }>('DELETE', '/api/assistant/chats')
