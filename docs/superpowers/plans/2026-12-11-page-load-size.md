# Smaller replies for slow links Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reference on dc5fl opens in under 1.5 s over the owner's slow link, and every reply over 500 bytes is gzip-compressed.

**Architecture:** Four independent changes. The Glossary tab reads only accepted audit proposals (`GET /audit?status=accepted`); `/audit` items stop carrying `samples`; `project_out` stops returning `style_guide`; `create_app` adds Starlette's `GZipMiddleware`. No new dependency.

**Tech Stack:** FastAPI and Starlette 1.9.0 (backend, pytest); React 19 with TypeScript (frontend, vitest).

**Spec:** `docs/superpowers/specs/2026-12-11-page-load-size-design.md`

Work on a branch `perf/page-load-size` in its own worktree: other sessions commit to this checkout.

## Global Constraints

- The Live log stream (`text/event-stream`, `GET /api/projects/{slug}/jobs/{id}/stream`) is never compressed or buffered.
- No screen loses anything it shows today.
- `GZipMiddleware` uses its default `minimum_size` (500).
- `PATCH /projects/{slug}` still accepts `style_guide` and records a History version.
- Proposal kinds other than `audit` keep `samples` (Style guide additions show them in `StyleChange.tsx`).
- Backend runs from `backend/` with `.venv/bin/python -m pytest`; frontend runs from `frontend/` with `npx vitest run`, `npm run build` and `npm run lint` (only the three existing warnings).

## Review Focus

1. A Glossary entry made by an accepted audit proposal still shows "Term audit" in its History after Task 1 (the origin must come from the filtered read). Pinned in Task 1.
2. `GET /audit?status=` with an unknown or empty value returns 422, not a silently empty list. Pinned in Task 1.
3. `counts` in `GET /audit?status=accepted` are still project-wide, so the Audit tab's numbers never shrink to the filter. Pinned in Task 1.
4. A compressed SSE stream would make the Live log arrive in bursts or only at the end. Pinned in Task 4 (the stream reply has no `Content-Encoding`).
5. The Audit tab must not depend on `samples` anywhere (its example lines come from `GET /lines?ids=` in `Renderings.tsx`). Pinned in Task 2 (the full frontend suite and the build pass with the field removed from the type).

---

### Task 1: Glossary reads only accepted audit proposals

**Files:**
- Modify: `backend/app/api/setup.py` (`get_audit`, about line 400)
- Modify: `frontend/src/services/api.ts:243` (`getAudit`)
- Modify: `frontend/src/components/reference/GlossaryTab.tsx` (`useSourcesLoader`, lines 33-48; update its comment, which names the 1.5 MB read)
- Test: `backend/tests/api/test_audit_api.py`, `frontend/src/components/reference/GlossaryTab.test.tsx`

**Interfaces:**
- Produces: `GET /api/projects/{slug}/audit?status=<pending|flagged|accepted|declined|rejected>`, same body shape; `items` filtered, `counts` and `job` project-wide. `getAudit(slug: string, status?: AuditStatus): Promise<AuditOut>`.

- [ ] **Step 1: Write the failing backend tests** in `test_audit_api.py`, reusing `seed_audit` (add `import pytest`; the file has none):

```python
def test_get_audit_filters_items_by_status_and_keeps_counts_project_wide(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [("acc", "accepted", 9), ("pen", "pending", 2), ("acc2", "accepted", 1)])
    body = client.get(f"/api/projects/{project_slug}/audit", params={"status": "accepted"}).json()
    assert [i["key"] for i in body["items"]] == ["acc", "acc2"]
    assert body["counts"] == {"waiting": 1, "accepted": 2, "declined": 0, "rejected": 0}


@pytest.mark.parametrize("bad", ["", "done", "ACCEPTED"])
def test_get_audit_refuses_an_unknown_status(client, project_slug, bad):
    assert client.get(f"/api/projects/{project_slug}/audit", params={"status": bad}).status_code == 422
```

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_audit_api.py -q -k "status"`
Expected: FAIL (the filter returns all three items; the bad status returns 200).

- [ ] **Step 3: Implement** `get_audit(ctx, status: Literal["pending", "flagged", "accepted", "declined", "rejected"] | None = None)`. Compute `counts` from all audit proposals as today; pass only the filtered ones, still in `_audit_order`, to `_proposals_out`.

- [ ] **Step 4: Run the audit API tests**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_audit_api.py -q`
Expected: all pass.

