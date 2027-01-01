// Mirrors the backend response bodies (backend/app/api/*.py). Datetimes are ISO strings with a UTC offset.

export interface Progress {
  total: number
  translated: number
  accepted: number
  reviewed: number // edited by a person, not yet approved
  approved: number
  needs_you: number
  errors: number
  warnings: number
}

export type JobStatus = 'queued' | 'running' | 'paused' | 'done' | 'done_with_errors' | 'failed' | 'cancelled'

export interface LastRun {
  id: number
  status: JobStatus
  created_at: string
  finished_at: string | null
}

/** The scripts one Route review session reads in order. */
export interface StoryRoute {
  name: string
  before: string[] // names of the routes read first
  scripts: number[] // script file ids in story order
}

/** A route takes another one for granted: a line of its own says so. */
export interface ReadFirstLink {
  route: string
  reads: string
  line_id: number
  quote: string
  why: string
}

/** A Link routes check. `answers`: calls done so far. `unproven`: named by the runner without a line that shows it, so not added. */
export interface OrderCheck {
  done: boolean
  answers: number
  error: string | null
  links: ReadFirstLink[]
  unproven: Pick<ReadFirstLink, 'route' | 'reads'>[]
}

export interface ProjectOut {
  id: string // the slug
  title: string
  developer: string | null
  vndb_id: string | null
  cover_path: string | null
  engine: string
  game_path: string
  game_exe: string | null
  extracted_dir: string | null
  source_lang: string
  target_lang: string
  chars_per_line: number
  lines_per_box: number
  parser_config: Record<string, unknown>
  reads_ks: boolean // the import reads .ks scripts, so Detect speakers applies
  stage_runners: Record<string, string>
  fluency_guard_standalone_honorifics: boolean
  check_rereview_restores: boolean
  escalate_group_size: number
  quota_action: 'ask' | 'wait' | 'fallback'
  quota_max_wait_min: number
  route_review: boolean
  route_explicit: boolean // Read-through and Link routes read the scripts whose name says h-scene
  routes: StoryRoute[]
  needs_unencrypted_dll: boolean
  install_method: InstallMethod
  installed_dll: boolean
  installed_patch_name: string | null
  created_at: string
  updated_at: string
  progress: Progress
  last_run: LastRun | null
  pending_proposals: number
  /** Waiting count for the Reference nav badge; the Projects list leaves it out. */
  reference_waiting?: ReferenceCounts
  last_qc_recheck: QcRecheckRecord | null
}

export interface ProjectIn {
  title: string
  game_path: string
  extracted_dir?: string | null
  game_exe?: string | null
}

export type InstallMethod = 'version_dll' | 'krkrpatch'

export interface ProjectPatch {
  chars_per_line?: number
  lines_per_box?: number
  parser_config?: Record<string, unknown>
  stage_runners?: Record<string, string>
  fluency_guard_standalone_honorifics?: boolean
  check_rereview_restores?: boolean
  escalate_group_size?: number
  quota_action?: 'ask' | 'wait' | 'fallback'
  quota_max_wait_min?: number
  route_review?: boolean
  route_explicit?: boolean
  routes?: StoryRoute[]
  style_guide?: string
  install_method?: InstallMethod
}

/** PATCH /api/projects/{slug}/game (host only). Unsent fields keep their value; null or '' clears the two optional ones. */
export interface GamePatch {
  game_path?: string | null // null is refused: the game folder cannot be empty
  extracted_dir?: string | null
  game_exe?: string | null
}

export type LineStatus = 'untranslated' | 'drafted' | 'accepted' | 'reviewed' | 'approved' | 'orphaned'
export type QcStatus = 'clean' | 'warning' | 'error'

export interface QcRecheckRecord {
  at: string
  cause: string
  checked: number
  sent_back: number
  by_reason: Record<string, number>
}

export interface RecheckPreview {
  checked: number
  would_send_back: number
  by_reason: Record<string, number>
  /** `reason` is the `by_reason` key the line is an example of. */
  samples: { line_id: number; label: string; reason: string; message: string; translation: string }[]
}

export interface RecheckResult {
  checked: number
  sent_back: number
  by_reason: Record<string, number>
}

export interface QcIssue {
  rule: string
  message: string
  severity: 'error' | 'warning'
  key?: string
}

