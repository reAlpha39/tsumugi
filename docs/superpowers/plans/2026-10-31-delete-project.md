# Delete Project Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task by task.

**Goal:** Delete a project's workspace after explicit confirmation while preserving the game and installed patch.

**Architecture:** A host-action endpoint coordinates with project operations, checks active work and removes only the workspace; the Projects page provides a confirmation and reports failures. Reuse existing project, security and dialog patterns.

**Tech Stack:** FastAPI, SQLAlchemy, Python, React, TypeScript, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-10-31-delete-project-design.md`

## Global Constraints

- Never modify game or extracted folders or the installed patch.
- Refuse deletion while a job, resource-owning worker, or unfinished dump remains.
- Protect against links, concurrent operations, and duplicate UI requests.

## Review Focus

- A cancelled extraction still cleaning up must prevent deletion.
- A project operation that resolved its context before deletion must not recreate the workspace.
- Linked workspace entries must never remove external files.
- A filesystem error must be visible rather than reported as success.
- Recreating a project with the same slug must use a fresh database connection.

### Task 1: Deletion endpoint and coordination

**Files:** `backend/app/api/projects.py`, `backend/app/projects.py`, `backend/app/db/session.py`, related job coordination and `backend/tests/api/test_projects.py`.

**Interfaces:** `DELETE /api/projects/{slug}` returns 204 on success and uses `require_host_action`.

- [x] Write focused tests for deletion, preserving external files and links, permission, active jobs, unfinished dump, resource-owning workers, filesystem failure, concurrent starts, and recreating a slug.
- [x] Run the tests and verify they fail for the missing endpoint.
- [x] Implement coordination and safe deletion, closing and evicting database connections before removing the workspace.
- [x] Run the focused backend tests and security route tests.

### Task 2: Projects page confirmation

**Files:** `frontend/src/services/api.ts`, `frontend/src/pages/ProjectsPage.tsx`, `frontend/src/pages/ProjectsPage.test.tsx`.

**Interfaces:** `deleteProject(slug: string): Promise<void>` calls the endpoint; the page removes only a successfully deleted project.

- [x] Write tests for cancel, confirmation copy, successful deletion, errors, duplicate prevention and host-action access.
- [x] Run tests and verify they fail before implementation.
- [x] Add the action and accessible confirmation using existing UI conventions.
- [x] Run focused frontend tests and build.

### Task 3: Integration

**Files:** `AGENTS.md` (handoff, preserving existing changes).

- [x] Run relevant backend and frontend checks, inspect the diff, and update the handoff with the feature and verification results.
