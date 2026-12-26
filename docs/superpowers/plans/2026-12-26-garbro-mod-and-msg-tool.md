# GARbro-Mod and msg-tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Extract with bundled tools tries GARbro-Mod, then msg-tool, then the tools we have now. Games that work today give the same scripts, byte for byte.

**Architecture:** GARbro-Mod's files replace GARbro's under the same names, so `garbro.py` keeps its commands. A new `app/msg_tool.py` holds the msg-tool command, reads its last output line, gives hashed files their names, and unpacks one archive for the BGI and Artemis readers. The Kirikiri chain gets one attempt before Cxdec_Tools and three stricter GARbro rules; BGI and Artemis get a fallback per archive.

**Tech Stack:** Python 3.12, standard library only, pytest. The msg-tool fork is Rust.

**Spec:** `docs/superpowers/specs/2026-12-26-garbro-mod-and-msg-tool-design.md`

## Global Constraints

- Work on branch `feat/garbro-mod-msg-tool` in its worktree. No merge, push, release or deploy without the owner's OK.
- Games, dumps and project databases are only read. No Install.
- The msg-tool exe reaches `main` only after its fork and source are public (GPL-3.0-or-later).
- Invented text only in tests. The repo is public.
- `<type>: <description>` commits. Lines up to 120 characters, functions under 50 lines, no new dependency.
- Command: `unpack --xp3-no-mdf-decompress --xp3-no-simple-crypt <archive> <folder>` (the two flags for Kirikiri only).
- Limits: 180 s for one archive (Kirikiri); free space 2.2 times the archive plus 1 GB (BGI, Artemis).
- Run tests from `backend/` with `/Users/spica/code/oss/game-translator/backend/.venv/bin/python -m pytest`.

## Review Focus

- An archive entry name GARbro prints in another spelling than the file it writes: the new "not written" rule must not fire on a game that works today. (Task 12, on all 18 projects)
- A game with two data archives where msg-tool reads only one: nothing of the readable one is imported alone. (Task 8)
- A msg-tool that hangs on every archive: the job still has time for Cxdec_Tools. (Task 8)
- An archive GARbro cannot list that is only images, for BGI: it is unpacked once, nothing is taken, and the log says so. (Task 9)
- A project whose msg-tool folder is missing (an old install): every engine works as today. (Tasks 8 and 9)

---

### Task 1: Documents

- [ ] The spec with the reviewed corrections, and this plan. Commit `docs: spec and plan for GARbro-Mod and msg-tool`.

### Task 2: The msg-tool fork, local only

Base `v0.4.0-alpha.3`. `utils::files::leaves_output_folder(name: &str) -> bool`, called for every name taken from an archive or script before it becomes an output path, in `unpack_archive` and `export_script`. `libsteamless` out. `CHANGES-TSUMUGI.md` with the date. A `tsumugi` build profile. Version `0.4.0-alpha.3-tsumugi.1`.

- [ ] Rust tests `names_that_leave_the_output_folder_are_refused`, `ordinary_names_are_kept`: RED, then GREEN.
- [ ] Source archive with `vendor/` and `.cargo/config.toml`; the exe is built from that archive, offline, on Windows.

### Task 3: Check the exe before anything is public

- [ ] `unsafe2.py`: crafted archives through `unpack` and `export`, data and script entries: no file outside the folder.
- [ ] The exe on the six Hxv4 games, `hpywkd` and `rearohx3-2`: same scripts as the projects hold.
- [ ] No `steamless` in the exe, no path of the build machine in it.
- [ ] Opus security review of the Rust change; CRITICAL and HIGH fixed. Then the local tag `v0.4.0-alpha.3-tsumugi.1`.

### Task 4: Public repos. Stop and ask the owner first

- [ ] `reAlpha39/msg-tool` (tag, exe, source archive) and `reAlpha39/GARbro` (untouched).

### Task 5: GARbro-Mod files

**Files:** `tools/GARbro/` (59 files plus licence texts), `tools/README.md`, `.gitattributes`, `backend/tests/test_bundled_tools.py`

- [ ] Test `test_garbro_console_is_bundled_with_its_license_and_provenance`: every file under `tools/GARbro/` has its SHA-256 line in `tools/README.md` and every such line has its file; no `*cab*` DLL; the config line `<loadFromRemoteSources enabled="true"/>`; the release commit in the README; a licence text for every library. RED, then swap the files, GREEN.
- [ ] Commit `feat: GARbro-Mod 1.0.2.3 in place of GARbro`.

### Task 6: msg-tool files

**Files:** `tools/msg-tool/{msg_tool.exe,COPYING,THIRD_PARTY_LICENSES.txt,CHANGES-TSUMUGI.md,names.txt.gz}`, `tools/README.md`, `.gitattributes`, `backend/tests/test_bundled_tools.py`

- [ ] `test_msg_tool_is_the_shareable_build_with_its_licenses`: hashes in the README, GPL-3 text in `COPYING`, no `steamless` in the exe, the fork's URL and tag and the source duty in the README.
- [ ] `test_the_names_list_holds_only_names_windows_allows`: 194,913 names, sorted and unique, none of `\ / : * ? " < > |` or a control character, none ending in a dot or space.
- [ ] Commit `feat: bundle msg-tool from our fork`.

### Task 7: `backend/app/msg_tool.py`