export interface Preview {
  lines: string[]
  fits: boolean
  chars_per_line: number
  lines_per_box: number
  /** The widest row: in the game's cells for NScripter2, in characters for the others. */
  longest_row: number
}

export interface LineFlag {
  stage?: string
  author?: string
  note: string
  created_at?: string
}

export interface LineOut {
  id: number
  character_id: number | null
  file_id: number
  file_path: string
  ordinal: number
  line_type: string // dialogue | narration | choice
  speaker_raw: string | null
  speaker_en: string | null
  last_stage: string | null
  source: string
  translation: string | null
  status: LineStatus
  qc_status: QcStatus
  qc_issues: QcIssue[]
  flags: LineFlag[]
  note: string | null
  reasons: string[] // labels; filled only when the window is asked with needs_you
  preview: Preview
}

export interface LineContext {
  id: number
  speaker_raw: string | null
  source: string
  translation: string | null
}

export interface Reason {
  kind: 'qc' | 'flag' | 'failed' | 'orphaned'
  label: string
  message: string
  rule?: string
  key?: string
  severity?: 'error' | 'warning'
}

export interface LineDetail {
  line: LineOut
  before: LineContext[]
  after: LineContext[]
  reasons: Reason[]
  /** The row index of the line in the Scripts window filtered to its file (to Orphaned, for an orphan). */
  position: number
}

export interface AutofixResult {
  line: LineOut
  outcome: 'fixed' | 'kept'
  note: string | null
}

export interface LinesPage {
  total: number
  items: LineOut[]
}

export interface LinesParams {
  offset?: number
  limit?: number
  file_id?: number
  speaker?: string
  status?: string
  qc?: string
  q?: string
  needs_you?: boolean
  agent?: boolean
  reason?: string
  term?: string
  source?: string
  character_id?: number
  /** Comma-joined line ids. */
  ids?: string
}

export interface LineCounts {
  total: number
  status: Partial<Record<LineStatus, number>>
  qc: Partial<Record<QcStatus, number>>
  agent: number
  files: Record<string, number>
}

export interface NeedsGroup {
  key: string
  label: string
  count: number
}

/** A glossary term that holds queue lines back. A term whose entry is gone has none of the last three. */
export interface NeedsTerm {
  term: string
  count: number
  entry_id: number | null
  target: string | null
  category: GlossaryCategory | null
}

export interface NeedsCounts {
  total: number
  groups: NeedsGroup[]
  terms: NeedsTerm[]
}

export interface FileOut {
  id: number
  relative_path: string
  lines: number
  by_status: Partial<Record<LineStatus, number>>
  triage: number
}

/** What the first import would decide for the .ks speaker convention (GET /speakers/detect). */
export interface SpeakerDetection {
  applies: boolean
  keys: Record<string, unknown>
  messages: number
  named: number
  names: number
  summary: string
  skipped: number
  reason: string | null
}

export interface ImportSummary {
  kept: number
  moved: number
  new: number
  orphaned: number
  needs_unencrypted_dll: boolean
  // Always present in an import answer; absent in an extract event recorded before it existed.
  unreadable?: string[]
  // Present only when an import recorded step events (e.g. hibiki); absent on older answers.
  events?: EventOut[]
}

export interface DumpStatus {
  running: boolean
  started_at: string | null
  scripts_seen: number
}

export interface DumpFinish {
  dump: { moved: number; copied: number; deleted: number }
  import: ImportSummary
}

export interface JobStats {
  lines_processed: number
  accepted: number
  retries: number
  tokens_in: number | null
  tokens_out: number | null
  tokens_cached?: number | null // part of tokens_in; absent or null when no runner reports it
  avg_latency_ms: number | null
  // Absent in older payloads and pruned runs.
  cost?: number | null
  batch_cost?: number | null
  cost_partial?: boolean
}

export interface JobFile {
  path: string
  total: number
  processed: number
}

export interface JobLogEntry {
  line_ids: number[]
  error: string
}

export interface JobRunner {
  name?: string
  model?: string
}

export interface JobStage {
  key: 'draft' | 'review' | 'fluency' | 'qc' | 'autofix' | 'route_review' | 'rereview' | 'escalate'
  label: string
  state: 'waiting' | 'current' | 'done' | 'skipped' // skipped: its turn is over and it read nothing (Read-through only)
  done: number | null
  total: number | null
}

