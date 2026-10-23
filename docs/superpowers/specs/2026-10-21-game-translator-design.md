# Game Translator: Visual Novel Translation & Patching Studio

**Design Specification**
**Date:** 2026-10-21 (revised after review, same day)
**Status:** Draft, revised and awaiting owner approval
**Platform:** Windows 10/11 only (v1)

---

## 1. Intent

A local tool that translates Japanese visual novels into English and ships the result as a drop-in game patch. It covers the whole loop in one place: pull script text out of the game, translate, review and QC it, build a patch, and launch the game to see the text in-engine.

**Agent-centric (owner's direction).** Agents do the work and the user handles exceptions. The user rarely touches individual lines.

- **Setup:** an agent proposes the glossary, the characters' speaking styles and the style guide. The user approves them once.
- **The pipeline:** "Run pipeline" drafts, reviews, smooths, checks and fixes every line without stopping. A line that comes through clean is **accepted** automatically and ships in the patch, with no human approval.
- **Hard lines:** a line the agents can't settle is escalated to an agent with wider context. Only what that agent can't resolve lands in the user's **Needs you** queue, each line with the agent's note saying why.
- **The user's job:** approve the setup once, clear Needs you, spot-check a sample of accepted lines, and play-test in the game. The per-line grid, Re-translate and Approve remain for when the user wants them, but they are not the main path.

**Why (assumed, owner has not stated it; correct if wrong):** today this loop is stitched together from separate tools (extractor, spreadsheet, LLM chat, inserter, packer). Context such as who is speaking, what was said earlier and what terms mean gets lost between them, and LLM output silently breaks engine tags.

**Target user (assumed):** a solo translator or small fan-translation group working on one game at a time, running everything on their own Windows machine.

### 1.1 Goals

1. Import a Kirikiri game's scripts so every translatable message lands in a database with its speaker and order intact.
2. Let an agent propose the project setup (glossary, character voices, style guide) for one-time approval.
3. Run the whole pipeline unattended: draft, review, fluency, QC with auto-fix, escalation of hard lines, and auto-acceptance of clean lines. It uses configurable runners (API or `agy`) for each stage.
4. Bring only exceptions to the user, each with the agent's explanation. Keep a fast grid for spot-checks and manual edits.
5. Build a patch that loads in the real game without touching original files, then launch the game.

### 1.2 Non-goals (v1)

- Engines other than Kirikiri. The adapter interface allows more later. VNTextPatch (arcusmaximus/VNTranslationTools, MIT) supports about 20 engines and is the likely route when that happens.
- Decrypting or cracking encrypted XP3 archives. The user extracts those with GARbro or KrkrExtract and points the tool at the extracted folder.
- Strings inside `.tjs` code (system menus, config UI).
- Compiled Kirikiri Z scenarios (`.scn`, binary PSB, often compressed). v1 handles `.ks` only. A game whose scenarios exist only as `.scn` gets a clear "not supported in v1" message at import.
- An installer or packaged build. v1 runs from source (2.3).
- Image or texture translation.
- Real-time hook-based translation (LunaTranslator covers that).
- User accounts, per-user permissions or cloud sync. LAN access uses one shared access token (8).
- Automatic font replacement and proportional-font wrapping.
- macOS and Linux.

### 1.3 Anti-goals (failure even if it technically works)

- A patch that modifies or overwrites original game files, or shadows an official `patch*.xp3`.
- A runner overwriting a line a human has reviewed or approved.
- Translations lost when scripts are re-extracted.
- A patch that loads but breaks the text: words split mid-word, text overflowing the textbox, voice cues lost.
- A tool that still makes the user babysit it: stopping between stages, asking for per-line confirmation, or burying the few real problems among thousands of fine lines.
- Auto-accepted lines that can't be audited: every accepted line must have its full agent history and must be reachable through spot-check sampling.

### 1.4 Success criteria

- Untouched round trip: importing a game and exporting it with zero translations reproduces each `.ks` byte for byte, and the game runs. This holds because export changes encoding and speaker names only for translated lines (4.2).
- A translated scene plays in-game with correct voice cues, word-wrapped English and no overflow.
- A batch job interrupted mid-run resumes without losing or redoing completed chunks.
- After one "Run pipeline" over a file, every line is either accepted or in Needs you with a note explaining why. Nothing is left in an unexplained in-between state.

---

## 2. Architecture

The backend is Python with FastAPI. The frontend is React with Vite, Tailwind CSS and Lucide icons. Everything runs on the user's Windows machine (the host). The backend is reachable from other devices on the local network, behind an access token (8). In production FastAPI serves the built frontend as static files; in development the Vite dev server proxies to the backend.

### 2.1 Bundled external tools

The tools below are pinned and shipped in `tools/`, and are always invoked as subprocesses with argument lists, never through a shell.

| Tool | Source | Use |
| :--- | :--- | :--- |
| `Xp3Pack.exe` | arcusmaximus/KirikiriTools (MIT) | Build an unencrypted `.xp3` patch |
| `KirikiriDescrambler.exe` | arcusmaximus/KirikiriTools (MIT) | Descramble scrambled or compressed `.ks` scripts |
| `version.dll` (KirikiriUnencryptedArchive) | arcusmaximus/KirikiriTools (MIT) | Copied into an encrypted game's folder so it accepts the unencrypted patch |

**Risk:** KirikiriTools has been archived (read-only) since June 2023, so no upstream fixes will come. It is MIT-licensed, so it can be forked if a fix is needed.

Script parsing is our own Python code (4.2), so no external extractor is bundled. VNTextPatch is used only in M0 as a cross-check on the parser.

### 2.2 Layout

```
game-translator/
├── backend/
│   ├── app/
│   │   ├── api/                 # REST routes + SSE job events
│   │   │   ├── projects.py      # create, VNDB lookup, import, re-import
│   │   │   ├── lines.py         # windowed query, edit, approve
│   │   │   ├── glossary.py      # glossary + character CRUD
│   │   │   ├── jobs.py          # start/pause/resume/cancel, SSE progress
│   │   │   ├── prompts.py       # templates + playground dry run
│   │   │   ├── patch.py         # export, build, install, uninstall, launch
│   │   │   └── settings.py      # runners, tool paths, keyring-backed keys
│   │   ├── core/                # config, security (host/origin/token), logging
│   │   ├── db/                  # SQLAlchemy models
│   │   ├── engines/
│   │   │   ├── base.py          # EngineAdapter interface + adapter list
│   │   │   └── kirikiri/
│   │   │       ├── adapter.py
│   │   │       ├── xp3_reader.py   # unencrypted XP3 read (index + zlib)
│   │   │       ├── ks_parser.py    # .ks decode, message regions, splice
│   │   │       └── tags.py         # inline tag table, mask/unmask
│   │   ├── translation/
│   │   │   ├── runners.py       # Runner interface, ApiRunner, AgyRunner
│   │   │   ├── chunker.py       # chunks + context assembly + TM prefill
│   │   │   ├── prompt.py        # template rendering
│   │   │   └── pipeline.py      # job execution, retries, pause/resume
│   │   ├── qc/rules.py
│   │   ├── wrap.py              # word wrap shared by export and QC
│   │   └── vndb.py
│   ├── main.py
│   └── requirements.txt
├── frontend/
│   └── src/{pages,components,services,types}
├── tools/                       # pinned external tools (2.1)
└── start.bat                    # see 2.3

<workspace>/<project_slug>/      # workspace root: see 2.3
├── project.db
├── source/                      # extracted original scripts, read-only copy
└── build/                       # spliced scripts, patch
```

### 2.3 Running v1

v1 runs from a source checkout, with no installer. `start.bat` does five things:

1. installs Python and npm dependencies on first run;
2. builds the frontend if it is out of date;
3. starts the backend on `0.0.0.0:8765` (`bind_host` and port are configurable);
4. prints the local and LAN URLs, each including the access token (8);
5. opens the local URL in the browser.

The workspace root defaults to `%LOCALAPPDATA%\GameTranslator\workspace`, and can be changed in settings. The code folder itself is never written to.

---

## 3. Data Model

Each project has its own SQLite database at `<workspace>/<slug>/project.db`, accessed through SQLAlchemy. Global settings (runner configs, tool paths, Locale Emulator path) live in `%APPDATA%\GameTranslator\settings.json`. API keys are stored in Windows Credential Manager through `keyring`, and never in any database, settings file or log.

### Project

- `id`: slug (primary key). It is not the VNDB id, so two projects for the same VN can coexist.
- `title`, `developer`, `vndb_id` (nullable), `cover_path` (locally cached image).
- `engine`: `kirikiri`.
- `game_path`: absolute path to the game folder. `game_exe`: relative path of the executable to launch.
- `source_lang` (`ja`), `target_lang` (`en`).
- `chars_per_line`: integer, wrap width in half-width characters. `lines_per_box`: integer.
- `parser_config`: JSON holding the per-game parser settings (4.2).
- `style_guide`: text holding the project-wide translation rules (honorifics, name order, profanity, spelling variant and so on). It is injected into every stage's prompt as `{{style_guide}}`, so the rules live in one place.
- `stage_runners`: JSON mapping each stage to a runner name, for example `{"draft": "local", "review": "cloud"}`.
- `needs_unencrypted_dll`: boolean, set at import when the archives are encrypted.
- `installed_patch_name`, `installed_patch_sha256`: track which file in the game folder belongs to us.
- `created_at`, `updated_at`.

### ScriptFile

- `id` (primary key), `relative_path` (unique), `source_sha256`.
- There are no counters and no status column. Progress is computed with queries, so it cannot drift.

### Line (the unit of work: one message region as the parser finds it)

- `id`: integer primary key. `file_id` and `ordinal` together are unique, where `ordinal` is the message's index within its file.
- `line_type`: `dialogue` (has a speaker), `narration`, or `choice` (choice text, 4.2).
- `speaker_raw`: the speaker as written in the script, for example `セイバー` or `？？？`. `character_id`: foreign key resolved through `Character.aliases`, nullable.
- `source_raw`: the message text after the speaker is split off, with its tags inline, exactly as in the file.
- `source_hash`: SHA-1 of the whole raw region, speaker included. It doesn't depend on the tag table or the speaker settings, so changing either never orphans a line.
- `translation`: the current translation in raw form, with tags inline as original tag text. It never contains reflow tags, because wrapping adds those on export. Nullable.
- `status`, one of:

  | Status | Meaning |
  | :--- | :--- |
  | `untranslated` | no translation yet |
  | `drafted` | agents have worked on it, and the pipeline hasn't finished or the line has open issues |
  | `accepted` | the pipeline finished it cleanly; it ships, and agents may still redo it |
  | `reviewed` | a human edited it; locked |
  | `approved` | a human signed it off; locked |
  | `orphaned` | its source line disappeared on re-import |
- `qc_status`: `clean`, `warning` or `error`. `qc_issues`: JSON list of `{rule, message, severity}`. `qc_ignored`: JSON list of rule names the user has dismissed for this line.
- `flags`: JSON list of `{stage, author, note, created_at}`, left by the review stage for a human to look at (5.2). Flags are kept apart from `qc_issues`, which QC recomputes on every change. A human edit or approval clears them.
- `updated_at`.

**Masking is a view, not stored data.** `tags.py` builds the masked form whenever it is needed: for prompts, for the grid editor, and for QC. In that form, keep-class tags become `[[T0]]`, `[[T1]]`…, reflow tags and Japanese line breaks are removed, and ruby is shown as `base《reading》`. Runner replies and grid edits are unmasked against the same source before they are saved. A placeholder that doesn't exist in the source stays as literal text, and `TAG_PRESERVATION` flags it. Because nothing masked is stored, changing the tag table needs no migration.

**Lock invariant:** jobs never change `translation` on a `reviewed` or `approved` line unless the job was started with `overwrite_reviewed=true`. `accepted` lines are agent-owned, not locked: a re-run with `include_drafted` (which covers `drafted` and `accepted`) may redo them, for example after a style guide change. Single-line actions the user triggers directly (`Alt+R`, `Alt+Q`, the auto-fix button) work on any status and set it to `drafted`. The previous text stays in the line's revisions, so it can be restored.

### Revision

- `id`, `line_id`, `stage` (`draft`, `review`, `fluency`, `autofix`, `human` or `tm`), `author` (for example `api:<model>`, `agy`, `human`, `tm`), `job_id` (nullable), `text`, `created_at`. The AI's explanation for a change lives in `AiResponse`.
- Every change to `Line.translation` appends exactly one row. The diff viewer compares any two revisions.

### Character

This entity merges the old `CharacterProfile` with the glossary's character entries, so characters live in one place.

- `id`, `name_jp`, `name_en`, `aliases` (JSON: script speaker tags and nicknames), `gender`, `notes` (VNDB description), `personality_prompt` (speaking style; written by the user or an LLM, since VNDB doesn't supply it), `vndb_char_id`.
- `user_edited_fields`: a JSON list of fields the user has changed, so VNDB re-syncs never overwrite them.

### GlossaryEntry

- `id`, `source_term` (unique), `target_term`, `category` (`location`, `item`, `concept` or `other`), `notes`.

### PromptTemplate

- `id`, `stage` (`prepare`, `draft`, `review`, `fluency`, `autofix` or `escalate`), `name`, `system_prompt`, `user_prompt_template`, `is_active` (exactly one active template per stage). Defaults are seeded when a project is created. Several templates can be saved per stage, for example one tuned for a small local model and one for a cloud model.
- There is one template per LLM stage, and no orchestrator prompt: the order of work (selection, chunking, retries, resume, the lock) is plain code in `pipeline.py`.

### Job

- `id`, `stage`, `runner` (a snapshot of the runner config, without the key), `scope` (file ids and/or a line filter), `status` (`queued`, `running`, `paused`, `done`, `done_with_errors`, `failed` or `cancelled`), `chunks_done`, `chunks_total`, `log` (JSON list of errors), timestamps.
- `options`: `include_drafted`, `include_warnings`, `overwrite_reviewed` (see 5.2).
- Pause and stop:
  - **Pause** sets `paused`. Workers finish their current chunk, then wait. **Resume** sets `running` again.
  - **Stop** sets `cancelled`. Workers finish their current chunk, then exit, and Run pipeline skips acceptance.
  - In both cases finished lines keep their results, and a later run picks up the rest through `AiResponse`.

### JobEvent

The activity log behind the Run screen.

- Fields:
  - `id`, `job_id`, `created_at`, `stage`;
  - `kind`: `chunk_sent`, `context`, `reply`, `kept`, `rewrote`, `flagged`, `settled`, `guard`, `qc`, `autofix_queued`, `fixed`, `retry`, `failed` or `info`;
  - `decision`: boolean, true for the kinds the Decisions view shows: `rewrote`, `flagged`, `settled`, `guard`, `fixed`, `failed`;
  - `line_ids` (JSON);
  - `message`: one plain sentence, as shown in the log;
  - `data` (JSON): for example the model, the chunk index and count, the file and line range, `tokens_in`, `tokens_out`, `latency_ms`, the retry attempt and wait, and the note and diff for decisions.
- Events are written as they happen, in the same transaction as the work they describe, and streamed over SSE.
- Token counts come from the API's `usage` field when the endpoint returns one; otherwise they are left out.
- Retention: events from the latest 5 pipeline runs per project are kept, and older ones are deleted when a new run starts. `AiResponse` and `Revision` keep the permanent per-line history.
- Resume uses `AiResponse` (below). Every job skips lines that already have an `AiResponse` with its `job_id`, so resuming never redoes completed work, whatever the stage or options.

### AiResponse

What the AI said about a line each time it handled it. This is where you see why a line was translated the way it was, why the reviewer kept or rewrote it, and why something was flagged.

- `id`, `line_id`, `job_id` (null for single-line actions such as `Alt+R`), `stage`, `author`.
- `action`: `translated`, `kept`, `rewrote`, `flagged` or `fixed`.
- `note`: the AI's explanation, nullable. For a guard-converted flag, this is the guard's message.
- `revision_id`: the revision this response produced, nullable.
- `created_at`.

One row is written, in the same transaction as the result, for every line a runner returns a valid result for. That includes review results that change nothing (`kept`) or only flag, which write no revision. Lines that fail get no row, so a resume retries them.

---

## 4. Engine Adapter Subsystem

### 4.1 Interface

Engine adapters are pluggable because the owner asked for that. In v1 the adapter list holds only `KirikiriAdapter`, and detection tries each adapter in turn.

```python
class EngineAdapter(ABC):
    def identify(self, game_path: Path) -> bool: ...
    def import_scripts(self, game_path: Path, extracted_dir: Path | None, workdir: Path) -> ImportResult: ...
        # ImportResult: files -> [ExtractedMessage(ordinal, speaker_raw, text_raw, line_type)], needs_unencrypted_dll
    def export_scripts(self, workdir: Path, messages: dict[str, list[ExportMessage]], out_dir: Path) -> list[Path]: ...
    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path: ...
    def install_patch(self, patch: Path, project: Project) -> str: ...  # returns installed file name
    def uninstall_patch(self, project: Project) -> None: ...
```

### 4.2 KirikiriAdapter

**Detection.** The game folder contains at least one `*.xp3` and an `.exe`.

**Import.**

1. **Check for encryption, always,** even when the user supplies an extracted folder. Read each `*.xp3` index with `xp3_reader.py`, which parses the header, the zlib-compressed index and the file segments. Then test-decode `.ks` entries:
   - a `.ks` must start with a UTF-16 LE BOM or decode cleanly as CP932;
   - a file starting with `FE FE` is scrambled rather than encrypted, so run KirikiriDescrambler on it and test the result.

   If the scripts fail these checks, the game is encrypted, so set `needs_unencrypted_dll`. If the XP3 index itself can't be parsed, ask the user with a checkbox: "this game uses encrypted archives".
2. **Get the scripts.**
   - If the user supplied an extracted folder, copy its `.ks` files into `source/`.
   - If not, and the game isn't encrypted, extract `.ks` files from the archives into `source/`, keeping their relative paths.
   - If not, and the game is encrypted, stop and tell the user to extract it with GARbro or KrkrExtract, then choose the extracted folder.
   - If the only scenario files are `.scn`, stop with "not supported in v1".
3. **Parse** each file with `ks_parser.py` (below) into `Line` rows.
4. **Write everything in one transaction.** If any step fails, the import fails and nothing is written. A parse error, such as an unclosed tag or quote, reports the file and line number.

**Parser** (`ks_parser.py`, pure Python).

*Decoding:*

- A UTF-16 LE BOM means UTF-16; a UTF-8 BOM means UTF-8; anything else is strict CP932.
- A decode failure counts as "not text", which feeds the encryption check in step 1.

*KAG rules applied line by line:*

| Line or construct | Treatment |
| :--- | :--- |
| `;` at line start | comment, skipped |
| `*` at line start | label, and a message boundary |
| `@` at line start | a command; one tag on its own line, the same as `[tag …]` |
| `[[` | an escaped literal `[` |
| `[` … `]` | a tag; quoted attribute values may contain `]` |
| any other character | message text |

*Message regions.* A message is the stretch of the file from its first text character up to, but not including, the next boundary. A region keeps every tag, command line and line break inside it, so the stored raw text is exact.

*Per-game settings* (`parser_config`; the defaults are listed with each one):

- `boundary_tags`: `["p", "cm", "er"]`. Games often add a custom page macro here.
- `skip_blocks`: `[["iscript", "endscript"], ["macro", "endmacro"]]`. These are never parsed for text, and each one is a boundary.
- `speaker_pattern`: `^【(.+?)】`, applied to the start of the message. Only capture group 1 is the name. On export only that group is replaced, so `【セイバー】` becomes `【Saber】`.
- `speaker_tag`: an optional `tag.attr` (for example `name.text`) for games that set the name with a tag. The attribute value is the speaker.
- `choice_pairs`: `[["link", "endlink"]]`. The text between each pair is its own `choice` line.
- `text_attrs`: `[]`. A list of `tag.attr` (for example `select.text`) whose values are translatable. Each value becomes its own `choice` line.
- `tag_classes`: the table below.

Changing the boundaries, skip blocks, choice pairs or text attributes changes the regions, so the game must be re-imported. Changing the speaker settings or tag classes needs no re-import.

**Inline tag classes** (`tags.py`, editable per project). These are the defaults, and M0 tunes them on the target game.

| Class | Tags | Treatment |
| :--- | :--- | :--- |
| keep | `[voice …]`, `[wait …]`, `[playse …]`, `[font …]`, `[resetfont]`, any unknown tag, and `@` command lines inside a region | Replaced by `[[Tn]]`. Must appear exactly once in the translation and is restored on export. A `@` line is restored in its inline form `[tag …]`, because a placeholder can land mid-sentence. |
| reflow | `[r]` and literal line breaks | Removed before translation. Wrapping recreates them on export. |
| ruby | `[ruby text="X"]Y`, where Y is the next character | Shown as `Y《X》` so the translator sees the reading. Dropped on export. |
| comment | `;` lines inside a region | Hidden from the translator. Dropped on export. |
| boundary | `[l]`, `[p]` when they appear mid-message | Treated as keep. |

**Re-import** (for a game update or a change to the region-shaping parser settings). Each new message is matched against the existing lines:

1. Same file, same `ordinal` and same `source_hash`: the line is kept, and `speaker_raw`, `source_raw` and `line_type` are refreshed.
2. Same file and same `source_hash`, but a different `ordinal`: the line moves to the new `ordinal` with its translation.
3. No match: the message becomes a new line with status `untranslated`.

Old lines left unmatched are marked `orphaned`. They are never deleted, and they stay visible under an "Orphaned" filter so their translations can be copied over. A summary reports how many lines were kept, moved, new and orphaned.

**Export.**

1. **Choose what each line exports.**
   - Untranslated lines and lines with an `error` QC status export exactly as extracted: the original speaker and `source_raw`, untouched. The game then shows Japanese rather than broken text.
   - Every other line exports its translation, wrapped with `wrap.py`. Its speaker becomes `Character.name_en` (falling back to `speaker_raw`), written back through the speaker setting.

   `wrap.py` uses `textwrap` with all inline tags counted as zero width, at width `chars_per_line`, and joins the wrapped lines with `[r]`.
2. **Splice:**
   - Re-parse each file in `source/` with the current `parser_config`. For each translated line, find its region by `ordinal` and replace it with the speaker part followed by the translation.
   - Choice lines replace only the attribute value, or only the text between the pair. Quoting is handled safely when a translation contains quote characters.
   - Replacement runs from the end of the file backwards, so earlier offsets stay valid.
   - Before splicing a file, check every region's hash against its `source_hash`. A mismatch means the settings changed since import, so export stops and asks for a re-import.
3. **Encoding:** a file with at least one translated region is written to `build/scripts/` as UTF-16 LE with a BOM. Kirikiri reads that natively, and it can hold any English punctuation. Files with no translations are copied byte for byte, which is what makes the zero-translation round trip byte-identical.

**Patch build and install.**

1. Run `Xp3Pack` on `build/scripts/` to produce `build/patch.xp3`.
2. Install by copying the patch into the game folder under the first unused name among `patch.xp3`, `patch2.xp3`, `patch3.xp3` and so on. Existing files are never overwritten, because official updates often use these names. Record the installed name and its SHA-256. A reinstall replaces only a file whose hash matches ours. Kirikiri should load higher-numbered patches last, so they override earlier ones; M0 verifies this.
3. If `needs_unencrypted_dll` is set, also copy `version.dll`. If a `version.dll` that isn't ours is already present, stop and warn.
4. Uninstall removes only our patch and our DLL.

**Launch.** Start `game_exe` with the game folder as the working directory. If a Locale Emulator path is configured, run `LEProc.exe -run <exe>` instead, since many Japanese games need a Japanese locale on non-Japanese Windows.

---

## 5. Translation Pipeline

### 5.1 Runners

A runner takes a chunk request and returns `{line_id: translation}`. Each stage picks its runner independently, so any combination of API and `agy` works with no special cases.

- **ApiRunner** calls an OpenAI-compatible chat completions endpoint, configured with `base_url`, `model`, and a key from keyring. That covers OpenAI, Ollama, LM Studio, vLLM, Groq and DeepSeek, plus Gemini and Anthropic through their OpenAI-compatible endpoints. It asks for JSON output (`response_format` where supported; otherwise it parses the first JSON object in the reply). It also has a per-runner `max_concurrency` (default 2) and `timeout`.
- **AgyRunner** runs the Antigravity CLI as a subprocess once per chunk:
  - it writes the chunk request to a JSON file in a temporary per-chunk folder, which is also the working directory, so the agent gets no access to the game folder;
  - it tells the agent to write its answer to an output JSON file, then reads that file;
  - the per-chunk timeout defaults to 10 minutes; on timeout the whole process tree is killed.

  Running an agent per line is not supported, since it is impractical at 100k lines.

### 5.2 Stages

| Stage | Lines selected | Prompt receives | Result |
| :--- | :--- | :--- | :--- |
| `draft` | `untranslated`; also `drafted` with `include_drafted` (bulk re-draft after a glossary or prompt change) | source | translation set, status `drafted` |
| `review` (optional) | `drafted` | source, current draft and `{{style_guide}}` | per line: keep, rewrite (with an optional note) or flag (with a note); status stays `drafted` |
| `fluency` (optional) | `drafted` | English only: the current translation plus English context, with no Japanese | same as review, plus the cultural guard below |
| `autofix` | `qc_status = error`; also `warning` with `include_warnings` (always on inside a pipeline run) | source, translation and issues | translation replaced, QC re-run |
| `escalate` (optional) | `drafted` lines that still have flags or QC issues after the stages above | source, translation, flags and issues, and wide context (150 lines before, 50 after). An `agy` runner also gets the project's scripts as read-only text files it can search. | same as review; here **keep** means "this is fine as is" and clears the flags, with a note saying why |

**Review** checks accuracy against the source (meaning, tone, character voice, glossary and style guide) and fixes awkward English. For each line it does one of three things:

- **keep:** nothing changes;
- **rewrite:** writes a better translation, recorded as a revision with stage `review`, with the reason in its `AiResponse` note;
- **flag:** leaves the text unchanged and adds a `flags` entry with a note, for doubts it can't settle alone (an ambiguous subject, a possible mistranslation, a wordplay choice).

Flags don't block export.

**Fluency** is a read by a native English editor who sees no Japanese. Reading without the source catches stiff, literal phrasing ("translationese") that a bilingual reviewer tends to miss. It fixes flow, grammar and rhythm, and keeps each character's voice.

Fluent must not mean Westernized. Honorifics, Japanese terms, food, places, customs and references stay exactly as the draft has them, unless the style guide says otherwise. The prompt says so (5.5). Because a reader without the source can't always tell what is cultural, code backs the prompt up with a **cultural guard**. A fluency rewrite is applied only if it keeps all of these from the draft:

1. every `[[Tn]]` placeholder;
2. every glossary `target_term` present in the draft (case-insensitive);
3. every honorific suffix present in the draft: `-san`, `-kun`, `-chan`, `-sama`, `-senpai`, `-sensei`, `-dono`, `-nee`, `-nii`, matched case-insensitively as suffixes on a word.

Otherwise the rewrite is not applied, and becomes a flag. Its note names what was dropped and includes the proposed text, so a human can still take it. The guard only protects what the draft contains. If the style guide drops honorifics, the draft has none, and the guard has nothing to protect.

**Options that apply to every stage:**

- `overwrite_reviewed` adds `reviewed` and `approved` lines to the selection.
- Every job processes each line at most once, using `AiResponse` (3). A line that still fails QC after one auto-fix stays flagged for a human, and is not retried by that job.

Each job runs one stage over a scope. A human edit sets the status to `reviewed`, and `Ctrl+Enter` sets it to `approved`.

**Run pipeline** is the main action. It runs these stages over a scope (the whole project, or chosen files) with no stops in between, skipping any LLM stage the project has no runner for:

1. `draft`
2. `review`
3. `fluency`
4. QC on every line touched
5. `autofix` on errors and warnings, then QC again
6. `escalate`
7. **acceptance**

Acceptance is plain code, not an LLM. Every line in the scope with status `drafted`, `qc_status = clean` and no flags becomes `accepted`. A standalone single-stage job never accepts lines; only Run pipeline does.

Each LLM stage is another pass over the same lines, so it adds roughly one draft's worth of tokens. Escalation runs only on the few lines left with problems.

**Needs you** is the user's queue after a run. It holds:

- `drafted` lines that still have flags or QC issues, each showing the latest agent note (usually escalation's explanation of what it couldn't decide);
- `orphaned` lines;
- lines that failed in the latest pipeline run, taken from its job logs.

Everything else is either accepted or locked by a human.

### 5.3 Project setup by agent

A `prepare` job runs once after the first import, and again on demand. It drafts the setup so the user only approves it.

1. **Candidates (code).** Collect:
   - speaker names with their line counts;
   - recurring terms, meaning katakana runs of 3 or more characters and kanji compounds appearing 5 or more times, minus a small stoplist;
   - up to 5 sample lines per candidate.
2. **Proposals (LLM, `prepare` stage runner).** The runner gets the candidates, the samples and any VNDB data, and proposes:
   - glossary entries (term, translation, category, note);
   - for each speaker: an English name and a speaking style written from their sample lines;
   - a style guide draft covering honorifics, name order, tone and spelling.
3. **Setup review (user).** Proposals are stored as `Proposal` rows. On the Setup screen the user accepts, edits or rejects each one, or uses "Accept all". Accepted proposals become `GlossaryEntry` rows, `Character` fields and `Project.style_guide`. Run pipeline works without this step, but shows "Setup not reviewed yet".

`Proposal` fields: `id`, `kind` (`glossary`, `character` or `style_guide`), `payload` (JSON), `status` (`pending`, `accepted` or `rejected`), `note` (the agent's reasoning), `created_at`.

### 5.4 Chunking and context

- **Chunk:** consecutive lines from one file. `chunk_size` defaults to 30.
- **Context for each chunk:**
  - history: the 10 lines before the chunk, with source and current translation;
  - preview: the next 3 source lines;
  - characters: profiles of the speakers who appear in the chunk or its history;
  - glossary: entries whose `source_term` appears in the chunk's source.
- **Order:** chunks within a file run one after another, so history always uses fresh translations. Different files run in parallel, up to `max_concurrency`.
- **Translation memory:** before a chunk is sent, any line whose `source_raw` exactly matches an approved line's source (and is at least 6 characters long) is prefilled from it. It gets status `drafted` and a revision with stage `tm`, and is sent to the runner as context only. Short lines are excluded because their meaning depends on the scene. *(Exact match only. Add fuzzy matching if reuse turns out low.)*
- **Response validation:** the reply must be a JSON object whose keys are exactly the chunk's line ids and whose values are non-empty strings. Missing ids are retried once as a smaller chunk. If they still fail, those lines stay `untranslated` and the job logs an error. Extra ids are ignored. Placeholder problems are caught by QC.
- **Retries:** on HTTP 429, a 5xx error or a timeout, back off exponentially for up to 5 attempts, honouring `Retry-After`. A chunk that exhausts its retries is logged, and the job continues and ends as `done_with_errors`.
- **Progress:** each chunk is committed in its own transaction, together with its `JobEvent` rows, and the events are pushed over SSE. Pause and stop are checked between chunks.
- **Single-line re-translate:** a chunk of one line with the same context rules, using the active runner of the `draft` stage.

### 5.5 Prompts

Templates use plain `{{name}}` substitution. Saving a template with an unknown variable is rejected.

| Variable | Content |
| :--- | :--- |
| `{{source_lang}}`, `{{target_lang}}` | language names |
| `{{style_guide}}` | the project's `style_guide` text |
| `{{characters}}` | formatted profiles: name, gender, notes, speaking style |
| `{{glossary}}` | `source → target (notes)`, one per line |
| `{{history}}`, `{{preview}}` | `speaker: source` / `→ translation` lines |
| `{{lines}}` | JSON array of `{id, speaker, text}`, plus `draft` for review and `issues` for autofix |

For `fluency`, `{{lines}}` holds `{id, speaker, text}` where `text` is the current English translation. `{{history}}` and `{{preview}}` hold English translations only, with untranslated lines left out. Speakers use `name_en`.

**Reply formats.** Every stage can explain itself through a `note`, which is stored in `AiResponse`.

| Stage | Reply per line |
| :--- | :--- |
| `draft`, `autofix` | `{"<id>": {"text": "…", "note": "…"}}`; a bare string `"<id>": "…"` is also accepted, as text with no note |
| `review`, `fluency` | `{"action": "keep", "note": "…"}`, `{"action": "rewrite", "text": "…", "note": "…"}` or `{"action": "flag", "note": "…"}` |

**When to write a note.** Prompts ask for a note in one short sentence when a choice isn't obvious, and an empty note when the line is straightforward. That keeps the token cost down. Notes are optional, except on `flag`, where the note is required. Non-obvious choices include:

- a cultural term or honorific kept;
- wordplay or a pun adapted;
- an ambiguous subject resolved from context;
- tone shifted to match a character;
- a reviewer's reason for a rewrite, or for keeping a line it considered changing.

**Invalid entries:** an unknown action, a rewrite without text, or a flag without a note counts as missing, so it is retried once and then logged.

Default draft template:

```
[system]
You are an expert visual novel translator localizing Japanese games into English.
Keep each character's voice, the scene's tone, and natural English dialogue flow.
Follow the glossary and the style guide exactly.
Tokens like [[T0]] are engine codes: keep every one, unchanged, in a sensible position.
Text in 《》 is a ruby reading hint; never output it.

[user]
Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Previous lines (context only, do not translate):
{{history}}

Translate these lines:
{{lines}}

Upcoming lines (context only, do not translate):
{{preview}}

Reply with only a JSON object mapping each line id to {"text": "<English translation>", "note": "<one short sentence explaining any non-obvious choice: a cultural term or honorific kept, wordplay adapted, an ambiguous subject resolved; empty if straightforward>"}.
```

Default fluency template:

```
[system]
You are a native English editor polishing a translated Japanese visual novel. You see only the English.
Make each line read naturally: fix grammar, rhythm and stiff or overly literal phrasing, and keep each character's voice.
Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
Never change the meaning, add or remove information, or explain jokes.
Tokens like [[T0]] are engine codes: keep every one, unchanged.
If a line seems wrong but you can't fix it without the original, flag it instead of guessing.

[user]
Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary (keep these terms):
{{glossary}}

Previous lines (context only):
{{history}}

Lines to edit:
{{lines}}

Upcoming lines (context only):
{{preview}}

Reply with only a JSON object mapping each line id to {"action": "keep", "note": "..."}, {"action": "rewrite", "text": "...", "note": "..."} or {"action": "flag", "note": "..."}. Explain every rewrite and flag in one short sentence; leave the note empty on a keep unless you considered changing the line.
```

**Prompt Studio** lets the user edit templates per stage. They can pick any line, see the full rendered prompt for its chunk, and run it against any runner as a dry run that never writes to the line.

---

## 6. Quality Control

Rules run whenever a translation changes, which is synchronous and cheap, and also as a batch over a scope. A rule the user has dismissed for a line (`qc_ignored`) is skipped for that line.

| Rule | Check | Severity |
| :--- | :--- | :--- |
| `TAG_PRESERVATION` | the keep-class tags in the translation (as a multiset) equal the source's, and there are no stray `[[Tn]]` placeholders | error |
| `EMPTY_TRANSLATION` | the source is non-empty but the translation is empty | error |
| `RESIDUAL_JAPANESE` | `[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ]` appears in the translation | warning |
| `GLOSSARY_CONSISTENCY` | the source contains a `source_term` and the translation lacks its `target_term` (case-insensitive) | warning |
| `JP_PUNCTUATION` | `「」『』、。！？～` and other full-width forms in the translation; one-click fix to ASCII equivalents | warning |
| `BOX_OVERFLOW` | the wrapped line count from `wrap.py` (the same function export uses) exceeds `lines_per_box` | warning |

Errors do not block the build. Lines with errors export as the original Japanese, and the readiness checklist shows how many there are. **Auto-fix** sends one line, or a scope as a job (5.2), through the `autofix` stage.

---

## 7. User Interface

Built with React, Vite, Tailwind CSS and Lucide icons. The visual reference is the Stitch project "Game Translator — agent-centric", with the "Supervisor" design system.

Inside a project, a left navigation rail holds: Run, Needs you (with its count), Spot-check, Setup, All lines, Patch, Settings. Projects is the start screen outside any project.

1. **Projects**
   - A list showing progress, the Needs you count and the last run.
   - A **new-project flow** in three numbered steps:
     1. point at the game: game folder and optional extracted scripts folder, with VNDB search by title or `v<id>` (M2a, in Settings first);
     2. import and prepare;
     3. run the pipeline.
   - It shows engine detection, an encryption warning and import progress.
2. **Run** (the home screen of a project). The agents' activity is the main content.
   - **Header:** run state ("Running, review stage", elapsed time). Buttons:
     - **Run pipeline** while idle; **Pause** and **Stop** while running; **Resume** and **Stop** while paused.
     - Pause finishes the current chunk, then waits. Stop finishes the current chunk, then ends the run: finished work is kept, and acceptance doesn't run.
   - **Pipeline strip:** one line, one item per stage with its count, the current stage highlighted, and the accepted and needs-you totals.
   - **Activity log ("What the agents are doing")**, fed live from `JobEvent` over SSE:
     - **Decisions view** (the default): only events that matter to a human (rewrote, flagged, escalation settled, guard tripped, auto-fix repaired, failed). Each shows its note, plus a diff for rewrites.
     - **Verbose view**: every event, chronologically. That covers chunks sent (file, line range, runner and model), the context used, replies (latency, line count, tokens in and out), keep counts, QC results, auto-fix queueing, retries with their wait, and errors.
     - Stage filter chips (All, Draft, Review, Fluency, QC, Auto-fix, Escalate).
     - "Follow live" keeps the newest event in view; scrolling up turns it off.
   - **Side column:**
     - "This run" totals, aggregated from events: lines processed, accepted so far, need you, retries, tokens in and out, average reply time;
     - progress per file.
3. **Needs you**
   - A list of lines the agents left, each with a reason chip.
   - The detail pane shows the scene context (2 lines before, 1 after) and the line in the in-game textbox preview.
   - "Why it's here" shows the agent notes.
   - Actions: **Approve as is**, **Edit**, **Re-translate**. J and K move through the queue.
   - An empty queue says "Nothing needs you. N lines accepted."
4. **Spot-check**: a random sample of 50 accepted lines in reading layout, with "Looks good" (approves the line) and "Send back" (back to `drafted` with a flag for the next run's escalation). The selected line shows the textbox preview and its agent history.
5. **Setup**: the `prepare` proposals in tabs: Glossary, Characters, Style guide.
   - Each proposal is a row showing the term and proposed translation, with the agent's reason on its own line, plus Accept and Reject.
   - A detail pane shows sample lines and an edit field.
   - "Accept all proposals" and "Reject remaining".
6. **All lines**: the full grid for spot fixes. This is a virtualized grid (TanStack Virtual) with columns #, speaker, source, translation (editable), status and QC. The server returns windows of 200 rows, and it has to scroll smoothly at 100k lines.
   - Filters: file, speaker, status (including accepted and orphaned), QC state, flagged, and a text search.
   - Icons: a flag for flagged lines, and a speech icon for lines whose latest AI response has a note.
   - The inspector shows context, the character card, QC issues, and a **History** timeline per line (stage, author, time, action, note, diff).
   - Edits save when the field loses focus.
   - Hotkeys work only while the grid has focus:

     | Key | Action |
     | :--- | :--- |
     | `Ctrl+Enter` | approve the line and move to the next |
     | `Alt+↑` / `Alt+↓` | previous / next line |
     | `Alt+R` | re-translate the line |
     | `Alt+Q` | auto-fix the line |
7. **Patch**
   - "What ships": accepted by the pipeline, approved by you, still need you (these ship as the agent's current version), failed (these ship as the original Japanese), untranslated.
   - Build, Install, Uninstall, Launch.
8. **Settings**
   - Pipeline stages with the runner for each (`prepare`, `draft`, `review`, `fluency`, `autofix`, `escalate`).
   - Runners: name, kind (API or `agy`), endpoint or path, model, parallel, key stored in keyring.
   - Text box size, host and access.
   - Glossary & Characters editing (M2a) and Prompt Studio (M3d, 5.5) live under Settings.

The session endpoint reports whether the client is the host. LAN clients see host-only buttons (8) disabled, with a "host only" tooltip.

VNDB is accessed through the public Kana API (`https://api.vndb.org/kana`), which needs no authentication for reads. Character data provides `name_jp`, `name_en`, aliases, gender and notes.

---

## 8. Security

The backend listens on the local network so other devices can use it. It can start processes and write into the game folder. A secret token gates all access, and the threat model is a trusted home or studio network.

**Network**

- **Bind:** `0.0.0.0:8765` by default, so the app is reachable on the LAN (owner's call). Setting `bind_host` to `127.0.0.1` makes it local-only. On first start, Windows Firewall asks whether to allow access: allow private networks only.
- **Plain HTTP:** LAN traffic, including the token exchange, is unencrypted. That is accepted for v1 on a trusted network. On public Wi-Fi, switch `bind_host` to `127.0.0.1`. Add TLS later if needed.
- **DNS rebinding:** accept a `Host` only if it is an IP literal, `localhost`, or the machine's own hostname. Reject any other name.
- **CSRF:** state-changing requests must carry an `Origin` matching their `Host`. The `SameSite=Strict` cookie backs this up.

**Access token**

- A random 32-byte token is generated on first run and stored in the settings file. URLs carry it as `http://<ip>:8765/?token=…`.
- The frontend exchanges it once for an `HttpOnly`, `SameSite=Strict` session cookie, then removes it from the address bar.
- Every API and SSE request without a valid session gets `401`.
- Settings has "Regenerate token", which ends every session.

**Host-only actions**

These are accepted only from a loopback client, meaning someone at the host machine. They are the actions that choose or run a program, or write into the game folder:

- Launch.
- Patch install and uninstall.
- Creating a project, or changing `game_path` or `game_exe`.
- Executable paths (`agy`, Locale Emulator, tool overrides).
- `bind_host`.

LAN clients can do everything else: import, translate, review, QC, glossary, prompts, jobs, export and build (build writes only into the workspace). This way a leaked token can't become "run any program on the host".

**Other rules**

- **Write-only secrets:** API keys can be set or cleared through the API, but never read back.
- **File operations** are restricted to the workspace root plus the project's `game_path`. The game folder only ever receives our own patch file and `version.dll`.
- Never use `shell=True` for subprocesses.
- Keep keys in keyring, and redact `Authorization` headers and the access token from logs.
- Treat VNDB and LLM responses as untrusted. Validate them against a schema and render them as text, never as HTML.

---

## 9. Error Handling

| Situation | Behaviour |
| :--- | :--- |
| Encrypted or garbled archive | Detected at import (4.2). Stop and explain the external extraction step. The DLL is handled automatically at install. |
| Parse error | Show the file, line number and reason. The import transaction rolls back. |
| Settings changed since import | Export stops before writing anything and asks for a re-import. |
| Game update or parser change | Re-import with line matching (4.2) and a summary report. |
| LLM rate limit or network error | Backoff and retry per chunk. The job continues past failed chunks and ends as `done_with_errors`. |
| `agy` hangs | Kill the process tree on timeout. The chunk is logged as failed. |
| Install conflict | A foreign `version.dll`, or a patch name that isn't ours: stop and leave game files untouched. |

---

## 10. Milestones

**M0, spike (throwaway, on a real game the owner picks).** Answers these:

- **Coverage:** run `ks_parser.py` and VNTextPatch (`extractlocal`, JSON mode) on the same scripts and diff the message sets. Every message VNTextPatch finds and we miss, or that we split differently, is a gap in `parser_config` or in the parser.
- **Game settings:** which page macros, speaker form, choice tags and inline tags the game uses. These feed `parser_config` and the tag table.
- **In-game checks:**
  - a zero-translation export is byte-identical and the game runs;
  - a test translation shows correct wrapping, voice and ruby behaviour;
  - a UTF-16 rewrite of a CP932 script loads.
- **Patching:** does the `Xp3Pack` patch load, does override order across `patchN.xp3` work, and does `version.dll` work on an encrypted title?

The results update the parser defaults and tag table in 4.2.

**Later milestones.** Re-cut on 2026-10-23 from M1 to M4 into the smaller parts below. Their order, dependencies, done-when results and status live in `docs/superpowers/plans/2026-10-23-master-plan.md`.

| Milestone | Scope |
| :--- | :--- |
| M1, vertical slice | Create a project (no VNDB), import, and Run pipeline with the draft stage only plus QC and auto-acceptance. The Run screen has the live activity log (Decisions and Verbose, from `JobEvent`), Pause, Resume and Stop. Also the Needs you view and All lines grid, then export, build, install and launch. |
| PK, protected Kirikiri Z | Dump by playing, `.scn` import and export, override install, for games whose archives and scenarios v1 cannot read. Specified in `2026-10-22-protected-kirikiri-z-design.md`. |
| M2a | Characters, glossary and VNDB import: the tables, their editors under Settings, characters added by hand or imported from VNDB (search by title or `v<id>`, update without losing user edits), `{{characters}}` and `{{glossary}}` in the prompt, `name_en` as the exported speaker. |
| M2b | The History timeline and diff per line. |
| M2c | Spot-check. |
| M2d | The `prepare` job and the Setup screen. |
| M2e | The remaining QC rules (`RESIDUAL_JAPANESE`, `JP_PUNCTUATION`, `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY`) and `qc_ignored`. |
| M2f | Auto-fix inside the pipeline. |
| M2g | Translation memory. |
| M3a | The review stage, with flags in the UI. |
| M3b | The fluency stage with the cultural guard. |
| M3c | The escalate stage. |
| M3d | Prompt Studio and playground. |
| M4a | The `agy` runner for the draft stage. Specified in `2026-10-23-agy-runner-design.md`. |
| M4b | The `agy` runner for the other stages, with escalation searching the scripts. |
| H1 | Hardening of the `agy` runner found by its field check. |

---

## 11. Testing

1. **Round trip.** Fixture `.ks` files written by us, in both UTF-16 LE and CP932, covering speakers, ruby, voice, `[r]`, `[l]`, `[p]` and choices. Import them, export with zero translations, and require identical bytes. Then export with a translation on every line, re-import the result, and require every translation to come back in its own line. The parser is pure Python, so this runs on any OS. Only the patch build and install tests need Windows.
2. **Unit tests:**
   - `tags.py`: classify, mask and unmask round trip. A stray placeholder stays literal.
   - `wrap.py`: width, placeholders counted as zero width, words longer than the width.
   - Each QC rule: one pass case and one fail case.
   - Chunker: boundaries; history uses the latest translations; TM prefill threshold.
   - Runner response validation against a mock HTTP server: missing ids, extra ids, non-JSON reply, retry path.
   - Re-import matching: changed, inserted and deleted lines. A changed `speaker_pattern` orphans nothing.
   - `ks_parser.py`:
     - Splice: replacing every region with its own raw text reproduces the file exactly.
     - Rules: comments, labels, `@` lines, `[[`, `]` inside quotes, skip blocks, custom boundary tags, choice pairs, `text_attrs`.
     - Speaker: regex and tag forms, replaced on export.
     - Encoding: UTF-16, UTF-8 and CP932 input; CRLF preserved outside regions.
     - Errors: an unclosed tag reports the file and line number.
   - Job selection: `include_drafted`, `include_warnings` and `overwrite_reviewed`. A resumed job skips lines that have an `AiResponse` for it, including review "keep" results, and retries lines that failed.
   - Review replies: keep changes nothing but records an `AiResponse`; rewrite adds one revision plus an `AiResponse` that links to it, carrying the note; flag adds one `flags` entry plus an `AiResponse`; invalid entries are retried once. A human edit or approval clears flags.
   - Run pipeline:
     - stages run in order with no stops, and stages without a runner are skipped;
     - acceptance marks exactly the lines that are `drafted`, QC-clean and unflagged;
     - a standalone draft job accepts nothing;
     - `reviewed` and `approved` lines are untouched;
     - `include_drafted` re-processes `accepted` lines;
     - Needs you returns flagged and issue lines, orphaned lines, and failed lines from the latest run.
   - Prepare: candidates include speakers and recurring katakana and kanji terms with samples; accepting proposals writes glossary, character and style guide data; rejected proposals change nothing.
   - Draft replies: both the object form (text and note) and the bare string form are accepted. The note lands in `AiResponse`, linked to the revision.
   - Fluency:
     - the rendered prompt contains no Japanese characters from the source;
     - a rewrite that drops a placeholder, a glossary term (`onigiri`) or an honorific (`Shirou-kun` becomes `Shirou`) is turned into a flag carrying the proposed text;
     - a rewrite that keeps all three is applied.
   - `{{style_guide}}` reaches every stage's rendered prompt.
   - Encryption check: it runs, and sets the flag, even when the user supplies an extracted folder.
   - Patch install in a temp folder: never overwrites an existing `patch*.xp3` or a foreign `version.dll`.
   - Security:
     - requests with a hostname `Host`, a mismatched `Origin`, or no session are rejected;
     - the token exchange sets the cookie, and regenerating the token ends existing sessions;
     - host-only endpoints return `403` to a non-loopback client;
     - no endpoint ever returns an API key.
3. **UI tests:**
   - The grid renders windowed rows and the hotkeys fire.
   - A Playwright smoke test: create a project from the fixture, draft with a mock runner, approve, build.

---

## 12. Left to the Builder

- The `agy` CLI flags and the agent instructions wrapped around the chunk file.
- How attribute values are quoted when a translation contains quote characters.
- The editor for parser settings in the UI. A JSON editor is fine.
- Tuning chunk size, history length and concurrency defaults.
- Visual layout and styling.
- How the database schema is created and upgraded: `create_all` is enough for v1, so Alembic can wait for the first schema change after a release.
- The heuristic for detecting the game executable.

---

## 13. Decision Log

**Owner's decisions:**

- Windows only.
- Kirikiri first.
- API and `agy` runners, composable per stage.
- Fully customizable prompts.
- VNDB integration.
- React, FastAPI and SQLite stack.
- The server is reachable on the local network.
- Our own Python `.ks` parser instead of VNTextPatch, which is kept only as an M0 cross-check.
- The reviewer can both rewrite and flag.
- An English-only fluency stage that still preserves cultural elements.
- Show the AI's reasoning: why it translated, kept, rewrote or flagged a line.
- Agent-centric: agents do the work and the user handles exceptions; clean lines are auto-accepted and ship without human approval.
- A project-wide style guide is injected into every stage.
- "Go" on the review recommendations below.

**Review recommendations the owner accepted:**

- Message as the unit of work, with chunked LLM calls.
- Tag classes.
- Stable line identity and translation memory.
- No in-house decryption in v1; reuse KirikiriTools for packing and for loading patches in encrypted games.
- The local server hardening in section 8.
- Data model fixes: slug id, one DB per project, revisions per stage, characters merged, `line_type`, no stored counters.
- SSE instead of WebSocket.
- Non-conflicting hotkeys.
- Phased milestones.

**Assistant's calls (check these):**

- Xp3Pack and `version.dll` for patching.
- A `textwrap`-based monospace wrap that inserts `[r]`.
- Parser rules: `@` lines restored inline, comments dropped from translated regions, hash check before splicing.
- Error lines export as the original Japanese rather than blocking the build.
- `patchN.xp3` naming, never overwriting.
- Keys in keyring.
- Translation memory as exact match with a 6-character minimum.
- Chunk 30, history 10, preview 3.
- Game folder chosen by pasting a path.
- `.tjs` strings out of scope.
- `.scn` out of scope for v1.
- Masked form derived on the fly, not stored, with identity hashed from the raw region.
- Bulk re-draft through `include_drafted`.
- Single-line user actions bypass the lock and set the line to `drafted`.
- Auto-fix targets errors by default, one attempt per line per job.
- The encryption check always runs.
- v1 runs from source via `start.bat`, with the workspace in `%LOCALAPPDATA%`.
- LAN access works with one shared token exchanged for a cookie, over plain HTTP on a trusted network.
- Host-only actions: project setup, patch install, launch, executable paths.
- `polish` renamed to `review`. Review flags are stored apart from QC issues and cleared by human action.
- An `AiResponse` table records every AI result per line (action and note). It serves both the "why" timeline and resume tracking, because review keep and flag results write no revision.
- Notes are requested only for non-obvious choices, to limit token cost.
- No orchestrator prompt: orchestration stays in code.
- A new `accepted` status, which is agent-owned and not locked, set only by Run pipeline's acceptance step.
- An `escalate` stage with a wide context window, and script search for `agy`, before anything reaches the user.
- The Needs you definition: flagged or issue lines, orphaned lines, and failed lines from the latest run.
- A `prepare` job: code finds candidates and an LLM proposes the glossary, characters and style guide, which the user approves once. The thresholds (katakana of 3 or more characters, kanji compounds appearing 5 or more times, 5 samples each) are starting values.
- Spot-check sample size 50.
- The Run screen centres on the agent activity log (Decisions and Verbose) with Pause, Resume and Stop. This is the owner's request; the details below are the assistant's calls:
  - the `JobEvent` kinds;
  - keeping events from the last 5 runs;
  - Stop skips acceptance;
  - "Send back" from Spot-check returns a line to `drafted` with a flag.
- Escalation context: 150 lines before and 50 after.
- The fluency cultural guard: a code check on placeholders, glossary terms and a fixed honorific list, which turns a violating rewrite into a flag rather than discarding it.
- Milestone order, re-cut on 2026-10-23 into smaller parts (section 10 and the master plan). The VNDB import moved from M3 into M2a.
- The why and target user in section 1, which are assumptions.
