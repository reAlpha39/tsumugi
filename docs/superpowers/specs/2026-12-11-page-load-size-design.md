# Smaller replies for slow links (design)

Date: 2026-12-11. Size: a small change, four independent parts, each its own commit with a test.

## Why

The owner reaches the server over a slow link (`100.68.189.101`, about 150 to 550 KB/s) and dc5fl looks slow. Measured on the live server on 2026-12-11, dc5fl idle, read-only:

- Reference opens blank for 4.3 s and 12.6 s (two tries). The Glossary tab, its default tab, waits for `GET /audit` (1.85 MB, 846 proposals) before it shows anything; its other five reads land in 0.5 to 0.8 s. The tab needs the audit only to find which entries an accepted audit proposal made (`glossaryRows.ts` `originOf`).
- `/audit` is 59% `samples` (1,091 KB). No screen reads an audit proposal's samples (the Audit detail reads lines through `GET /lines?ids=`), and the assistant does not read `/audit`.
- `GET /projects` is 182 KB for 40 projects, 121 KB of it `style_guide`. No screen reads `ProjectOut.style_guide` (Style guide reads `GET /style-guide/history`). The polled `GET /projects/{slug}` is 9.7 KB on dc5fl, mostly the guide.
- Nothing is compressed. gzip would make `/audit` 546 KB, `/projects` 17 KB, the Triage queue 18 KB (from 112), a Scripts page of lines 17 KB (from 99), and the JS bundle 221 KB (from 777).
- React is not the cost: no long task over 50 ms on any page, in the dev or the production build, and nothing polls while no run is going.

## Goals

- Reference on dc5fl over this link shows its list in under 1.5 s.
- Every JSON reply and static file over 500 bytes is compressed.
- No screen loses anything it shows today.

Non-goals: pagination (the slow lists are hundreds of rows; the bytes come from heavy fields, and the Reference tabs search, filter and count in the browser); a client cache such as TanStack Query; ETags on polled reads; the slow `/overview` server time (0.8 to 1.0 s before the first byte), left for later.

Anti-goal: the Live log stream (`text/event-stream`) must not be held back or buffered by compression.

## Approaches

For the Glossary wait:

1. **Read only accepted audit proposals (picked).** `GET /audit?status=accepted` returns the same item shape, filtered on the server. The tab's `originOf` already uses only accepted ones, so nothing else changes. On dc5fl that is a few dozen rows instead of 846.
2. Send each entry's origin with `GET /glossary`. This is cleaner, but it moves `originOf` and the live-state reading into the glossary route: more code for the same result.
3. Show the list first and fill in origins after the audit lands. The 1.85 MB download stays, and the History pills change under the reader.

For the heavy fields: a slim list plus detail on demand, rather than pagination. Here that only means dropping fields no screen reads.

## Design

**Part 1: Glossary reads only accepted audit proposals.** `GET /audit` takes an optional `status` (one value; 422 for an unknown status). `counts` and `job` stay project-wide, as today. `GlossaryTab`'s `useSourcesLoader` calls `getAudit(slug, 'accepted')` and keeps its existing cache, which re-reads only when an entry appears or goes away. The Audit tab is unchanged.

**Part 2: `/audit` items carry no samples.** `get_audit` builds its items without sample lines, so the sample-line query is skipped too. The field is dropped from audit items and from the `AuditProposal` type. Other proposal kinds keep `samples` (Style guide additions show them in `StyleChange`).

**Part 3: projects carry no style guide.** `project_out` drops `style_guide`, for `GET /projects`, `GET /projects/{slug}` and the PATCH reply. `PATCH` still accepts `style_guide`. The field is dropped from `ProjectOut` in `types.ts`.

**Part 4: compression.** `create_app` adds Starlette's `GZipMiddleware` (default `minimum_size` 500) outermost, so it covers the API and the built frontend. Starlette 1.9.0, as installed, leaves `text/event-stream` uncompressed by default. A test pins that, so a Starlette upgrade that changes it fails.

## Tests

- Part 1: `?status=accepted` returns only accepted items with project-wide `counts`; a bad status is a 422; the Glossary tab test asserts the call carries `accepted` and an entry's origin still shows.
- Part 2: an audit item has no `samples` key; a style guide proposal still has one.
- Part 3: no `style_guide` in the project list, the one-project read or the PATCH reply; a PATCH with `style_guide` still saves and records a History version.
- Part 4: a JSON reply over 500 bytes with `Accept-Encoding: gzip` comes back `Content-Encoding: gzip`; a small one does not; a job's event stream does not.

## Field check after deploy

On dc5fl over the owner's link, read-only, repeat the 2026-12-11 measurements:
- Reference shows its list in under 1.5 s, and no request to `/audit` without `status` is made from Glossary;
- `/projects`, `/audit` and the JS bundle arrive gzip-encoded, at about the sizes above;
- during a pipeline run, the Live log shows events as they happen.

## Left to the builder

- Check that the tests, e2e seed and `test/factories.ts` drop `style_guide` from `ProjectOut` and `samples` from audit fixtures.
- Pick where the status filter lives: in the query or after `_audit_order`. Either is fine.