export interface JobOut {
  id: number
  kind: RunKind | null
  stage: string
  status: JobStatus
  /** Paused, with calls sent before the Pause still running. */
  pausing: boolean
  chunks_done: number
  chunks_total: number
  created_at: string
  started_at: string | null
  finished_at: string | null
  log: JobLogEntry[]
  summary: Record<string, unknown>
  stats: JobStats
  files: JobFile[]
  runner: JobRunner
  stages: JobStage[]
  quota: JobQuota | null
}

export interface JobQuota {
  runner: string
  resets_at: string
  fallback: string | null
  decided: 'wait' | 'fallback' | null
}

export type RunKind = 'pipeline' | 'prepare' | 'audit' | 'names' | 'extract'

export interface RunListItem {
  id: number
  kind: RunKind
  stage: string
  status: JobStatus
  pausing: boolean
  created_at: string
  started_at: string | null
  finished_at: string | null
  runner: string | null
  files: number
  lines: number
  failed_chunks: number
  accepted: number | null
}

export interface RunListPage {
  items: RunListItem[]
  total: number
}

export interface EventOut {
  id: number
  created_at: string
  stage: string
  kind: string
  decision: boolean
  message: string
  line_ids: number[]
  data: Record<string, unknown>
}

export interface FailureDiagnostics {
  runner?: string
  attempts: { title?: string; runner?: string; response: string | null; reason?: string; line_ids?: number[] }[]
}

export interface RunScope {
  file_ids?: number[]
}

export interface AcceptedOptions {
  review_accepted: boolean
  fluency_accepted: boolean
}

/** What a run would have to do in one script; `both` is what the two accepted-line options add together. */
export interface ScriptCount {
  id: number
  left: number
  review: number
  polish: number
  both: number
  blocks: boolean // holds back the routes read after its own
}

export interface RunRoutes {
  routes: StoryRoute[]
  route_review: boolean
  scripts: ScriptCount[]
}

export type ErrorLine = { id: number; file: string; label: string }

export interface PatchShips {
  english: number
  accepted: number
  approved: number
  edited: number
  triage: number
  drafted: number
  errors: number
  untranslated: number
}

export interface PatchBuild {
  state: 'not_built' | 'stale' | 'current'
  installable: boolean
  built_at: string | null
  changed_lines: number
  file: string | null
  errors_left_out: number | null
  font_lowered: number | null
}

export interface PatchInstall {
  state: 'none' | 'installed' | 'older'
  name: string | null
  removable: boolean
  folder: string
  exe: string | null
}

// error_lines holds at most 20 lines; `errors` is the full count.
export type Readiness = Progress & { error_lines: ErrorLine[]; ships: PatchShips; build: PatchBuild; install: PatchInstall }

export interface PatchBuilt {
  patch: string
  readiness: Readiness
}

export type Reasoning = 'default' | 'off' | 'low' | 'medium' | 'high' | 'xhigh' | 'max'

export interface RunnerConfig {
  name: string
  type: 'api' | 'agy' | 'codex'
  base_url: string | null // null for an agy or codex runner
  model: string
  json_mode: boolean
  structured_output: boolean // send each request's reply schema; an API runner with JSON mode only
  max_concurrency: number
  chunk_size: number
  timeout_s: number
  reasoning: Reasoning // 'default' sends no field; an agy runner ignores it
  batch: boolean // draft stage through OpenRouter's batch API; only an openrouter.ai API runner
}

export type RunnerView = RunnerConfig & { has_key: boolean }
export type RunnerUpdate = RunnerConfig & { previous_name?: string }

export interface HostSettings {
  bind_host: string
  port: number
  workspace_root: string
  locale_emulator_path: string | null
  agy_path: string | null
  codex_path: string | null
  user_tools_dir: string | null
  lan_host_actions: boolean
}

export interface SettingsOut {
  runners: RunnerView[]
  host: HostSettings
  /** One value per CLI runner type; a missing key is CLI default. */
  cli_custom_agent: Record<string, boolean>
  cli_content_guard: Record<string, boolean>
}

/**
 * The eight fields a person edits on a character. The server trims them and decides which count as edited. The full
 * English name is not one of them: the server joins the two parts, family first, so a write sends the parts.
 */