- [ ] **Step 5: Write the failing frontend test** in `GlossaryTab.test.tsx`:
  - `the tab reads only accepted audit proposals`: after the first load, `expect(api.getAudit).toHaveBeenCalledWith('s', 'accepted')` (use the slug the file's other tests use) and never with one argument.
  - If no existing test already shows an entry's audit origin, add one: an entry whose accepted audit proposal (`payload.live.entry.id` equal to the entry's id) comes back from the mocked `getAudit` shows "Term audit" in its History.

- [ ] **Step 6: Run it and see it fail**

Run: `cd frontend && npx vitest run src/components/reference/GlossaryTab.test.tsx`
Expected: FAIL on the `'accepted'` argument.

- [ ] **Step 7: Implement:**
  - `getAudit` appends `?status=${status}` only when `status` is given;
  - `useSourcesLoader` calls `getAudit(slug, 'accepted')`, keeping its entry-id cache unchanged.

- [ ] **Step 8: Run the Reference tests**

Run: `cd frontend && npx vitest run src/components/reference`
Expected: all pass, including `a reload reads the audit again only when an entry appeared or went away`.

- [ ] **Step 9: Commit**

```bash
git add backend/app/api/setup.py backend/tests/api/test_audit_api.py frontend/src/services/api.ts frontend/src/components/reference/GlossaryTab.tsx frontend/src/components/reference/GlossaryTab.test.tsx
git commit -m "perf: Glossary reads only accepted audit proposals"
```

### Task 2: `/audit` items carry no samples

**Files:**
- Modify: `backend/app/api/setup.py` (`_proposals_out`, line 141; `get_audit`)
- Modify: `frontend/src/types.ts` (`AuditProposal`, about line 771), `frontend/src/components/reference/entryFixtures.ts:30`, any audit factory in `frontend/src/test/factories.ts`
- Test: `backend/tests/api/test_audit_api.py:109`, plus one style guide assertion in `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Consumes: Task 1's `get_audit` signature.
- Produces: `_proposals_out(db, project, props, *, with_samples: bool = True) -> list[dict]`. With `with_samples=False` the items have no `samples` key, and the sample-line query is not run.

- [ ] **Step 1: Write the failing tests**
  - Change the assertion at `test_audit_api.py:109` to `assert "samples" not in body["items"][0]`, keeping the other keys (`{"id", "kind", "key", "status", "note", "payload"}`).
  - In `test_setup_api.py`, add `test_a_style_guide_proposal_still_carries_samples`: seed a style guide proposal (`seed_style_guide` from `tests.prepare_helpers`), read `GET /api/projects/{slug}/proposals?kind=style_guide`, and assert its item has a `samples` key.

- [ ] **Step 2: Run them**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_audit_api.py tests/api/test_setup_api.py -q -k "samples or every_status"`
Expected: the audit test fails; the style guide test passes, guarding the next step.

- [ ] **Step 3: Implement** the `with_samples` flag in `_proposals_out` and call it with `with_samples=False` from `get_audit` only.

- [ ] **Step 4: Run the backend API tests**

Run: `cd backend && .venv/bin/python -m pytest tests/api -q -n auto`
Expected: all pass.

- [ ] **Step 5: Remove `samples`** from `AuditProposal` in `types.ts` and from audit fixtures. Let the build show every place that still sets it.

- [ ] **Step 6: Run the frontend checks**

Run: `cd frontend && npm run build && npx vitest run && npm run lint`
Expected: build clean; tests pass; lint shows only the three existing warnings.

- [ ] **Step 7: Commit**

```bash
git add -A backend/app/api/setup.py backend/tests/api frontend/src
git commit -m "perf: audit proposals drop their unused sample lines"
```

### Task 3: projects carry no style guide