**Produces:**

```python
MSG_TOOL = "msg-tool/msg_tool.exe"
NAMES = "msg-tool/names.txt.gz"
LIMIT_S = 180
def unpack_command(settings: Settings, archive: Path, folder: Path, *flags: str) -> list[str]   # writes <folder>
KIRIKIRI_FLAGS = ("--xp3-no-mdf-decompress", "--xp3-no-simple-crypt")
def failed(returncode: int, lines: list[str], summary: dict | None = None) -> bool               # by the last line
def hashed_name(name: str) -> str                                                                # 64 hex digits
def name_hashed_files(settings: Settings, folder: Path) -> int                                   # how many were renamed
def unpack(settings: Settings, archive: Path, folder: Path, run: Run, log: Log) -> list[str] | None  # "/"-separated names
```

Also `app/core/proc.py` `ToolStillRunning(OSError)` (moved from `cxdec_extract._ToolStillRunning`, which stays as an alias), and `cxdec_extract._follow_tool` keeps msg-tool's last line in `lines` past `OUTPUT_LINES_KEPT`.

- [ ] Tests in `backend/tests/test_msg_tool.py`: `test_the_command_adds_an_extension_msg_tool_drops`, `test_errors_with_exit_code_0_are_a_failure`, `test_a_missing_last_line_is_a_failure`, `test_a_non_zero_exit_is_a_failure`, `test_a_clean_run_passes`, `test_only_ascii_letters_are_lower_cased_for_the_hash`, `test_hashed_files_get_their_names`, `test_a_taken_name_is_not_overwritten`, `test_a_missing_names_list_names_nothing`, `test_unpack_lists_every_file`, `test_unpack_needs_space`, `test_unpack_without_the_exe`, `test_unpack_when_windows_blocks_the_exe`, `test_unpack_lets_a_live_process_error_through`; in `test_cxdec_extract.py` `test_the_last_line_is_kept_past_the_line_cap`.
- [ ] Commit `feat: run msg-tool and read its result`.

### Task 8: The Kirikiri chain

**Files:** `backend/app/extract_attempts.py`, `backend/app/engines/kirikiri/adapter.py` (`names_hidden(names)`), `backend/app/extract_checks.py` (`unnamed_scenes_with_text(folder) -> tuple[int, int]`), `backend/tests/fake_msg_tool.py`, `backend/tests/test_msg_tool_chain.py`

- [ ] GARbro: `test_a_script_garbro_did_not_write_goes_on`, `test_an_error_as_garbros_last_line_goes_on`, `test_a_hidden_data_archive_beside_a_readable_patch_goes_on`.
- [ ] msg-tool: `test_msg_tool_passes_before_cxdec`, `test_ks_alone_does_not_pass`, `test_an_unnamed_scene_with_text_does_not_pass`, `test_an_unreadable_file_is_only_logged`, `test_one_bad_archive_fails_the_group`, `test_a_missing_exe_goes_on`, `test_a_blocked_exe_goes_on`, `test_a_timeout_goes_on_and_msg_tool_is_not_tried_again`, `test_stop_during_msg_tool`, `test_its_output_is_gone_before_cxdec_starts`, `test_only_the_last_line_is_logged`.
- [ ] Commit `feat: msg-tool before Cxdec_Tools for Kirikiri games`.

### Task 9: BGI and Artemis fallback

**Files:** both `extract.py`, `tests/engines/bgi/test_msg_tool_fallback.py`, `tests/engines/artemis/test_msg_tool_fallback.py`

- [ ] For each engine: `test_msg_tool_is_not_called_when_garbro_works`, `test_an_archive_garbro_cannot_list_comes_from_msg_tool`, `test_a_script_garbro_did_not_write_comes_from_msg_tool`, `test_an_archive_is_unpacked_once`, `test_both_tools_fail`, `test_too_little_space`, `test_missing_exe`, `test_blocked_exe`. BGI also `test_an_archive_whose_first_file_is_no_script`, `test_an_empty_file_is_unread`, `test_a_media_archive_garbro_cannot_list_is_skipped`; through the job, `test_stop_during_msg_tool` and `test_a_timeout_in_msg_tool_keeps_the_other_archives`.
- [ ] Commit `feat: msg-tool as the fallback for BGI and Artemis archives`.

### Task 10: The extract agent

- [ ] `test_instructions_name_msg_tool_for_visible_archives`, `test_api_instructions_name_msg_tool`, and `msgtool-out` in `LEFTOVERS`. Commit `feat: the extract agent may use msg-tool`.

### Task 11: Documents of the change

- [ ] `README.md`, `docs/architecture.md`, `docs/known-limits.md`. Commit `docs: GARbro-Mod and msg-tool`.

### Task 12: Checks before the merge

- [ ] Backend and frontend suites. The finished code on the Windows box: the fallback on `hpywkd` and `rearohx3-2` with everything the tools return compared, then all 18 projects: none loses or changes a script.
- [ ] Opus security review of the Python side.

### Task 13: Field check on a second server

- [ ] New projects for `jktm`, `dc5fl`, `daunyasan`, one BGI and one Artemis game: counts and hashes equal today's. Then `dc5fl` without the msg-tool exe.

### Task 14: Finish

- [ ] Status log, `AGENTS.md`, master plan. Ask about merge, push and deploy.