export interface CharacterBody {
  name_jp: string
  family_en: string
  given_en: string
  speaker_en: string // the name in the game's name box; empty means the Given name is used
  aliases: string[]
  gender: string
  notes: string
  personality_prompt: string // shown as "speaking style"
}

export interface CharacterOut extends CharacterBody {
  id: number
  name_en: string // the two parts joined, family first; empty when both are empty
  vndb_char_id: string | null
  user_edited_fields: string[]
  auto_named: boolean // a draft run named it; the server clears it when the owner edits a name, and never reads it from a body
  lines: number
}

/** A speaker tag in the script that no character holds yet. */
export interface SpeakerOut {
  speaker: string
  lines: number
}

/** A novel VNDB found for a search. */
export interface VndbHit {
  id: string
  title: string
  alttitle: string | null
  released: string | null
}

/** What an import from VNDB did: counts of characters, and how many lines now have one. */
export interface VndbImportOut {
  vndb_id: string
  added: number
  updated: number
  linked: number
  skipped: number
  ambiguous_keys: number
  lines_resolved: number
}

export type GlossaryCategory = 'location' | 'item' | 'concept' | 'other' | 'person'
export type GlossaryKind = 'fixed' | 'flexible'

/** The four fields a person edits on a glossary term. The server trims the text. */
export interface GlossaryBody {
  source_term: string
  target_term: string
  category: GlossaryCategory
  notes: string
  kind: GlossaryKind
  source_exclusions?: string[]
  /** Null unlinks; only a person row may have one. */
  character_id?: number | null
}

export interface GlossaryOut extends GlossaryBody {
  id: number
  forms: GlossaryForm[]
  note_count: number
  character_id: number | null
  owner_ids: number[]
  name_kind: 'name' | 'address' | 'nickname' | null
  name_part: 'family' | 'given' | 'full' | null
  mismatch: boolean
}

/** One glossary row a character rename would change, as the rename preview lists it. */
export interface RowUpdate {
  entry_id: number
  source_term: string
  old: string
  new: string
  owners: number
  ticked: boolean
}

export interface GlossaryForm {
  id: number
  text: string
  when_note: string
  status: 'listed' | 'pending' | 'suggested'
  origin: string
  line_id: number | null
  reason: string | null
  draft_note: string | null
  created_at: string
}

export interface PendingForm extends GlossaryForm {
  entry_id: number
  source_term: string
  main_form: string
}

/** A form a stage wanted that the judge refused to apply; the owner reads the reason and dismisses it. */
export interface EntryFlag {
  id: number
  entry_id: number
  source_term: string
  main_form: string
  text: string
  reason: string
  line_id: number | null
  created_at: string
}

export interface TermNoteOut {
  line_id: number
  note: string
  created_at: string
}

export interface HistoryEntry {
  id: string
  stage: string
  author: string
  action: string
  note: string | null
  text: string | null
  created_at: string
}

export type SpotVerdict = 'good' | 'back'

export interface SpotItem {
  verdict: SpotVerdict | null
  reason: string | null
  line: LineOut
}

export interface SpotCounts {
  to_check: number
  good: number
  back: number
}

export interface SpotSample {
  id: number
  created_at: string
  counts: SpotCounts
  items: SpotItem[]
}

export interface SpotCheck {
  pool: number
  sample: SpotSample | null
}

// Proposals and prepare
export type ProposalKind = 'glossary' | 'character' | 'style_guide' | 'family_name' | 'identity' | 'context'
export type ProposalStatus = 'pending' | 'flagged' | 'accepted' | 'rejected'

export interface ProposalSample {
  line_id: number
  file_path: string
  ordinal: number
  source: string
  translation: string | null
}

/** What the glossary holds now for an accepted proposal (set by GET /proposals). */
export type LiveGlossary = {
  state: 'same' | 'edited' | 'missing'
  entry?: {
    id: number
    source_term: string
    target_term: string
    category: GlossaryCategory
    notes: string
    kind: GlossaryKind
    source_exclusions?: string[]
    forms: { text: string; when_note: string; status: string; origin: string }[]
  }
}

