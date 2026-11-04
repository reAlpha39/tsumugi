# Base style guide for Reference runs

**Design Specification**
**Date:** 2026-11-04
**Status:** Approved by the owner in chat, 2026-11-04 (flow: "when empty, generate the guide from the base, then use that guide to generate the others automatically without any input from user"; base guide app-wide, edited in Settings).
**Extends:** the prepare spec (v1 spec section 2.2; `app/translation/prepare.py`, `prepare_style.py`) and the Reference fallback spec (`2026-11-04-reference-fallback-design.md`). Everything not mentioned here stays as those say.

---

## 1. Intent

A new project starts with an empty style guide. Today a Reference run asks the runner to "write a full draft" from scratch, as a pending proposal, while the glossary and character batches of the same run see no guide at all. When the project already has a guide, every run asks the runner to extend it, which proposes noise and can undo the owner's rules.

This part gives the app one base style guide (rules that hold for any Japanese visual novel), builds a project's first guide from it, accepts it without asking, and uses it for the rest of that same run.

### 1.1 Goals

1. One app-wide base guide, shipped as a default and editable in Settings.
2. On a project with an empty guide, the Reference run writes the guide from the base first, accepts it, then runs the glossary and character batches with it. No owner input.
3. On a project with a guide, the Reference run does not ask about the guide at all.

### 1.2 Non-goals

- A base guide per project.
- Speaker naming (`POST /name-speakers`, the naming step of `run_pipeline`) using the base guide.
- Changing guides that already exist, or the pending style proposals older runs left (they stay acceptable and rejectable as now).
- Changing the character or glossary prompt text.

## 2. Behaviour

### 2.1 The base guide

- The shipped default is `backend/app/translation/base_style_guide.md`. Its first line is a Context placeholder: `Context: <One or two sentences for this game ...>`.
- `Settings.base_style_guide: str | None` in `settings.json`, default `None`. `None` means the shipped default. The text actually used is `base_style_guide_text(settings)`.
- `GET /api/settings/base-style-guide` answers `{text, default_text, is_default}`. `PUT /api/settings/base-style-guide` takes `{text: str | null}`; `null`, or a text equal to the default, stores `None` (Restore default). A text that is empty after trimming, or longer than `BASE_GUIDE_CUT` (6,500 characters, which leaves room for a game's additions under `STYLE_GUIDE_CUT`, 8,000), answers 422. Same session gate as the other `/api/settings` routes; not host-only.

### 2.2 Reference run, guide empty

1. `start_prepare` reads the base text at start and hands it to the run (like the fallback runner).
2. Phase 1: the style batch runs alone, before any other batch. Its request carries the base guide (`The style guide is empty. Base style guide:` then the text); the system prompt asks the runner to replace the Context placeholder with one or two sentences about this game from the samples, keep every base rule, and add only what this game needs.
3. A usable reply is stored as a style guide proposal and accepted at once through `proposals.accept` (so `Project.style_guide` is written and the proposal is `accepted`; the Reference page shows it with the existing Rollback). The log records an info event: the guide was written from the base guide and accepted, and can be rolled back on Reference.
4. Unusable replies: `-`, a placeholder (`is_placeholder`), a text over `STYLE_GUIDE_CUT`, or a text that still holds the Context placeholder mark (`<One or two sentences`). These, and a batch that fails after its retry and the fallback, write nothing; the guide stays empty and the log says why (a warning).
5. Phase 2: the glossary and character batches run as today (in parallel up to `max_concurrency`). Their prompts carry the accepted guide, or the base text when phase 1 wrote nothing. The base text is never stored as the guide by this fallback.
6. Stop during phase 1 ends the job as cancelled; phase 2 does not start. The `FAILED_LIMIT` count of batches failing in a row runs across both phases.

### 2.3 Reference run, guide not empty

No style batch. The `rejected_text` lookup and the "Style guide not asked: it is longer than …" log line go, as nothing asks any more.

### 2.4 Settings screen

A section "Base style guide" in the App group (`sections.ts`, `settingsRoute.tsx`), with a textarea, Save, and Restore default (disabled while the text is the default). One line of help above it: new projects start from this guide on their first Reference run; the runner fills in the text in `< >`. Paper Soft rules (AGENTS.md). Added to the `e2e/layout.spec.ts` sweep.

## 3. Field check

On the owner's box: a project with an empty guide (for example `3pairfd`): run Reference; the job log shows the accepted guide, its Context line describes that game, the base rules are intact; the glossary and character proposals of the same run follow it (family-first names, long vowels written out); Rollback on Reference empties the guide again. A project with a guide (`dc5`): Reference runs without a style batch. Settings > Base style guide: edit, Save, Restore default, at 896 and 1440 px in Light and Dark.
