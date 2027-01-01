import type {
  AuditProposal,
  CharacterProposal,
  ContextProposal,
  ErrorLine,
  EventOut,
  GlossaryProposal,
  HistoryEntry,
  JobOut,
  LineDetail,
  LineOut,
  NeedsCounts,
  NeedsGroup,
  OverviewData,
  PatchBuild,
  PatchInstall,
  PatchShips,
  PrepareJob,
  Progress,
  ProjectOut,
  Proposal,
  ProposalKind,
  ProposalsOut,
  ProposalStatus,
  Readiness,
  ReferenceState,
  ReferenceHomeData,
  RunListItem,
  SpotCheck,
  SpotCounts,
  SpotItem,
  SpotVerdict,
  StyleGuideProposal,
} from '../types'

export function project(
  progress: Partial<Progress> = {},
  overrides: Partial<ProjectOut> = {},
): ProjectOut {
  return {
    id: 's',
    title: 'Sample',
    developer: null,
    vndb_id: null,
    cover_path: null,
    engine: 'kirikiri',
    game_path: 'C:/games/sample',
    game_exe: null,
    extracted_dir: null,
    source_lang: 'ja',
    target_lang: 'en',
    chars_per_line: 60,
    lines_per_box: 3,
    parser_config: {},
    reads_ks: true,
    stage_runners: {},
    fluency_guard_standalone_honorifics: true,
    check_rereview_restores: true,
    escalate_group_size: 5,
    quota_action: 'ask',
    quota_max_wait_min: 60,
    route_review: false,
    route_explicit: false,
    routes: [],
    needs_unencrypted_dll: false,
    install_method: 'version_dll',
    installed_dll: false,
    installed_patch_name: null,
    created_at: '2026-10-22T00:00:00Z',
    updated_at: '2026-10-22T00:00:00Z',
    progress: { total: 0, translated: 0, accepted: 0, reviewed: 0, approved: 0, needs_you: 0, errors: 0, warnings: 0, ...progress },
    last_run: null,
    pending_proposals: 0,
    last_qc_recheck: null,
    ...overrides,
  }
}