export interface GlossaryPayload {
  english: string
  category: GlossaryCategory
  entry_note: string
  kind: GlossaryKind
  marker: 'drift' | 'stiff' | ''
  evidence: {
    form_lines: number
    term_lines: number
  }
  sample_line_ids: number[]
  /** Set when the judge looked at the proposal; a flagged one carries its doubt here. */
  judged?: {
    verdict: string
    reason: string
    runner?: string
    gate?: string
    english?: string
    /** What the judge would use, when it flagged the proposal; only the fields it names. */
    suggest?: { english?: string; kind?: GlossaryKind; category?: GlossaryCategory; entry_note?: string }
  }
  /** Only on accepted proposals. */
  live?: LiveGlossary
}

export interface CharacterPayload {
  name: string
  is_new: boolean
  style: string
  held: {
    name_en: string
    gender: string
    notes: string
  }
  line_count: number
  sample_line_ids: number[]
  judged?: { verdict: string; reason?: string; gate?: string; runner?: string }
}

export interface StyleGuidePayload {
  // rules first: a rolled-back addition keeps stale text/based_on
  rules?: string[]
  text?: string
  based_on?: string
  sample_line_ids: number[]
  /** Only on accepted proposals. */
  live?: { state: 'same' | 'edited' }
}

export type StyleGuideWho = 'you' | 'Reference' | 'Assistant'

export type StyleGuideHistoryItem =
  | {
      type: 'version'
      id: number
      event: string
      label: string
      who: StyleGuideWho | null
      at: string
      added: string[]
      removed: string[]
      current: boolean
      restored_from_at: string | null
    }
  | { type: 'rejected'; proposal_id: number; label: string; who: 'you'; at: string; rules: string[] }

export interface StyleGuideHistoryOut {
  style_guide: string
  cut: number
  items: StyleGuideHistoryItem[]
}

export interface GlossaryProposal {
  id: number
  kind: 'glossary'
  key: string
  status: ProposalStatus
  note: string | null
  payload: GlossaryPayload
  samples: ProposalSample[]
  created_at: string
  decided_at: string | null
}

export interface CharacterProposal {
  id: number
  kind: 'character'
  key: string
  status: ProposalStatus
  note: string | null
  payload: CharacterPayload
  samples: ProposalSample[]
  created_at: string
  decided_at: string | null
}

export interface StyleGuideProposal {
  id: number
  kind: 'style_guide'
  key: string
  status: ProposalStatus
  note: string | null
  payload: StyleGuidePayload
  samples: ProposalSample[]
  created_at: string
  decided_at: string | null
}

/** A family name found in a full name: Accept renames the character and moves the full-name glossary rows onto it. */
export interface FamilyNameProposal {
  id: number
  kind: 'family_name'
  key: string
  status: ProposalStatus
  note: string | null
  payload: {
    character_id: number
    name_jp: string
    family_jp: string
    family_en: string
    line_count: number
    sample_line_ids: number[]
  }
  samples: ProposalSample[]
  created_at: string
  decided_at: string | null
}

/** Two characters the script says are one person: Accept appends a note to each, naming the other. */
export interface IdentityProposal {
  id: number
  kind: 'identity'
  key: string
  status: ProposalStatus
  note: string | null
  payload: {
    character_ids: [number, number]
    names: [string, string]
    note_a: string
    note_b: string
    sample_line_ids: number[]
  }
  samples: ProposalSample[]
  created_at: string
  decided_at: string | null
}

/** A new Context line for the style guide: Accept replaces the guide's Context span (`replaces`) with the fixed opening plus `text`. */
export interface ContextProposal {
  id: number
  kind: 'context'
  key: string
  status: ProposalStatus
  note: string | null
  payload: { text: string; replaces: string; sample_line_ids: number[] }
  created_at: string
  decided_at: string | null
}

export type Proposal = GlossaryProposal | CharacterProposal | StyleGuideProposal | FamilyNameProposal | IdentityProposal | ContextProposal

export interface PrepareJob {
  id: number
  status: string
  chunks_done: number
  chunks_total: number
  started_at: string | null
  finished_at: string | null
  /** The runner the job ran with: the `prepare` slot, or Draft when that slot is empty. */
  runner?: { name?: string; model?: string }
  summary: {
    candidates?: number
    asked?: number
    proposed?: number
    declined?: number
    /** Set when the Judge slot ran in this scan: asked, accepted, edited, flagged, failed. */
    judge?: Record<string, number>
    /** The same for the speaking styles it judged. */
    style_judge?: Record<string, number>
    /** What the run is doing now; only worth showing while the job is queued, running or paused. */
    step?: { kind: 'naming' | 'batches' | 'judge_terms' | 'judge_styles' | 'notes'; runner: string; count: number | null }
  }
  errors: number
  error: string | null
}

