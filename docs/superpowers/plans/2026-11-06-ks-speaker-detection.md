# Kirikiri `.ks` speaker and message-end detection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `.ks` game's first import picks its speaker convention (and, where needed, its message-end command) by itself, the parser can read a `[【name】]` tag as the speaker, and an imported project can detect its speakers again from Settings > Text box without orphaning a line.

**Architecture:** A pure detector module (`app/engines/kirikiri/detect.py`) counts candidates over decoded script text using the parser's own segmentation (`_parse` hands it the tokens before each message's text). The first import calls it and returns the keys it decided on `ImportResult`; `api/projects.py` writes them into `parser_config`. A read-only route runs the speaker half over `source/` for an existing project; the Text box page shows the result and saves it through the existing parser editor.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React, TypeScript, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-11-06-ks-speaker-detection-design.md`

## Global Constraints

- Every subagent runs on sonnet (owner rule).
- Tests first: each rule gets a passing and a failing test.
- Detection is pure Python over decoded text: no tool call, no model call, one tokenizer pass per script.
- Thresholds are named constants in `detect.py`: `SPEAKER_MIN_SHARE = 0.20`, `SPEAKER_MIN_MESSAGES = 50`, `SPEAKER_MIN_NAMES = 2`, `CAST_MAX_SHARE = 0.02`, `CAST_MAX_NAMES = 50` (a candidate fails when distinct names > `max(CAST_MAX_NAMES, CAST_MAX_SHARE * named)`), `END_MIN_SHARE = 0.90`, `TAG_NAME_SPEAKER = r"^【(.+?)】$"`.
- A key is "held" when present in the stored `parser_config` dict, whatever its value (`null` included). Detection never writes or edits a held key.
- Speaker precedence in the parser: text pattern, then `speaker_tag`, then `speaker_tag_pattern`; among several tags of one convention before a text, the last wins.
- `speaker_tag_export` defaults to `true`; detection writes `false` whenever it writes `speaker_tag`. A tag-name speaker has no `speaker_span` and is never exported.
- Detecting again on an existing project proposes only `speaker_tag`, `speaker_tag_pattern`, `speaker_tag_export`, never boundary keys, so `source_hash` and line ordinals do not change.
- UI rules: no gradients, shadows, emoji or all-caps; IBM Plex Sans; Lucide icons only; Light and Dark.
- `tools/VNTextPatch/names.xml` changes from test runs are never committed.

## Review Focus

- A `@Talk` with no `name=` (the game falls back to its default) gives no speaker for that message and no error. Pinned in Task 1.
- A tag name that only starts with `【` (`[【澪]`, `[【】]`) is not a speaker. Pinned in Task 1.
- A per-line Japanese attribute (`@cg title=夕焼け1`, a different value on nearly every line) never wins over the real speaker. Pinned in Task 2.
- An owner config holding `"speaker_tag": null` (a full config pasted into the editor) is never touched, on the first import or by Detect speakers. Pinned in Tasks 3 and 4.
- Detect speakers on a project with an unparseable script (unclosed `[iscript]`) or no `source/` answers, skipping the bad script and counting it, instead of a 500. Pinned in Task 4.

---

### Task 1: Parser reads tag-name speakers and honours `speaker_tag_export`

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py` (`_CHECKS`, `ParserConfig`, `to_dict`, `_parse`, `render_script`)
- Test: `backend/tests/engines/test_ks_speakers.py` (new)

**Interfaces:**
- Produces: `ParserConfig.speaker_tag_pattern: str | None = None`, `ParserConfig.speaker_tag_export: bool = True`; `_parse(text, config, leads: list | None = None)`: when `leads` is a list, `close()` appends, for every region it emits, the tuple of tokens before that region's first text in its segment (`tuple(seg[:first])`; `()` for attr regions), so `len(leads) == len(regions)`.

