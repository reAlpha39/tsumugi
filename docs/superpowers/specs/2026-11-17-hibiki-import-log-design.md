# Hibiki Import Log on New Project and Re-import

**Date:** 2026-11-17
**Status:** draft

## Intent and why

When importing a `hibiki` project on New Project (`NewProjectFlow`) or `Settings > Game` (`ReimportSection`), `ImportPanel` calls `POST /api/projects/{slug}/import` synchronously and shows only an `Importing` button followed by `ImportResult` or a single-line error. Unlike `GetScriptsPanel` (`bgi`, `yuris`, `artemis`, `siglus`, `advhd`, `kirikiri`), there is no `Live log` (`ActivityLog`) showing what the importer checked or where an error occurred.

## Approaches considered

1. **Synchronous import log returned by `/import` and shown in `ImportPanel` (chosen):** record structured `EventOut`-shaped events during `hibiki` import (`bride.exe` found, key recovery method + byte length, `init.txt` archives, patch slot, scripts parsed/skipped, and the failing step on `409`/`422`/`424`), return them as `events` on both `200` and error JSON bodies, and render `<ActivityLog />` inside `ImportPanel` whenever `events.length > 0`.
   - *Trades off:* events appear once `/import` completes (~0.2s for Hibiki) rather than streaming mid-flight, in exchange for zero new threads, job rows, or SSE plumbing, while working on both New Project and Re-import.
2. **Background `Job` + SSE stream (`openJobStream`):** run `hibiki` import in a daemon thread with `Job`/`JobEvent`. True streaming and job-history persistence, but requires new job lifecycle/routing and changes `ImportPanel` / `NewProjectFlow` / `GamePage` away from the synchronous `/import` contract.

## Design

- **Backend:**
  - Add an optional `events: list[dict]` field (default empty) to `ImportResult` (`app/engines/base.py`), populated by `HibikiAdapter.import_scripts` (using a small local event helper) with `stage="import"`, `kind` (`"info" | "guard" | "failed"`), `decision` (`True` for key/slot/summary decisions), `message`, and `data`.
  - When `HibikiAdapter.import_scripts` raises `ImportFailed` (or hits `ParseError` / `HibikiFormatError` / no `.ks` scripts), attach the accumulated events (ending with a `kind="failed"` event) to the raised `ImportFailed` (or pass through `import_error_body` in `app/api/projects.py`) so `409`/`422` error responses carry `events` alongside `detail`/`reason`.
  - Include `"events": result.events` in `POST /api/projects/{slug}/import`'s 200 JSON only when non-empty (preserving exact response shape for Kirikiri and existing tests).
- **Frontend:**
  - Add `events?: EventOut[]` to `ImportSummary` (`frontend/src/types.ts`).
  - Update `ImportPanel.tsx` to store `events` from both resolved `importProject` responses and `ApiError.body.events` on failure, and render `<ActivityLog events={events} view={view} onViewChange={setView} slug={slug} />` inside a bordered `h-96` container (matching `ExtractJob` in `GetScriptsPanel.tsx`) whenever `events.length > 0`.

## Non-goals

- Turning `hibiki` into a `GetScriptsPanel` / `extractsByJob` extraction job.
- Changing Kirikiri's synchronous `ImportPanel` behavior or `POST /import` response shape when `events` is empty.