// Term audit: names the translated lines render more than one way
export type AuditStatus = ProposalStatus | 'declined'
export type AuditDecision = 'consistent' | 'majority' | 'no_majority' | 'not_found' | 'not_term'
export interface AuditGroup { spelling: string; spellings: string[]; count: number; line_ids: number[] }
export interface AuditPayload {
  english: string
  category: GlossaryCategory
  entry_note: string
  kind: GlossaryKind
  suggested: string
  decision: AuditDecision
  groups: AuditGroup[]
  not_found: number[]
  /** The other groups' spellings when each only clips the main one; such a term waits for the owner. */
  short_forms?: string[]
  term_lines: number
  sample_line_ids: number[]
  forms?: string[]
  accepted_by?: 'audit' | 'judge'
  rolled_back?: boolean
  judged?: GlossaryPayload['judged']
  live?: LiveGlossary
}
export interface AuditProposal {
  id: number
  kind: 'audit'
  key: string
  status: AuditStatus
  note: string | null
  payload: AuditPayload
  created_at: string
  decided_at: string | null
}
export type AuditSummary = Record<'checked' | 'accepted' | 'judged' | 'declined' | 'waiting' | 'sent_back', number>
export interface AuditJob extends Omit<PrepareJob, 'summary'> {
  summary: PrepareJob['summary'] & { audit?: AuditSummary }
}
export interface AuditOut {
  job: AuditJob | null
  counts: { waiting: number; accepted: number; declined: number; rejected: number }
  items: AuditProposal[]
}

export type ReferenceCounts = Record<'glossary' | 'characters' | 'style_guide' | 'audit', number>

export interface ReferenceInUse {
  glossary: number
  characters: number
  auto_named: number
  style_guide_chars: number
  style_guide_max: number
  routes: number
  route_scripts: number
}

export interface ReferenceState {
  job: PrepareJob | null
  audit_job: AuditJob | null
  tabs: ReferenceCounts
  in_use: ReferenceInUse
  accept_all: number
  reject_all: number
  declined: number
}

// What the Reference page shows beside what waits (GET /reference/home)
export interface AddedRow { id: number; page: 'glossary' | 'characters' | 'style-guide'; item: string | null; japanese: string; english: string; why: string }
export interface AddedGroup { job_id: number; kind: 'prepare' | 'audit'; started_at: string; rows: AddedRow[] }
export interface MissingRow { id: number; name: string; lacks: ('gender' | 'style')[] }
export interface ReferenceHomeData { added: AddedGroup[]; missing: MissingRow[] }

export interface ProposalsOut {
  job: PrepareJob | null
  counts: Record<ProposalStatus, number>
  pending_by_kind: Record<ProposalKind, number>
  /** Proposals the judge doubted; they wait on the Flagged tab, apart from the pending ones. */
  flagged_by_kind: Record<ProposalKind, number>
  total: number
  items: Proposal[]
}

export interface ProposalEdit {
  rules?: string[]
  english?: string
  forms?: string[]
  category?: GlossaryCategory
  entry_note?: string
  kind?: GlossaryKind
  name?: string
  style?: string
  text?: string
  family_en?: string
  note_a?: string
  note_b?: string
}


export type PromptStage = 'draft' | 'review' | 'fluency' | 'autofix' | 'escalate' | 'escalate_group' | 'rereview_check' | 'rereview_check_group' | 'judge'
export const PROMPT_STAGES: PromptStage[] = ['draft', 'review', 'fluency', 'autofix', 'escalate', 'escalate_group', 'rereview_check', 'rereview_check_group', 'judge']
export const STAGE_LABELS: Record<PromptStage, string> = {
  draft: 'Draft', review: 'Review', fluency: 'Fluency', autofix: 'Auto-fix', escalate: 'Escalate', escalate_group: 'Escalate (grouped)', rereview_check: 'Verify', rereview_check_group: 'Verify (grouped)', judge: 'Judge',
}
export interface TemplateText { system: string; user: string }
export interface PromptStageOut extends TemplateText {
  default_system: string; default_user: string; is_default: boolean; variables: string[]
}
export interface RenderOut extends TemplateText { chars: number; limit: number | null }
export interface TryCell {
  line_id: number; column: number; status: 'pending' | 'done' | 'no_answer' | 'failed' | 'cancelled'
  action: string | null; text: string | null; note: string | null; detail: string | null
  reason: string | null; tokens_in: number | null; tokens_out: number | null
}
export interface TryOut { id: string; stage: PromptStage; done: boolean; cells: TryCell[] }