export function job(overrides: Partial<JobOut> = {}): JobOut {
  return {
    id: 1,
    kind: 'pipeline',
    stage: 'draft',
    status: 'running',
    pausing: false,
    chunks_done: 0,
    chunks_total: 1,
    created_at: '2026-10-22T00:00:00Z',
    started_at: null,
    finished_at: null,
    log: [],
    summary: {},
    stats: { lines_processed: 0, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
    files: [],
    runner: {},
    stages: [],
    quota: null,
    ...overrides,
  }
}

export function runItem(overrides: Partial<RunListItem> = {}): RunListItem {
  return {
    id: 1,
    kind: 'pipeline',
    stage: 'draft',
    status: 'done',
    pausing: false,
    created_at: '2026-10-22T00:00:00Z',
    started_at: '2026-10-22T00:00:01Z',
    finished_at: '2026-10-22T00:00:26Z',
    runner: 'agy-gemini',
    files: 1,
    lines: 16,
    failed_chunks: 0,
    accepted: 16,
    ...overrides,
  }
}

export function ev(overrides: Partial<EventOut> = {}): EventOut {
  return {
    id: 1,
    created_at: '2026-10-22T00:00:00Z',
    stage: 'draft',
    kind: 'info',
    decision: false,
    message: 'm',
    line_ids: [],
    data: {},
    ...overrides,
  }
}

export function line(id: number, overrides: Partial<LineOut> = {}): LineOut {
  return {
    id,
    character_id: null,
    file_id: 1,
    file_path: 'scenario/first.ks',
    ordinal: id,
    line_type: 'narration',
    speaker_raw: null,
    speaker_en: null,
    last_stage: null,
    source: `原文${id}`,
    translation: null,
    status: 'drafted',
    qc_status: 'clean',
    qc_issues: [],
    flags: [],
    note: null,
    reasons: [],
    preview: { lines: [], fits: true, chars_per_line: 60, lines_per_box: 3, longest_row: 0 },
    ...overrides,
  }
}

export function detail(id: number, overrides: Partial<LineDetail> = {}): LineDetail {
  return { line: line(id), before: [], after: [], reasons: [], position: 0, ...overrides }
}

export function needsCounts(total: number, groups: NeedsGroup[] = []): NeedsCounts {
  return { total, groups, terms: [] }
}

let historyCounter = 1

export function historyEntry(overrides: Partial<HistoryEntry> = {}): HistoryEntry {
  return {
    id: String(historyCounter++),
    stage: 'draft',
    author: 'agy-gemini',
    action: 'translated',
    note: null,
    text: 'Initial draft',
    created_at: '2026-10-25T01:00:00Z',
    ...overrides,
  }
}

export function spotItem(
  id: number,
  verdict: SpotVerdict | null = null,
  overrides: Partial<SpotItem> = {},
): SpotItem {
  return {
    verdict,
    reason: null,
    line: line(id, { status: 'accepted', translation: 'Hi' }),
    ...overrides,
  }
}

export function spotCheck(items: SpotItem[], pool = items.length): SpotCheck {
  const counts: SpotCounts = {
    good: items.filter((i) => i.verdict === 'good').length,
    back: items.filter((i) => i.verdict === 'back').length,
    to_check: items.filter((i) => i.verdict === null).length,
  }
  return {
    pool,
    sample: {
      id: 1,
      created_at: '2026-10-26T00:00:00Z',
      counts,
      items,
    },
  }
}

export function proposal(id: number, overrides: Partial<GlossaryProposal> = {}): GlossaryProposal {
  return {
    id,
    kind: 'glossary',
    key: `秤事${id}`,
    status: 'pending',
    note: null,
    payload: {
      english: 'Hakarigoto',
      category: 'concept',
      entry_note: '',
      kind: 'fixed',
      marker: '',
      evidence: { form_lines: 1, term_lines: 1 },
      sample_line_ids: [id],
    },
    samples: [
      {
        line_id: id,
        file_path: 'scenario/first.ks',
        ordinal: id,
        source: `秤事${id}`,
        translation: null,
      },
    ],
    ...overrides,
  }
}

export function auditProposal(id: number, overrides: Partial<AuditProposal> = {}): AuditProposal {
  return {
    id,
    kind: 'audit',
    key: `羽休山${id}`,
    status: 'pending',
    note: null,
    payload: {
      english: 'Haneyasumi',
      category: 'location',
      entry_note: '',
      kind: 'fixed',
      suggested: 'Haneyasumi',
      decision: 'no_majority',
      groups: [
        { spelling: 'Haneyasumi', spellings: ['Haneyasumi'], count: 2, line_ids: [1, 2] },
        { spelling: 'Hayasume', spellings: ['Hayasume'], count: 2, line_ids: [3, 4] },
      ],
      not_found: [],
      term_lines: 4,
      sample_line_ids: [1, 3],
    },
    samples: [],
    ...overrides,
  }
}

export function characterProposal(
  id: number,
  overrides: Partial<CharacterProposal> = {},
): CharacterProposal {
  return {
    id,
    kind: 'character',
    key: `愛乃亜${id}`,
    status: 'pending',
    note: null,
    payload: {
      name: 'Menoa',
      is_new: false,
      style: 'Brisk and teasing.',
      held: {
        name_en: 'Menoa',
        gender: 'female',
        notes: '',
      },
      line_count: 48,
      sample_line_ids: [id],
    },
    samples: [
      {
        line_id: id,
        file_path: 'scenario/first.ks',
        ordinal: id,
        source: `愛乃亜${id}`,
        translation: null,
      },
    ],
    ...overrides,
  }
}

export function contextProposal(id: number, overrides: Partial<ContextProposal> = {}): ContextProposal {
  return {
    id,
    kind: 'context',
    key: 'context',
    status: 'pending',
    note: null,
    payload: { text: 'A school romance set in a seaside town.', replaces: 'A romance game.', sample_line_ids: [] },
    created_at: '2026-12-15T00:00:00Z',
    decided_at: null,
    ...overrides,
  }
}

export function styleGuideProposal(
  id: number,
  overrides: Partial<StyleGuideProposal> = {},
): StyleGuideProposal {
  return {
    id,
    kind: 'style_guide',
    key: 'style_guide',
    status: 'pending',
    note: null,
    payload: {
      text: 'Guide B',
      based_on: 'Guide A',
      sample_line_ids: [],
    },
    samples: [],
    ...overrides,
  }
}

export function prepareJob(overrides: Partial<PrepareJob> = {}): PrepareJob {
  return {
    id: 1,
    status: 'done',
    chunks_done: 1,
    chunks_total: 1,
    started_at: '2026-10-26T00:00:00Z',
    finished_at: '2026-10-26T00:00:05Z',
    summary: { candidates: 1, asked: 1, proposed: 1, declined: 0 },
    errors: 0,
    error: null,
    ...overrides,
  }
}

export function proposalsOut(
  items: Proposal[],
  overrides: Partial<ProposalsOut> = {},
): ProposalsOut {
  const counts: Record<ProposalStatus, number> = {
    pending: items.filter((p) => p.status === 'pending').length,
    flagged: items.filter((p) => p.status === 'flagged').length,
    accepted: items.filter((p) => p.status === 'accepted').length,
    rejected: items.filter((p) => p.status === 'rejected').length,
  }
  const pending_by_kind: Record<ProposalKind, number> = {
    glossary: items.filter((p) => p.kind === 'glossary' && p.status === 'pending').length,
    character: items.filter((p) => p.kind === 'character' && p.status === 'pending').length,
    style_guide: items.filter((p) => p.kind === 'style_guide' && p.status === 'pending').length,
  }
  const flagged_by_kind: Record<ProposalKind, number> = {
    glossary: items.filter((p) => p.kind === 'glossary' && p.status === 'flagged').length,
    character: items.filter((p) => p.kind === 'character' && p.status === 'flagged').length,
    style_guide: items.filter((p) => p.kind === 'style_guide' && p.status === 'flagged').length,
  }
  return {
    job: null,
    counts,
    pending_by_kind,
    flagged_by_kind,
    total: items.length,
    items,
    ...overrides,
  }
}

export function referenceState(over: Partial<ReferenceState> = {}): ReferenceState {
  return {
    job: null,
    audit_job: null,
    tabs: { glossary: 0, characters: 0, style_guide: 0, audit: 0 },
    in_use: { glossary: 0, characters: 0, auto_named: 0, style_guide_chars: 0, style_guide_max: 0, routes: 0, route_scripts: 0 },
    accept_all: 0,
    reject_all: 0,
    declined: 0,
    ...over,
  }
}

export function referenceHome(over: Partial<ReferenceHomeData> = {}): ReferenceHomeData {
  return { added: [], missing: [], ...over }
}

export function overview(over: Partial<OverviewData> = {}): OverviewData {
  return {
    usage: { totals: { runs: 0, run_seconds: 0, tokens_in: 0, tokens_out: 0, cost: null, cost_complete: true }, rows: [] },
    waiting: [],
    last_run: null,
    files: [],
    routes: [],
    ...over,
  }
}

export function readiness(
  over: {
    errors?: number
    error_lines?: ErrorLine[]
    ships?: Partial<PatchShips>
    build?: Partial<PatchBuild>
    install?: Partial<PatchInstall>
  } = {},
): Readiness {
  const errors = over.errors ?? 0
  return {
    total: 7,
    translated: 6,
    accepted: 4,
    reviewed: 1,
    approved: 1,
    needs_you: 0,
    errors,
    warnings: 0,
    error_lines: over.error_lines ?? [],
    ships: { english: 6 - errors, accepted: 4 - errors, approved: 1, edited: 1, triage: 0, drafted: 0, errors, untranslated: 1, ...over.ships },
    build: {
      state: 'current',
      installable: true,
      built_at: '2026-12-23T14:40:00Z',
      changed_lines: 0,
      file: 'C:/ws/s/build/patch.xp3',
      errors_left_out: 0,
      font_lowered: null,
      ...over.build,
    },
    install: { state: 'none', name: null, removable: false, folder: 'C:/games/sample', exe: 'game.exe', ...over.install },
  }
}