**Files:**
- Modify: `backend/app/api/projects.py:57` (`_HIDDEN_COLUMNS`)
- Modify: `frontend/src/types.ts:39` (`ProjectOut.style_guide`; keep the optional `style_guide` on the patch type at line 74), `frontend/src/test/factories.ts:48`, `frontend/src/pages/SettingsPage.test.tsx:23,50`
- Test: `backend/tests/api/test_projects_api.py:216-223`

**Interfaces:**
- Produces: `project_out` without `style_guide`, for `GET /projects`, `GET /projects/{slug}` and the PATCH reply.

- [ ] **Step 1: Write the failing tests** in `test_projects_api.py`:
  - In `test_patch_project_settings`, drop `out["style_guide"]` from the tuple and assert `"style_guide" not in out`.
  - Add `test_no_project_read_returns_the_style_guide`: after a PATCH with `{"style_guide": "Keep honorifics."}`, `"style_guide"` is in neither `client.get("/api/projects")` items nor `client.get(f"/api/projects/{project_slug}")`.
  - In the same new test, read `GET /api/projects/{project_slug}/style-guide/history` and assert its `style_guide == "Keep honorifics."`. This shows the PATCH still saved.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_projects_api.py -q -k "style_guide or patch_project_settings"`
Expected: FAIL (`style_guide` is present).

- [ ] **Step 3: Implement:** add `"style_guide"` to `_HIDDEN_COLUMNS`.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q -n auto`
Expected: all pass except the known failures in `AGENTS.md`: the nine Siglus ones, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and timing flakes that pass alone. Any other test that read `style_guide` from a project reply is updated to read the model or `/style-guide/history`.

- [ ] **Step 5: Remove `style_guide` from `ProjectOut`** and from the factories and test mocks that set it.

- [ ] **Step 6: Run the frontend checks**

Run: `cd frontend && npm run build && npx vitest run && npm run lint`
Expected: build clean; tests pass; lint shows only the three existing warnings.

- [ ] **Step 7: Commit**

```bash
git add -A backend/app/api/projects.py backend/tests frontend/src
git commit -m "perf: project replies drop the style guide no screen reads"
```

### Task 4: gzip on the server

**Files:**
- Modify: `backend/app/main_app.py` (`create_app`, after `app.add_middleware(ProjectRequests)`, line 44)
- Test: create `backend/tests/api/test_compression.py`

**Interfaces:**
- Produces: every reply over 500 bytes is gzip-encoded when the request accepts gzip, except `text/event-stream`.

- [ ] **Step 1: Write the failing tests** in `test_compression.py`, sending `headers={"Accept-Encoding": "gzip"}`:
  - `test_a_large_json_reply_is_gzipped`: seed enough audit proposals (reuse `seed_audit` from `test_audit_api`) or lines that `GET /api/projects/{slug}/audit` exceeds 500 bytes; assert `r.headers["content-encoding"] == "gzip"` and that `r.json()` still parses.
  - `test_a_small_reply_is_not_gzipped`: `GET /api/projects/{slug}/audit` with no proposals has no `content-encoding` header.
  - `test_the_job_stream_is_not_gzipped`: start a pipeline run with `FakeRunner`, as `test_jobs_api.stream` does. Open `client.stream("GET", f".../jobs/{jid}/stream", headers=...)` and assert `"content-encoding" not in r.headers`, `r.headers["content-type"].startswith("text/event-stream")`, and that a `data:` line arrives.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_compression.py -q`
Expected: the first test fails; the other two pass.

- [ ] **Step 3: Implement:** `app.add_middleware(GZipMiddleware)` from `starlette.middleware.gzip`. Add it last so it is outermost.

- [ ] **Step 4: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q -n auto`
Expected: as in Task 3 Step 4.

- [ ] **Step 5: Check the frontend end to end**

Run: `cd frontend && npm run e2e`
Expected: the same result as on `main`; the known narrow-log failure is the only one allowed.

- [ ] **Step 6: Commit**

```bash
git add backend/app/main_app.py backend/tests/api/test_compression.py
git commit -m "perf: gzip replies over 500 bytes, never the job stream"
```

### After the tasks

- Update `AGENTS.md` "Where the plan stands" with a short entry naming the branch and the four commits, test counts, and the field check from the spec ("Field check after deploy").
- Merge to local `main` only with the owner's OK. Do not push.