- [ ] **Step 1: Write the failing tests** in `test_ks_speakers.py`:
  - `test_tag_name_speaker_is_read`: `parse('[vo s="a"][【澪】]「やあ」[pcms]\n', ParserConfig(boundary_tags=['pcms'], speaker_tag_pattern=r'^【(.+?)】$'))` gives one message, `speaker_raw == '澪'`, `line_type == 'dialogue'`, `speaker_span is None`, `body_raw == '「やあ」'`.
  - `test_last_tag_name_speaker_wins`: `[【澪】][【香蓮】]「…」` gives `香蓮`.
  - `test_text_pattern_and_speaker_tag_win_over_tag_name`: with all three keys set, `【忍】…` text gives `忍`; `@Talk name=莉愛` before the text gives `莉愛` over a `[【澪】]` in the same lead.
  - `test_half_bracket_tag_names_are_not_speakers`: `[【澪]「a」` and `[【】]「a」` give `speaker_raw is None`.
  - `test_talk_without_name_has_no_speaker`: `@Talk voice=RIA1\n本文\n@Hitret\n` with `speaker_tag='Talk.name'`, boundary `Hitret` gives `speaker_raw is None`, no error.
  - `test_source_hash_ignores_the_speaker_keys`: the same text parsed with and without `speaker_tag_pattern` gives equal `source_hash` lists.
  - `test_render_leaves_tag_name_speaker`: `render_script` with `Edit(hash, speaker='Mio', body='"Hi"')` on the tag-name message keeps `[【澪】]` byte for byte and replaces the body.
  - `test_render_honours_speaker_tag_export_false`: `@Talk name=莉愛` with `speaker_tag_export=False` keeps `name=莉愛`; with the default `True` it becomes `name=Ria` (today's behaviour).
  - `test_config_round_trip_and_checks`: `to_dict()` holds both new keys; `from_dict({'speaker_tag_pattern': '('})` and `from_dict({'speaker_tag_export': 'no'})` raise `ValueError`.
  - `test_leads_are_the_tokens_before_each_message`: `_parse(text, config, leads=leads)` fills one entry per region, and the `Talk` command is in the lead of the message after it.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_ks_speakers.py -q`. Expected: FAIL (unknown keyword / attribute).
- [ ] **Step 3: Implement** in `ks_parser.py`: the two fields; `_CHECKS` entries (`speaker_tag_pattern`: `None` or `_check_pattern`; `speaker_tag_export`: bool); `to_dict` always writes both; in `close()`, after the `speaker_tag` lookup and only when the text pattern and `speaker_tag` gave nothing, take the last tag in `seg[:first]` whose name `fullmatch`es `speaker_tag_pattern` and use group 1 with `span=None`, `tag_attr=None`; append to `leads` when given; in `render_script`, skip the speaker splice when `speaker_attr is not None and not config.speaker_tag_export`.
- [ ] **Step 4: Run** the new file plus `tests/engines/test_ks_regions.py` and `tests/engines/test_kirikiri_import.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: read [【name】] tags as speakers and keep tag speakers out of the export`.

### Task 2: The detector

**Files:**
- Create: `backend/app/engines/kirikiri/detect.py`
- Modify: `backend/app/engines/kirikiri/adapter.py` (move `_has_text_line` and the blank-line test into `detect.py`; `adapter` imports them)
- Test: `backend/tests/engines/test_ks_detect.py` (new)

**Interfaces:**
- Consumes: `_parse(..., leads=...)`, `tokenize`, `_translatable`, `_default_tag_classes` from Task 1 / `ks_parser.py`.
- Produces:

```python
SPEAKER_KEYS = ("speaker_pattern", "speaker_tag", "speaker_tag_pattern")

@dataclass(frozen=True)
class SpeakerFinding:
    keys: dict[str, object]  # {} when nothing passes or the text pattern already names >= 20%
    messages: int            # message regions under the config given
    named: int               # messages with a speaker once `keys` apply (today's count when keys == {})
    names: int               # distinct speakers once `keys` apply
    summary: str             # one line for the note and the UI

def detect_message_end(texts: list[str], config: ParserConfig) -> dict[str, object]
def detect_speakers(texts: list[str], config: ParserConfig) -> SpeakerFinding
def first_import_keys(texts: list[str], held: dict) -> tuple[dict[str, object], str | None]
```

`detect_message_end` returns `{}` when today's blank-line test would not turn the fallback on (fewer than 10 text-bearing scripts, or 10% or more hold a `boundary_tags` tag), else `{"boundary_tags": [*config.boundary_tags, name], "blank_line_ends_message": False}` when one tag or command ends at least `END_MIN_SHARE` of text runs and appears in no `tag_classes` list, else `{"blank_line_ends_message": True}`. A text run is a maximal stretch of `text`/`newline` tokens holding non-blank text; its ender is the next token skipping `newline`, whitespace-only `text` and `comment`; a `label` or end of file ender counts as no name.

`detect_speakers` counts, over each message's lead from `_parse(..., leads=...)`: for every tag name in the lead, its last occurrence, and each of that token's attributes with a `_translatable` value as candidate `"Tag.attr"`; the last lead tag whose name full-matches `TAG_NAME_SPEAKER` as candidate `tag_name`. It applies the floors and cast rule from Global Constraints and picks the passing candidate naming the most messages. `keys` is `{"speaker_tag": "Tag.attr", "speaker_tag_export": False}` or `{"speaker_tag_pattern": TAG_NAME_SPEAKER}`.

`first_import_keys` runs `detect_message_end` when neither `boundary_tags` nor `blank_line_ends_message` is in `held`, then `detect_speakers` on the config with those keys applied when no `SPEAKER_KEYS` key is in `held`, and returns the merged keys and a note: the existing `PARSER_NOTE` sentence when blank lines were turned on, `"<name> ends a message (Settings › Text box)"` when a command was picked, and the speaker `summary` when speaker keys were written, joined with `"; "`; `None` when nothing was written that today would not have noted (a `blank_line_ends_message: False` alone has no note, as today).

- [ ] **Step 1: Write the failing tests** (fixtures are generated `.ks` strings, 60+ messages, at least 10 scripts where the blank-line test needs them):
  - `test_talk_name_is_picked` (a `daunyasan`-shaped corpus: `@Talk name=莉愛 voice=X` / text / `@Hitret id=N` / blank line, 3 names): `detect_message_end` gives `Hitret`; `detect_speakers` on that config gives `{"speaker_tag": "Talk.name", "speaker_tag_export": False}`.
  - `test_tag_name_is_picked` (`[vo s="x"][【澪】]「…」[p]` and narration `[fc]本文[p]`, about half named): `{"speaker_tag_pattern": "^【(.+?)】$"}`, `named` ≈ half.
  - `test_text_pattern_already_naming_a_fifth_changes_nothing`: a `【忍】` corpus gives `keys == {}`.
  - `test_floors`: 19% share fails; 49 named messages fails; a single name fails.
  - `test_per_line_japanese_attribute_loses_to_the_cast`: each message has `@cg title=夕焼け<N>` (unique) and `@Talk name=` (3 names); the winner is `Talk.name`, and a corpus with only the `cg` attribute gives `{}`.
  - `test_r_is_never_a_message_end`: runs ending in `[r]` then a blank line give `{"blank_line_ends_message": True}`, not `r`.
  - `test_message_end_needs_ninety_percent`: `@Hitret` after 89% of runs gives the blank-line fallback; 90% gives `Hitret`.
  - `test_message_end_not_run_when_p_splits_the_game`: a `[p]` corpus gives `{}`.
  - `test_held_keys_are_never_written`: `first_import_keys(texts, {"speaker_tag": None})` holds no speaker key; `{"boundary_tags": [...]}` held gives no `boundary_tags` or `blank_line_ends_message`.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_ks_detect.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `detect.py` to the interfaces above; move `_has_text_line` and the 10% test out of `adapter.py` without changing their behaviour.
- [ ] **Step 4: Run** the new file and `tests/engines/test_kirikiri_import.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: detect the .ks speaker convention and message-end command`.

### Task 3: First import writes what it decided

**Files:**
- Modify: `backend/app/engines/base.py` (`ImportResult`), `backend/app/engines/kirikiri/adapter.py` (`import_scripts`, `_import`), `backend/app/api/projects.py` (`_import`)
- Modify tests: `backend/tests/engines/test_kirikiri_import.py`, `backend/tests/engines/siglus/test_import.py:84`, `backend/tests/engines/yuris/test_yuris_import.py:90`, `backend/tests/api/test_projects_api.py:515-544`, `backend/tests/test_extracting.py:834-845`

**Interfaces:**
- Consumes: `first_import_keys(texts, held)` from Task 2.
- Produces: `ImportResult.parser_keys: dict = field(default_factory=dict)` and `ImportResult.parser_note: str | None = None`, replacing `blank_lines`. The import route's answer carries `parser_note` when it is not `None`.

- [ ] **Step 1: Update and add tests:** existing `result.blank_lines is X` assertions become `result.parser_keys.get('blank_line_ends_message') is X` (and `== {}` where they asserted `None`). New:
  - `test_first_import_writes_talk_and_hitret` (adapter level, `daunyasan`-shaped folder): `parser_keys == {"boundary_tags": ["p", "cm", "er", "Hitret"], "blank_line_ends_message": False, "speaker_tag": "Talk.name", "speaker_tag_export": False}`, every message carries its speaker, and the note names `Hitret` and `Talk`.
  - `test_import_api_saves_the_decided_keys` (API level): after `POST /import` on a fresh project, `GET /api/projects/{slug}` shows the keys in `parser_config`, and a second import changes nothing (`kept` = all).
  - `test_first_import_keeps_a_held_null_speaker_tag`: a project whose stored config is `{"speaker_tag": null}` imports with no speaker keys written.
  - `test_extract_import_logs_parser_note` keeps passing with the built note.
- [ ] **Step 2: Run** those files. Expected: FAIL.
- [ ] **Step 3: Implement:** `import_scripts` passes `first_import` and the raw `config` dict into `_import`; `_import` (non-`.scn` branch) calls `first_import_keys([text for _, _, text in decoded], config_dict)` when `first_import`, parses with `ParserConfig.from_dict({**config_dict, **keys})`, and returns the keys and note; `api/projects.py` writes `{**project.parser_config, **result.parser_keys}` where it wrote `blank_line_ends_message`, and sets `answer["parser_note"]` from `result.parser_note`. Keep `PARSER_NOTE` exported for the blank-line sentence.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -n auto -q`. Expected: PASS apart from the known failures listed in `AGENTS.md`.
- [ ] **Step 5: Commit** `feat: the first .ks import saves the speaker and message-end it detected`.

### Task 4: Detect speakers again on an imported project

**Files:**
- Modify: `backend/app/api/projects.py` (new route, `project_out`)
- Test: `backend/tests/api/test_speaker_detect_api.py` (new)

**Interfaces:**
- Consumes: `detect_speakers` from Task 2, `ParserConfig`, `decode_script`.
- Produces: `GET /api/projects/{slug}/speakers/detect` (session only, no host gate, no tool in `tests/assistant/test_rights.py`) answering

```json
{"applies": true, "keys": {"speaker_tag_pattern": "^【(.+?)】$"}, "messages": 6017, "named": 3194, "names": 5,
 "summary": "...", "skipped": 0, "reason": null}
```

`applies` is `false` (with `reason`) when the engine is not `kirikiri`, when `source/` holds no `.ks`, or when a speaker key is held (`reason`: set by hand). `skipped` counts scripts that raise `ParseError` or `NotText`. `project_out` gains `"reads_ks": bool`: Kirikiri and at least one `ScriptFile.relative_path` not ending in `.scn`.

- [ ] **Step 1: Write the failing tests:**
  - `test_detect_proposes_tag_name_speakers`: an imported tag-name project answers `applies: true`, the pattern key, `named` and `messages` as built.
  - `test_apply_and_reimport_keeps_every_translation`: translate two lines, `PATCH` the proposed keys into `parser_config`, `POST /import`: `kept` = all lines, `orphaned` = 0, both translations unchanged, `speaker_raw` now set on the named lines.
  - `test_held_speaker_key_is_not_proposed`: stored `{"speaker_tag": null}` answers `applies: false`.
  - `test_scn_project_does_not_apply` and `reads_ks` is `false` for it, `true` for a `.ks` project.
  - `test_unparseable_script_is_skipped`: one `.ks` in `source/` with an unclosed `[iscript]` answers `skipped: 1` and still proposes from the rest.
  - `test_nothing_found_answers_empty_keys`: a narration-only project answers `applies: true, keys: {}` and a summary saying no convention was found.
- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_speaker_detect_api.py -q`. Expected: FAIL (404).
- [ ] **Step 3: Implement** the route (reads `ctx.dir / "source"` recursively for `*.ks`, decodes, runs `detect_speakers` with the project's current config) and `reads_ks`.
- [ ] **Step 4: Run** the new file and `tests/assistant/test_rights.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: detect speakers again on an imported .ks project`.

### Task 5: Text box page, docs

**Files:**
- Modify: `frontend/src/types.ts` (`ProjectOut.reads_ks: boolean`, `SpeakerDetection`), `frontend/src/services/api.ts` (`detectSpeakers(slug: string): Promise<SpeakerDetection>` through `request()`), `frontend/src/pages/settings/TextBoxPage.tsx` (`REGION_SETTINGS`, `ParserSection`)
- Test: `frontend/src/pages/settings/TextBoxPage.test.tsx` (extend, or create beside the page if none exists)
- Docs: `AGENTS.md`, `docs/handoff-detail.md`, `docs/known-limits.md`, `docs/superpowers/plans/2026-10-23-master-plan.md`, the spec's Status line

**Interfaces:**
- Consumes: the route and `reads_ks` from Task 4.

- [ ] **Step 1: Write the failing tests:**
  - `REGION_SETTINGS` gains `['speaker_tag_pattern', 'speaker tag pattern']` and `['speaker_tag_export', 'speaker tag export']`: saving a change to either shows "Import again below to apply the new …".
  - With `reads_ks: true`, a **Detect speakers** button calls `detectSpeakers` and shows the `summary` line; **Apply** merges `keys` into the editor JSON and saves through the existing save path (one `updateProject` call holding the merged config), and the re-import note appears.
  - `keys: {}` shows the summary and no Apply; `applies: false` shows `reason` and no Apply.
  - With `reads_ks: false` (a `.scn` project) there is no Detect speakers button.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/pages/settings/TextBoxPage.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** in `ParserSection`; a failed request uses the section's existing failure display.
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build && npm run lint`. Expected: PASS, lint at the three existing warnings.
- [ ] **Step 5: Docs:** `known-limits.md` gains "a `.ks` speaker read from a tag (`speaker_tag` with `speaker_tag_export: false`, or `speaker_tag_pattern`) is never written: those name boxes stay Japanese"; the master plan and `AGENTS.md` list the part as built, field check outstanding, with the spec's field-check steps; the spec's Status says built.
- [ ] **Step 6: Commit** `feat: Detect speakers on Settings > Text box` and `docs: record the .ks speaker detection part`.
