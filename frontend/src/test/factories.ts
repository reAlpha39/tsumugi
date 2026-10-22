import type { EventOut, JobOut, Progress, ProjectOut } from '../types'

export function project(progress: Partial<Progress> = {}): ProjectOut {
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
    style_guide: '',
    stage_runners: {},
    needs_unencrypted_dll: false,
    installed_dll: false,
    installed_patch_name: null,
    created_at: '2026-10-22T00:00:00Z',
    updated_at: '2026-10-22T00:00:00Z',
    progress: { total: 0, translated: 0, accepted: 0, approved: 0, needs_you: 0, errors: 0, warnings: 0, ...progress },
    last_run: null,
  }
}

export function job(overrides: Partial<JobOut> = {}): JobOut {
  return {
    id: 1,
    stage: 'draft',
    status: 'running',
    chunks_done: 0,
    chunks_total: 1,
    created_at: '2026-10-22T00:00:00Z',
    started_at: null,
    finished_at: null,
    log: [],
    summary: {},
    stats: { lines_processed: 0, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null },
    files: [],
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