// Assistant
export type AssistantMode = 'approval' | 'yolo'
export type CardState = 'pending' | 'running' | 'ran' | 'cancelled' | 'declined' | 'failed'
export interface AssistantCard {
  tool_call_id: string; tool: string; args: Record<string, unknown>; summary: string; reason: string
  ask: 'mode' | 'always' | 'locked'; notice: string | null
  diff: { japanese: string; current: string | null; proposed: string } | null
  snapshot: Record<string, unknown>; state: CardState; outcome: string | null
}
export interface PageContext { page?: string; line_id?: number; job_id?: number; file_id?: number; proposal_id?: number }
export interface AssistantMessage {
  id: number; role: 'user' | 'assistant' | 'tool' | 'card'; kind: 'text' | 'error' | 'note' | 'limit' | 'late'
  text: string | null; tool_calls: { id: string; name: string; args?: unknown; raw?: string }[] | null
  card: AssistantCard | null; context: PageContext | null; summary: string | null; ok: boolean | null
  tool: string | null; label: string | null
  /** The call a tool row answers; it is how a tool row is paired with its card. */
  tool_call_id?: string | null
  /** A tool row of a tool that changes project data. */
  writes?: boolean
  tokens_in: number | null; tokens_out: number | null; cost: number | null; model: string | null; created_at: string
}
export interface ChatState {
  messages: AssistantMessage[]; turn: { running: boolean; partial?: string | null }; card: AssistantMessage | null; mode: AssistantMode
  runner: { name: string | null; ok: boolean }; limits: { max_tool_calls: number }; last_id: number | null
}
export interface AssistantGroups {
  run_control: boolean; setup_names: boolean; line_repair: boolean; line_edit: boolean; try_prompt: boolean; spot_check: boolean
}
export interface AssistantSettings {
  runner: string | null; default_mode: AssistantMode; max_tool_calls: number; groups: AssistantGroups
}
export type AssistantSettingsOut = AssistantSettings & { runner_ok: boolean }

// The base style guide an empty project guide starts from (GET /settings/base-style-guide)
export interface BaseStyleGuideOut { text: string; default_text: string; is_default: boolean }

// Project overview (GET /projects/{slug}/overview)
export interface UsageRow { id: string; label: string; detail: string | null; kind: 'api' | 'agy' | 'codex' | null; stages: string[]; calls: number | null; tokens_in: number; tokens_out: number; cost: number | null; cost_label: 'subscription' | 'not_reported' | null }
export interface UsageTotals { runs: number; run_seconds: number; tokens_in: number; tokens_out: number; cost: number | null; cost_complete: boolean }
export interface WaitingItem { kind: 'triage' | 'reference' | 'spot_check' | 'patch'; count: number | null; reason: 'not_built' | 'stale' | null }
export interface OverviewRun { id: number; status: JobStatus; pausing: boolean; created_at: string; started_at: string | null; finished_at: string | null; lines: number; tokens_in: number | null; tokens_out: number | null }
export interface OverviewFile { id: number; path: string; lines: number; done: number; drafted: number; triage: number }
export interface OverviewData { usage: { totals: UsageTotals; rows: UsageRow[] }; waiting: WaitingItem[]; last_run: OverviewRun | null; files: OverviewFile[]; routes: StoryRoute[] }

export interface AgyUsageLimit {
  name: string
  remaining_percent: number | null // null: disabled or unreadable
  resets_at: string | null
  disabled: boolean
  description: string | null
}

export interface AgyUsageGroup {
  name: string
  limits: AgyUsageLimit[]
}

export interface AgyUsageSnapshot {
  groups: AgyUsageGroup[]
  checked_at: string | null
  stale: boolean
  error: string | null
  unset?: boolean // the CLI's path is not set: the panel leaves that CLI out
}
