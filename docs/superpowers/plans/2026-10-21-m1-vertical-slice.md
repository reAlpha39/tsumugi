# M1 Vertical Slice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first end-to-end agent-centric loop. Create a Kirikiri project and import its `.ks` scripts. "Run pipeline" drafts every line with an OpenAI-compatible API, checks it with QC, and auto-accepts the clean lines. The user handles only the Needs you queue, with a full grid for spot-checks. Then export, build, install and launch a patch. All of it sits behind LAN token auth.

**Architecture:**
- The backend is FastAPI with synchronous SQLAlchemy, using one SQLite file per project.
- Background jobs run in threads and report progress over SSE, which polls the job row.
- Script handling is pure Python: our own XP3 reader, plus a `.ks` parser that finds message regions and splices translations back in. Only patch packing and the descrambler shell out to the KirikiriTools exes.
- The frontend is a Vite React SPA served by FastAPI.

**Tech Stack:**
- Backend: Python 3.12+ (the dev box has 3.13), FastAPI, Uvicorn, SQLAlchemy 2.x, Pydantic 2, httpx, keyring, pytest. Exact pins are in Task 1.
- Frontend: Node 22.12+ (the dev box has 26), React 19, Vite 8, TypeScript 6, Tailwind CSS 4, lucide-react, @tanstack/react-virtual, react-router 8, Vitest 5 with jsdom, @testing-library/react, @testing-library/jest-dom, @testing-library/user-event, Playwright. Exact pins are in Tasks 21 and 27.

**Spec:** `docs/superpowers/specs/2026-10-21-game-translator-design.md`

**Scope:**
- **In this plan (M1):**
  - project creation without VNDB, import and re-import;
  - Run pipeline (the draft stage, then QC, then auto-acceptance) with its activity events, Pause, Resume and Stop;
  - the Run screen's live agent log (Decisions and Verbose);
  - the Needs you queue with the message window, and the All lines grid;
  - two QC rules (`TAG_PRESERVATION`, `EMPTY_TRANSLATION`);
  - export, build, install, uninstall, launch, settings and security.
- **Later plans:**
  - M2: the remaining QC rules, auto-fix, glossary, characters, translation memory, the revision diff UI.
  - M3: VNDB, Prompt Studio, the review and English-only fluency stages (keep, rewrite or flag; fluency with the cultural guard) with flags in the UI, the "flagged" filter in All lines, the Jobs view.
  - M4: `AgyRunner`.
- **Ordering change from the spec:** M0's checks become Task 28 here, because comparing our parser against VNTextPatch needs the parser to exist.

## Global Constraints

- **Target and tests:** the target is Windows 10/11. Backend tests must pass on any OS, so Windows-only tool calls are mocked in tests.
- **Subprocesses:** always argument lists, never `shell=True`.
- **UI:** it follows the spec's "Supervisor" design system (section 7, and the Stitch project "Game Translator — agent-centric"), using the tokens in Task 21:
  - IBM Plex Sans everywhere, and IBM Plex Mono only in `[[Tn]]` chips and the message window;
  - thin 1px rules instead of cards, and no shadows except popovers, no gradients, no emoji;
  - no robot or sparkle icons, sentence case, and status shown as shape plus word.
- **API keys:** stored only in keyring (service `GameTranslator`, username = runner name). Never in a DB, `settings.json`, a log or any API response.
- **Game folder:** original game files are never modified. The game folder only ever receives our `patch*.xp3` and `version.dll`, and only through host-only endpoints.
- **Lock invariant:** jobs never change `translation` on a `reviewed` or `approved` line unless `overwrite_reviewed=true`.
- **Revisions:** every change to `Line.translation` appends exactly one `Revision`.
- **Network:** the server binds to `0.0.0.0:8765` by default. Every `/api/*` route needs a session cookie, except `POST /api/session`. Every POST, PUT, PATCH and DELETE must carry an `Origin` whose `host:port` equals `Host` (Decision 16).
- **Commands:**
  - Backend steps run as `cd backend && .venv/bin/python -m pytest …`. The venv is `backend/.venv`, created in Task 1 with any Python 3.12 or newer (the dev box has `python3.13`). On Windows the interpreter is `.venv\Scripts\python`.
  - Frontend steps run as `cd frontend && npm …`.
  - Every commit step stages its files explicitly with `git add <files>`, then runs `git commit -m "…"`.
- **Paths:**
  - settings: `%APPDATA%\GameTranslator\settings.json`, overridable with env `GT_CONFIG_DIR`;
  - workspace: `%LOCALAPPDATA%\GameTranslator\workspace`, overridable with env `GT_WORKSPACE`;
  - non-Windows dev fallbacks: `~/.config/GameTranslator` and `~/.local/share/GameTranslator/workspace`.
- **Job defaults:** `chunk_size` 30, history 10 lines, preview 3 lines, `max_concurrency` 2, up to 5 HTTP attempts.
- **Project defaults (plan's call):** `chars_per_line` 60, `lines_per_box` 3. M0 tunes both.
- **Parser defaults (spec 4.2):**

  | Setting | Default |
  | :--- | :--- |
  | `boundary_tags` | `["p","cm","er"]` |
  | `skip_blocks` | `[["iscript","endscript"],["macro","endmacro"]]` |
  | `speaker_pattern` | `^【(.+?)】` |
  | `speaker_tag` | `null` |
  | `choice_pairs` | `[["link","endlink"]]` |
  | `text_attrs` | `[]` |
  | `tag_classes` | `{"keep":["voice","wait","playse","font","resetfont","l","p"],"reflow":["r"],"ruby":["ruby"]}`; unknown tags count as keep |

## Plan Decisions (not in the spec, settled here)

1. **Encryption check:** "decodes cleanly as CP932" is not enough, because Python's `cp932` decodes almost any byte sequence. A script counts as text only if it decodes and also contains no C0 control characters other than tab, CR and LF, no C1 characters (U+007F–U+009F), and no private-use characters (U+E000–U+F8FF).
2. **Message region:**
   - It starts at the first text token, or at a ruby-class tag directly before text, after the previous boundary. It ends at the end of the last text token before the next boundary.
   - Tags and command lines before the first text or after the last text stay outside the region, and are never touched by a splice.
   - `source_hash` is the SHA-1 of that span.
3. **Speaker in prefix form:** `speaker_span` is regex group 1. The body starts after the whole match plus any following spaces, tabs or line breaks.
4. **Speaker in tag form** (`speaker_tag = "name.text"`): the last such tag seen since the previous boundary gives the speaker, and its attribute value span is `speaker_span`. The tag stays outside the region.
5. **Boundaries:** a tag carrying a `text_attrs` attribute, or the opening tag of a `choice_pairs` pair, also closes the open message region. Attribute values starting with `&` are TJS expressions and are never translated.
6. **Quoting in attribute choices:**
   - The edit span includes the quotes.
   - If the translation contains the current delimiter, switch to the other quote character (`"` or `'`). If both appear, replace `"` with `”`.
   - An unquoted value gets `"` quotes when the translation contains whitespace or `]`.
7. **Leading tabs** on a line are ignored when deciding what kind of line it is (KAG3 behaviour). M0 verifies this.
8. **The patch is flat:** spliced scripts sit at the root of `patch.xp3` under their basename. Script basenames must be unique, or import fails with "duplicate script name".
9. **Archive precedence on import:**
   - Order: `data.xp3`, then other non-`patch*` archives alphabetically, then `patch.xp3`, `patch2.xp3`, `patch3.xp3` and so on, in numeric order.
   - For the same basename, the later archive wins.
   - Our own `installed_patch_name` is never read.
10. **Orphaned lines** get `ordinal = -id`, so they never collide with live `(file_id, ordinal)` pairs.
11. **Re-import moves** first set the affected ordinals to temporary negative values, then to their final values, which avoids unique-constraint conflicts.
12. **Translation cleanup on save** (`unmask`):
    - reflow tags and line breaks become a single space;
    - each literal `[` becomes `[[`;
    - repeated spaces collapse to one, and the ends are trimmed.
13. **M1 fields for later stages:** `Line.flags` and the full `AiResponse` table are created in M1 even though the review stage is M3. Resume and the draft note already depend on `AiResponse`, and human edits must already clear flags, so later plans need no schema migration.
14. **Sessions** are kept in memory, so a server restart logs everyone out. The token URL printed by `start.bat` logs them back in.
15. **Interrupted jobs:** when a project DB is opened, any job still `running`, `queued` or `paused` is set to `failed`, gets `finished_at`, and has `{"line_ids": [], "error": "server restarted"}` appended to its `log`. Every `Job.log` entry has exactly that shape: `{"line_ids": [int], "error": str}`. Re-running a draft job skips finished lines, because it only selects untranslated ones.
16. **Origin check (spec 8):** every POST, PUT, PATCH and DELETE must carry an `Origin` header whose `host:port` (`urlsplit(origin).netloc`, lowercased) equals the `Host` header (lowercased). A missing or different `Origin` gets `403 {"detail": "bad origin"}`. This includes `POST /api/session`. Browsers send `Origin` on these requests, and scripts must send it too.
17. **Extra files beyond the spec layout:**

    | File | Purpose |
    | :--- | :--- |
    | `app/projects.py` | project store |
    | `app/importer.py` | DB side of import |
    | `app/queries.py` | shared counts and the Needs you rule |
    | `app/patching.py` | export, build, install and launch orchestration |
    | `app/main_app.py` | app factory |
    | `app/api/session.py` | token exchange, session, token regeneration |
    | `app/translation/events.py` | `JobEvent` writing and pruning |
    | `app/core/tools.py` | tool lookup |
    | `app/core/secrets.py` | keyring |
    | `backend/frontend_stale.py` | `start.bat` helper: is the frontend build out of date |
18. **Fields the spec lacks:**
    - `Project.extracted_dir: str | None`: the extracted scripts folder for encrypted games.
    - `Project.installed_dll: bool`.
    - `Job.summary` (JSON).
    - `Job.finished_at: datetime | None`: written last by the worker, after acceptance. The live stream ends only once it is set, and elapsed time uses it.

## Review Focus

These are the five inputs most likely to break real use that no other task's tests cover. Each has a test pinned to the task that owns the code.

1. **LLM reply formatting:** fenced ```` ```json ```` blocks, prose around the JSON, extra or empty ids, newlines or `[r]` inside a translation. Expected: the valid entries are accepted, newlines and `[r]` become spaces, and wrapping recreates the breaks. Tests are in Tasks 5 and 15.
2. **Quote characters in a translated attribute choice** (`[select text="…"]`). Expected: the exported script re-parses to the same choice text. Test in Task 4.
3. **Re-import after our patch is installed.** Expected: our own `patchN.xp3` is never read back in as source. Test in Task 9.
4. **Game paths containing spaces and Japanese characters.** Expected: install, uninstall and launch work. Test in Task 18.
5. **XP3 variants:** the version-2 header, unknown top-level chunks such as `hnfn` and `eliF`, and files stored in several segments. Expected: all are read correctly. Test in Task 7.

---

### Task 1: Backend scaffold and settings

**Files:**
- Create:
  - `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/pytest.ini`
  - `backend/app/__init__.py`, `backend/app/core/__init__.py`, `backend/app/core/config.py`, `backend/app/core/secrets.py`
  - `backend/tests/__init__.py`, `backend/tests/conftest.py`
- Modify: `.gitignore` (it already exists, holding `.claude/worktrees/` and `.superpowers/`; append only)
- Test: `backend/tests/core/test_config.py`

**Interfaces:**
- Produces:
  - `RunnerConfig(BaseModel)` with fields `name: str`, `type: Literal["api"] = "api"`, `base_url: str`, `model: str`, `json_mode: bool = True`, `max_concurrency: int = 2` (ge 1, le 8), `timeout_s: float = 120`.
  - `Settings(BaseModel)` with fields `workspace_root: Path` (default `default_workspace()`), `bind_host: str = "0.0.0.0"`, `port: int = 8765`, `access_token: str = ""`, `runners: list[RunnerConfig] = []`, `locale_emulator_path: str | None = None`, `tool_dir: Path` (default `<repo>/tools`). A settings file holding only some keys loads, and the rest take their defaults.
  - Functions `config_dir() -> Path`, `default_workspace() -> Path`, `load_settings() -> Settings` (creates the file, and fills an empty token with `secrets.token_urlsafe(32)` and saves it), `save_settings(s: Settings) -> None`.
  - `app/core/secrets.py`: `set_key(runner: str, key: str) -> None`, `get_key(runner: str) -> str | None`, `delete_key(runner: str) -> None`.
  - The `isolated_env` fixture in `conftest.py`, autouse: it sets `GT_CONFIG_DIR` to exactly `tmp_path / "cfg"` and `GT_WORKSPACE` to exactly `tmp_path / "ws"`, and installs an in-memory keyring backend.
- Pinned dependencies (current stable releases, checked against PyPI):
  - `backend/requirements.txt`:

    ```
    fastapi==0.159.1
    starlette==1.9.0
    uvicorn==0.54.0
    sqlalchemy==2.1.6
    pydantic==2.14.1
    httpx==0.28.1
    keyring==25.7.0
    ```

  - `backend/requirements-dev.txt`: `-r requirements.txt` and `pytest==9.1.1`.
  - `backend/pytest.ini`, exactly as below. The filter silences only the Starlette 1.9 warning ``Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.`` (category `starlette.exceptions.StarletteDeprecationWarning`), so test output stays clean:

    ```ini
    [pytest]
    pythonpath = .
    testpaths = tests
    filterwarnings =
        ignore:Using `httpx` with `starlette.testclient` is deprecated:starlette.exceptions.StarletteDeprecationWarning
    ```

- [ ] **Step 0: Create the venv.** Write `requirements.txt`, `requirements-dev.txt` and `pytest.ini` as above. Then run `cd backend && python3.13 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt`. Any Python 3.12 or newer works; the dev box has `python3.13`. On Windows use `py -3 -m venv .venv` and `.venv\Scripts\python`.
- [ ] **Step 1: Write the failing tests**

```python
def test_load_creates_file_with_token_and_defaults():
    s = load_settings()
    assert (config_dir() / "settings.json").exists()
    assert len(s.access_token) >= 40
    assert s.bind_host == "0.0.0.0" and s.port == 8765
    assert load_settings().access_token == s.access_token  # persisted

def test_workspace_env_override(tmp_path):
    assert default_workspace() == tmp_path / "ws"

def test_keys_never_written_to_settings():
    s = load_settings()
    save_settings(s.model_copy(update={"runners": [RunnerConfig(name="local", base_url="http://x/v1", model="m")]}))
    set_key("local", "sk-secret")
    assert get_key("local") == "sk-secret"
    assert "sk-secret" not in (config_dir() / "settings.json").read_text(encoding="utf-8")
    delete_key("local")
    assert get_key("local") is None
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/core/test_config.py -v`. Expected: FAIL (import error).
- [ ] **Step 3: Implement** `config.py` and `secrets.py` as specified in Interfaces. Settings JSON is written as UTF-8 with `model_dump_json(indent=2)`. Append these lines to the existing root `.gitignore`, keeping its current lines: `.venv/`, `__pycache__/`, `frontend/node_modules/`, `frontend/dist/` and `*.db`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS, with no warnings summary.
- [ ] **Step 5: Commit** with `git add .gitignore backend/requirements.txt backend/requirements-dev.txt backend/pytest.ini backend/app backend/tests && git commit -m "feat: backend scaffold and settings"`.

### Task 2: App factory and LAN security

**Files:**
- Create: `backend/app/main_app.py`, `backend/app/core/security.py`, `backend/app/api/__init__.py`, `backend/app/api/session.py`
- Modify: `backend/tests/conftest.py`
- Test: `backend/tests/core/test_security.py`

**Interfaces:**
- Consumes (Task 1): `Settings`, `load_settings`, `save_settings`.
- Produces:
  - `create_app(settings: Settings) -> FastAPI`. It sets `app.state.settings`, `app.state.sessions: set[str]` and `app.state.settings_lock: threading.Lock`. It serves `frontend/dist` (if present) at `/`, with an SPA fallback to `index.html` and no session needed.
  - `security.py`:
    - `host_allowed(host_header: str) -> bool`: true for an IP literal, `localhost`, or `socket.gethostname()` (case-insensitive), with any port.
    - `require_session(request) -> None` (a dependency; `401` if the `gt_session` cookie isn't in `app.state.sessions`).
    - `require_host(request) -> None` (a dependency; `403 {"detail":"host only"}` unless `request.client.host` is `127.0.0.1` or `::1`).
    - `is_host(request) -> bool`.
    - An HTTP middleware that rejects a disallowed `Host` with `400`. On POST, PUT, PATCH and DELETE it rejects a missing `Origin`, or one whose `host:port` differs from `Host`, with `403 {"detail": "bad origin"}` (Decision 16, spec 8). That includes `POST /api/session`.
  - Routes, all in `api/session.py`:
    - `POST /api/session {token}`: `204` and sets a cookie (`gt_session`, HttpOnly, SameSite=Strict, Path=/), or `401`. Uses `secrets.compare_digest`.
    - `GET /api/session` returns `{"is_host": bool}`.
    - `POST /api/settings/token/regenerate` (host-only) returns `{"token": str}`, saves the new token and clears all sessions.
  - Fixtures (`BASE = "http://127.0.0.1:8765"`):
    - `client`: a `TestClient(app, base_url=BASE, client=("127.0.0.1", 50000), headers={"Origin": BASE})`, already logged in. Later tasks send every state-changing request through `client` or `lan_client`, so they always carry a matching `Origin`.
    - `lan_client`: the same app, with `client=("192.168.1.20", 50000)` and the same `base_url` and `Origin` header, also logged in.
    - `app`: `create_app(load_settings())`, the app under test.

- [ ] **Step 1: Write the failing tests**

```python
BASE = "http://127.0.0.1:8765"

def fresh(app):  # not logged in, sends a matching Origin
    return TestClient(app, base_url=BASE, headers={"Origin": BASE})

def test_api_requires_session(app):
    assert fresh(app).get("/api/session").status_code == 401

def test_wrong_token_rejected(app):
    assert fresh(app).post("/api/session", json={"token": "nope"}).status_code == 401

def test_post_without_origin_rejected(app):  # spec 8: state-changing requests must carry an Origin
    c = TestClient(app, base_url=BASE)
    r = c.post("/api/session", json={"token": app.state.settings.access_token})
    assert r.status_code == 403 and r.json() == {"detail": "bad origin"}

def test_token_exchange_sets_strict_httponly_cookie(app):
    c = fresh(app)
    r = c.post("/api/session", json={"token": app.state.settings.access_token})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/session").json() == {"is_host": False}  # testclient host is not loopback

@pytest.mark.parametrize("host", ["evil.example.com", "attacker.test:8765"])
def test_hostname_host_header_rejected(client, host):
    assert client.get("/api/session", headers={"host": host}).status_code == 400

def test_ip_and_localhost_hosts_allowed(client):
    for host in ["127.0.0.1:8765", "192.168.1.5:8765", "localhost:8765", "[::1]:8765"]:
        assert client.get("/api/session", headers={"host": host}).status_code == 200

def test_origin_mismatch_rejected(client):
    r = client.post("/api/settings/token/regenerate", headers={"origin": "http://evil.example.com"})
    assert r.status_code == 403

def test_host_only_forbidden_for_lan(lan_client):
    assert lan_client.post("/api/settings/token/regenerate").status_code == 403

def test_regenerate_token_ends_sessions(client, lan_client):
    r = client.post("/api/settings/token/regenerate")
    assert r.status_code == 200 and r.json()["token"]
    assert lan_client.get("/api/session").status_code == 401
    assert client.get("/api/session").status_code == 401
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/core/test_security.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `security.py`, `api/session.py` and `create_app`, as in Interfaces. Use `ipaddress.ip_address` on the host part, stripping `[...]` for IPv6.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/main_app.py backend/app/core/security.py backend/app/api/__init__.py backend/app/api/session.py backend/tests/conftest.py backend/tests/core/test_security.py && git commit -m "feat: LAN token auth, host checks, host-only guard"`.

### Task 3: `.ks` decoding and tokenizer

**Files:**
- Create: `backend/app/engines/__init__.py`, `backend/app/engines/kirikiri/__init__.py`, `backend/app/engines/kirikiri/ks_parser.py`, `backend/tests/fixtures.py`
- Test: `backend/tests/engines/test_ks_tokenize.py`

**Interfaces:**
- Produces, in `ks_parser.py`:
  - Errors: `NotText(Exception)`; `ParseError(Exception)` with attributes `line_no: int` (1-based) and `reason: str`.
  - `decode_script(data: bytes) -> tuple[str, str]`:
    - a `FF FE` BOM decodes as UTF-16 LE (BOM stripped) and returns `"utf-16"`;
    - an `EF BB BF` BOM decodes as `"utf-8-sig"`;
    - anything else decodes as strict `"cp932"`.
    - It raises `NotText` on a decode error or when `looks_like_text` is false.
  - `looks_like_text(text: str) -> bool` (Decision 1). `encode_utf16(text: str) -> bytes` returns the BOM plus UTF-16 LE.
  - `ParserConfig`, a frozen dataclass with the Global Constraints defaults (list and dict fields use `default_factory`), plus `from_dict(d: dict) -> ParserConfig` and `to_dict() -> dict`.
    - `from_dict`: missing keys take their defaults.
    - It raises `ValueError` naming the key for an unknown key, or for a value of the wrong type.
    - Accepted types:
      - `boundary_tags` and `text_attrs`: list of str;
      - `skip_blocks` and `choice_pairs`: list of 2-item lists of str;
      - `speaker_pattern`: str that compiles with `re.compile`;
      - `speaker_tag`: str or None;
      - `tag_classes`: dict whose keys are among `keep`, `reflow`, `ruby`, each a list of str.
    - Task 12 relies on this to return `422` for a bad `parser_config`.
  - `Attr(name: str, value: str, start: int, end: int, quote: str | None)`: `start` and `end` span the value including its quotes; `value` excludes them.
  - `Token(kind, start, end, name="", attrs=(), value="")`, where `kind` is one of `"text"`, `"tag"`, `"cmd"`, `"comment"`, `"newline"`, `"label"`, `"skip"`. For text, `value` is the unescaped text; `start` and `end` are offsets into the decoded string.
  - `tokenize(text: str, config: ParserConfig, at_line_start: bool = True) -> list[Token]`.
- `tests/fixtures.py`:
  - `SAMPLE_KS: str`, the lines below joined with `"\r\n"` plus a trailing `"\r\n"`. Line 19 starts with a TAB.
  - `SAMPLE_CONFIG = ParserConfig.from_dict({"speaker_tag": "name.text", "text_attrs": ["select.text"]})`.
  - `ks_bytes(text: str, encoding: Literal["utf-16","cp932"]) -> bytes`.

```
;コメント
*start|開始
[cm]
【セイバー】
@voice storage="s01"
「シロウ、下がって！」[p]
夜の[ruby text="せい"]聖杯戦争が始まる。[r]
もう戻れない。[l][p]
[link target=*a]戦う[endlink][r]
[link target=*b]逃げる[endlink]
[s]
*a
[iscript]
var x = "[p]テキスト";
[endscript]
[name text="リン"]
「待ちなさい」[p]
[select text="はい" target=*c]
	「[[括弧]」[p]
```

**Tokenizer rules** (an algorithm the signature doesn't determine):

| Input | Token |
| :--- | :--- |
| Line start, ignoring leading TABs, `;` | `comment` to end of line |
| Line start, ignoring leading TABs, `*` | `label` to end of line |
| Line start, ignoring leading TABs, `@` | `cmd`; the name and attributes are parsed like a tag body, to end of line |
| `[[` | text `[` |
| `[` | a `tag` up to the matching `]` |
| A line break (`\r\n`, `\n` or `\r`) | one `newline` token |
| Anything else | text |

- **Inside a tag:** the name runs until whitespace or `]`. An attribute is `name=value`, with the value quoted by `"` or `'`, or unquoted up to whitespace or `]`. A bare `name` is a flag with value `""`. A `]` inside quotes doesn't close the tag. A line break or end of file before the closing `]` raises `ParseError("unclosed tag")`.
- **Skip blocks:** when a tag or cmd named as a `skip_blocks` start appears, everything up to and including the matching end (`[endscript]` or a line starting `@endscript`) becomes one `skip` token. A missing end raises `ParseError("unclosed <name> block")`.

- [ ] **Step 1: Write the failing tests**

```python
def test_decode_utf16_cp932_and_reject_binary():
    assert decode_script(ks_bytes(SAMPLE_KS, "utf-16")) == (SAMPLE_KS, "utf-16")
    assert decode_script(ks_bytes(SAMPLE_KS, "cp932")) == (SAMPLE_KS, "cp932")
    with pytest.raises(NotText):
        decode_script(bytes(range(256)) * 4)

def test_decode_utf8_bom():  # spec 11: UTF-8 input
    assert decode_script(b"\xef\xbb\xbf" + "あ[p]\r\n".encode("utf-8")) == ("あ[p]\r\n", "utf-8-sig")

def test_encode_utf16_has_bom():
    assert encode_utf16("a") == b"\xff\xfea\x00"

def test_from_dict_defaults_and_validation():
    assert ParserConfig.from_dict({}) == ParserConfig()
    assert ParserConfig.from_dict(SAMPLE_CONFIG.to_dict()) == SAMPLE_CONFIG
    for bad in [{"boundary_tags": 5}, {"boundary_tags": ["p", 3]}, {"speaker_pattern": "("}, {"unknown": 1}]:
        with pytest.raises(ValueError):
            ParserConfig.from_dict(bad)

def kinds(text, **cfg):
    return [(t.kind, t.name or t.value) for t in tokenize(text, ParserConfig.from_dict(cfg)) if t.kind != "newline"]

def test_line_kinds_and_escape():
    assert kinds(";c\n*lab|t\n@voice storage=\"s\"\n\t「[[x]」") == [
        ("comment", ""), ("label", ""), ("cmd", "voice"), ("text", "「[x]」")]

def test_tag_attrs_quotes_and_bracket_in_quotes():
    tag = tokenize('[link target=*a hint="a]b" flag]', ParserConfig())[0]
    assert tag.name == "link"
    assert [(a.name, a.value, a.quote) for a in tag.attrs] == [("target", "*a", None), ("hint", "a]b", '"'), ("flag", "", None)]

def test_skip_block_is_one_token():
    toks = tokenize('[iscript]\nvar x = "[p";\n[endscript]\nあ', ParserConfig())
    assert [t.kind for t in toks if t.kind != "newline"] == ["skip", "text"]

def test_unclosed_tag_reports_line():
    with pytest.raises(ParseError) as e:
        tokenize("あ\nい[voice storage=x\nう", ParserConfig())
    assert e.value.line_no == 2 and "unclosed tag" in e.value.reason

def test_at_line_start_false_treats_at_as_text():
    assert tokenize("@mail", ParserConfig(), at_line_start=False)[0].kind == "text"
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_ks_tokenize.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the functions above in `ks_parser.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/__init__.py backend/app/engines/kirikiri/__init__.py backend/app/engines/kirikiri/ks_parser.py backend/tests/fixtures.py backend/tests/engines/test_ks_tokenize.py && git commit -m "feat: ks decoding and tokenizer"`.

### Task 4: Message regions, speakers, choices and splicing

**Files:**
- Modify: `backend/app/engines/kirikiri/ks_parser.py`
- Test: `backend/tests/engines/test_ks_regions.py`

**Interfaces:**
- Consumes (Task 3): `tokenize`, `ParserConfig`, `decode_script`, `encode_utf16`.
- Produces:
  - `Region`, a frozen dataclass with fields:
    - `ordinal: int`, `kind: Literal["message","choice_pair","attr"]`, `line_type: Literal["dialogue","narration","choice"]`;
    - `start: int`, `end: int` (absolute span in the decoded text), `raw: str` (equal to `text[start:end]`). For `attr` regions the span is the attribute value including its quotes, so `source_hash` covers the quotes;
    - `speaker_raw: str | None`, `speaker_span: tuple[int, int] | None`. The span covers the name only: regex group 1, or the tag attribute value without its quotes;
    - `body_start: int`, `body_raw: str`. For `message` and `choice_pair` regions, `body_raw == text[body_start:end]`. For `attr` regions, `body_start` is just past the opening quote and `body_raw` is the unquoted value;
    - `quote: str | None` (the attribute's quote character, `attr` regions only).
  - Property `Region.source_hash`, the SHA-1 hex digest of `raw`.
  - `parse(text: str, config: ParserConfig) -> list[Region]`, ordered by position, with `ordinal` numbered 0..n−1.
  - `Edit`, a frozen dataclass: `source_hash: str`, `speaker: str | None`, `body: str`.
  - `StaleRegion(Exception)` with attribute `ordinal`.
  - `render_script(data: bytes, config: ParserConfig, edits: dict[int, Edit]) -> bytes`:
    - with empty `edits`, it returns `data` unchanged;
    - otherwise it decodes, parses, and checks each edited region's `source_hash`, raising `StaleRegion` on a mismatch;
    - it applies the speaker edit (replacing `speaker_span`, when `speaker` is set) and the body edit (replacing `[body_start, end)`; for `attr` regions it replaces the quoted span and requotes per Decision 6), from the end of the file backwards;
    - it returns `encode_utf16(new_text)`.
- Region rules: Decisions 2–5. Boundaries are the `boundary_tags` (as tags or cmds), labels, skip tokens, choice-pair openers, tags carrying a `text_attrs` attribute, and end of file.

- [ ] **Step 1: Write the failing tests**

```python
def regions():
    return parse(SAMPLE_KS, SAMPLE_CONFIG)

def test_sample_regions():
    r = regions()
    assert [(x.line_type, x.speaker_raw) for x in r] == [
        ("dialogue", "セイバー"), ("narration", None), ("choice", None), ("choice", None),
        ("dialogue", "リン"), ("choice", None), ("narration", None)]
    assert r[0].raw == '【セイバー】\r\n@voice storage="s01"\r\n「シロウ、下がって！」'
    assert r[0].body_raw == '@voice storage="s01"\r\n「シロウ、下がって！」'
    assert r[1].raw == '夜の[ruby text="せい"]聖杯戦争が始まる。[r]\r\nもう戻れない。'
    assert [r[2].body_raw, r[3].body_raw, r[5].body_raw] == ["戦う", "逃げる", "はい"]
    assert r[4].raw == "「待ちなさい」"
    assert r[6].raw == "「[[括弧]」"

def test_default_config_ignores_name_tag_and_select():
    r = parse(SAMPLE_KS, ParserConfig())
    assert len(r) == 6 and r[4].speaker_raw is None

def test_render_with_every_region_unchanged_reproduces_text():  # spec 11: splice identity
    edits = {x.ordinal: Edit(x.source_hash, x.speaker_raw, x.body_raw) for x in regions()}
    out, enc = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert enc == "utf-16" and out == SAMPLE_KS

def test_render_preserves_everything_outside_edited_regions():  # spec 11: CRLF preserved outside regions
    r = regions()
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, {2: Edit(r[2].source_hash, None, "Fight")}))
    assert out == SAMPLE_KS.replace("戦う", "Fight")

def test_render_without_edits_returns_original_bytes():
    data = ks_bytes(SAMPLE_KS, "cp932")
    assert render_script(data, SAMPLE_CONFIG, {}) == data

def test_render_replaces_speaker_and_body_only():
    r = regions()
    edits = {0: Edit(r[0].source_hash, "Saber", '[voice storage="s01"]"Shirou, get back!"'),
             1: Edit(r[1].source_hash, None, "The war begins.[r]No turning back.")}
    out, enc = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert enc == "utf-16"
    assert '【Saber】\r\n[voice storage="s01"]"Shirou, get back!"[p]' in out
    assert "The war begins.[r]No turning back.[l][p]" in out
    assert out.count("戦う") == 1  # untouched regions unchanged

def test_stale_hash_raises():
    with pytest.raises(StaleRegion):
        render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, {0: Edit("0" * 40, None, "x")})

@pytest.mark.parametrize("translation", ['Say "yes"', "It's \"fine\"", "Yes it is"])
def test_attr_choice_requoting_reparses(translation):  # Review Focus 2
    r = regions()
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, {5: Edit(r[5].source_hash, None, translation)}))
    got = parse(out, SAMPLE_CONFIG)[5].body_raw
    assert got == translation or got == translation.replace('"', "”")
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_ks_regions.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `parse`, `Edit`, `StaleRegion` and `render_script` in `ks_parser.py`, per Interfaces and Decisions 2–6.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/kirikiri/ks_parser.py backend/tests/engines/test_ks_regions.py && git commit -m "feat: ks message regions and splice export"`.

### Task 5: Tag masking

**Files:**
- Create: `backend/app/engines/kirikiri/tags.py`
- Test: `backend/tests/engines/test_tags.py`

**Interfaces:**
- Consumes (Tasks 3–4): `tokenize`, `ParserConfig.tag_classes`, `SAMPLE_KS` regions.
- Source bodies are tokenized with `at_line_start=True`. A region body starts at a line start or right after a speaker prefix, so a body starting with `@` is a command line (r0's `@voice storage="s01"`).
- Produces:
  - `classify(name: str, config) -> Literal["keep","reflow","ruby"]` (unknown names count as keep).
  - `Masked`, a frozen dataclass: `view: str`, `tags: tuple[str, ...]`. Each `tags[n]` is the inline form of placeholder n; a `@x y` cmd becomes `[x y]`.
  - `mask(raw: str, config) -> Masked`. It tokenizes with `at_line_start=True`, and:
    - keep tags and cmds become `[[Tn]]`;
    - reflow tags, line breaks and comments are removed;
    - a ruby tag combined with the next character becomes `Y《X》`;
    - escaped `[[` text becomes `[`.
  - `unmask(view: str, masked: Masked) -> str`. Known `[[Tn]]` become `tags[n]`. Unknown placeholders stay literal text, so their `[` are escaped like any other literal `[`: `[[T5]]` becomes `[[[[T5]]`. Cleanup follows Decision 12.
  - `mask_translation(translation: str, masked: Masked) -> str`: the inverse view for the grid. Each occurrence of a `tags[n]` inline text becomes `[[Tn]]`, and `[[` becomes `[`. Replace the tags with sentinels first, then unescape `[[`, then turn the sentinels into `[[Tn]]`, so placeholders are never unescaped.
  - `keep_tags(raw: str, config, at_line_start: bool = True) -> collections.Counter[str]`: a multiset of the inline forms of keep-class tags and cmds. Source bodies use the default `True`. Translations pass `False`, because they hold only inline `[tag]` forms.
  - `stray_placeholders(raw: str) -> list[str]`: every `[[Tn]]` match (regex `\[\[T\d+\]\]`) left in a raw translation, in order.

- [ ] **Step 1: Write the failing tests**

```python
def test_mask_sample_bodies():
    r = parse(SAMPLE_KS, SAMPLE_CONFIG)
    m0 = mask(r[0].body_raw, SAMPLE_CONFIG)
    assert m0 == Masked('[[T0]]「シロウ、下がって！」', ('[voice storage="s01"]',))
    assert mask(r[1].body_raw, SAMPLE_CONFIG).view == "夜の聖《せい》杯戦争が始まる。もう戻れない。"
    assert mask(r[6].body_raw, SAMPLE_CONFIG).view == "「[括弧]」"

def test_unmask_restores_tags_and_escapes_brackets():
    m = Masked('[[T0]]「x」', ('[voice storage="s01"]',))
    assert unmask('[[T0]]"Shirou [sic], get back!"', m) == '[voice storage="s01"]"Shirou [[sic], get back!"'

def test_unmask_keeps_unknown_placeholder_literal():
    m = Masked("[[T0]]x", ("[voice a]",))
    raw = unmask("[[T0]]hi [[T5]]", m)
    assert raw == "[voice a]hi [[[[T5]]" and stray_placeholders(raw) == ["[[T5]]"]
    assert mask_translation(raw, m) == "[[T0]]hi [[T5]]"

def test_unmask_cleans_llm_line_breaks():  # Review Focus 1
    m = Masked("x", ())
    assert unmask("The war\nbegins.[r]  No  turning back. ", m) == "The war begins. No turning back."

def test_mask_translation_round_trip():
    m = Masked('[[T0]]x', ('[voice storage="s01"]',))
    raw = unmask('[[T0]]"Hi [there]"', m)
    assert mask_translation(raw, m) == '[[T0]]"Hi [there]"'

def test_keep_tags_normalizes_cmd_to_inline():
    assert keep_tags('@voice storage="s01"\r\n「x」[r]', SAMPLE_CONFIG) == Counter({'[voice storage="s01"]': 1})

def test_keep_tags_translation_at_sign_is_text():
    assert keep_tags("@home is here", SAMPLE_CONFIG, at_line_start=False) == Counter()
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_tags.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `tags.py` per Interfaces.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/kirikiri/tags.py backend/tests/engines/test_tags.py && git commit -m "feat: tag masking view"`.

### Task 6: Word wrap

**Files:**
- Create: `backend/app/wrap.py`
- Test: `backend/tests/test_wrap.py`

**Interfaces:**
- Produces:
  - `visible_len(s: str) -> int`: tags count as 0 width, and `[[` counts as 1.
  - `wrap_lines(text: str, width: int) -> list[str]`: greedy wrap on spaces. Tags stay attached to their neighbouring word. A word wider than `width` sits alone on its own line, unsplit.
  - `wrap_for_export(text: str, width: int) -> str`: `"[r]".join(wrap_lines(...))`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tags_zero_width():
    assert wrap_lines("[voice a]Hello there general Kenobi", 11) == ["[voice a]Hello there", "general", "Kenobi"]

def test_long_word_not_split():
    assert wrap_lines("a supercalifragilistic b", 5) == ["a", "supercalifragilistic", "b"]

def test_export_joins_with_r():
    assert wrap_for_export("The Holy Grail War begins tonight. There is no turning back.", 30) == \
        "The Holy Grail War begins[r]tonight. There is no turning[r]back."

def test_escaped_bracket_counts_one():
    assert visible_len("[[x]") == 3
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_wrap.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `wrap.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/test_wrap.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/wrap.py backend/tests/test_wrap.py && git commit -m "feat: tag-aware word wrap"`.

### Task 7: XP3 reader

**Files:**
- Create: `backend/app/engines/kirikiri/xp3_reader.py`, `backend/tests/helpers/__init__.py`, `backend/tests/helpers/xp3.py`
- Test: `backend/tests/engines/test_xp3_reader.py`

**Interfaces:**
- Produces:
  - `Xp3Segment(compressed: bool, offset: int, orig_size: int, packed_size: int)`, `Xp3Entry(name: str, segments: tuple[Xp3Segment, ...])` (`name` uses `/` separators), `Xp3FormatError(Exception)`.
  - `read_index(path: Path) -> list[Xp3Entry]` and `read_entry(path: Path, entry: Xp3Entry) -> bytes`.
- Test helper: `write_xp3(path, files: dict[str, bytes | list[bytes]], *, v2_header=False, compress_index=True, extra_chunks: dict[bytes, bytes] | None = None) -> None`.
  - A `list[bytes]` value writes one segment per element, with even-numbered segments zlib-compressed.
  - `extra_chunks` are written as top-level index chunks after the `File` chunks.
- **Format** (all little-endian; the reader and the test writer follow it exactly):

  1. **Header:** the magic `b"XP3\r\n \n\x1a\x8b\x67\x01"`, then a u64 `index_offset`.
  2. **Version-2 header:** if `index_offset == 0x17`, seek to `0x17`, then read u8 `0x80`, u64 (ignored) and u64 `index_offset`. The v2 writer puts u32 `1` at offset 19.
  3. **Index block** at `index_offset`:
     - u8 `0` means a raw index: u64 `size`, then `size` bytes;
     - u8 `1` means a zlib index: u64 `packed`, u64 `size`, then `packed` bytes.
  4. **Chunks:** the index is a run of chunks, each a 4-byte name, a u64 size and a body. A `File` chunk's body holds sub-chunks with the same framing:

     | Sub-chunk | Contents |
     | :--- | :--- |
     | `info` | u32 flags, u64 orig, u64 packed, u16 `name_len`, then the UTF-16 LE name (`name_len` code units) |
     | `segm` | repeated 28-byte records: u32 flags (bit 0 = zlib), u64 offset, u64 orig, u64 packed |
     | `adlr` | u32 checksum |

     Unknown chunk names are skipped by their size, at both levels.
  5. **Errors:** a bad magic or a truncated read raises `Xp3FormatError`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("v2", [False, True])
def test_roundtrip_files(tmp_path, v2):
    p = tmp_path / "data.xp3"
    write_xp3(p, {"scenario/first.ks": b"abc", "image/bg.png": b"\x89PNG"}, v2_header=v2)
    entries = {e.name: e for e in read_index(p)}
    assert read_entry(p, entries["scenario/first.ks"]) == b"abc"

def test_multi_segment_and_unknown_chunks(tmp_path):  # Review Focus 5
    p = tmp_path / "data.xp3"
    write_xp3(p, {"a.ks": [b"hello ", b"world"]}, extra_chunks={b"hnfn": b"\x00" * 12, b"eliF": b"zz"})
    (e,) = read_index(p)
    assert len(e.segments) == 2 and read_entry(p, e) == b"hello world"

def test_raw_index(tmp_path):
    p = tmp_path / "d.xp3"
    write_xp3(p, {"a.ks": b"x"}, compress_index=False)
    assert [e.name for e in read_index(p)] == ["a.ks"]

def test_bad_magic(tmp_path):
    p = tmp_path / "d.xp3"; p.write_bytes(b"NOTXP3" * 10)
    with pytest.raises(Xp3FormatError):
        read_index(p)
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_xp3_reader.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `xp3_reader.py` and `tests/helpers/xp3.py` per the format.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/kirikiri/xp3_reader.py backend/tests/helpers/__init__.py backend/tests/helpers/xp3.py backend/tests/engines/test_xp3_reader.py && git commit -m "feat: unencrypted XP3 reader"`.

### Task 8: Database models and project store

**Files:**
- Create:
  - `backend/app/db/__init__.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/projects.py`
  - `backend/app/translation/__init__.py`, `backend/app/translation/prompt.py` (holding only `DEFAULT_TEMPLATES` for now; Task 14 fills it in)
- Test: `backend/tests/test_projects_store.py`

**Interfaces:**
- Consumes (Task 1): `Settings`.
- Produces:
  - SQLAlchemy 2 declarative models, as in spec 3:
    - **Project**: every spec field, plus `installed_dll: bool` (default False) and `extracted_dir: str | None` (Decision 18). `chars_per_line` defaults to 60, `lines_per_box` to 3, `parser_config` and `stage_runners` to `{}`, and `style_guide` to `""`.
    - **ScriptFile**, as in the spec.
    - **Line**: as in the spec, with `UniqueConstraint(file_id, ordinal)`; `status` defaults to `"untranslated"`, `qc_status` to `"clean"`, and `qc_issues`/`qc_ignored` to `[]`.
    - **Line** also gets `flags` (JSON, default `[]`).
    - **Revision** and **PromptTemplate**, as in the spec.
    - **Job**: as in the spec, plus `finished_at: datetime | None` (Decision 18).
      - `options` and `summary` are JSON objects (default `{}`).
      - `log` is a JSON list (default `[]`) whose entries are always `{"line_ids": [int], "error": str}`.
      - The status values include `paused`.
    - **JobEvent**: as in the spec, with an index on `(job_id, id)`.
    - **AiResponse**: as in the spec, with an index on `(job_id, line_id)`.
    - Character and GlossaryEntry wait until M2.
  - JSON columns are declared as `MutableDict.as_mutable(JSON)` (for objects) and `MutableList.as_mutable(JSON)` (for lists), so in-place changes such as `job.log.append(...)` are saved. Timestamps use `datetime.now(UTC)`, not the deprecated `utcnow()`, so test output stays clean.
  - `db/session.py`: `open_db(db_path: Path) -> sessionmaker[Session]`.
    - It is cached per path and returns `sessionmaker(engine, expire_on_commit=False)`, so fixtures can hand out loaded rows after their session closes.
    - It uses `check_same_thread=False`, runs the pragmas `journal_mode=WAL` and `foreign_keys=ON`, and calls `create_all`.
    - It applies Decision 15: jobs that are `running`, `queued` or `paused` become `failed`, get `finished_at`, and have `{"line_ids": [], "error": "server restarted"}` appended to `log`.
  - `projects.py`:
    - `slugify(title: str) -> str`: lowercase ASCII, non-alphanumerics become `-`; empty becomes `"project"`; the result matches `^[a-z0-9][a-z0-9-]{0,63}$`.
    - `ProjectContext`, a frozen dataclass: `slug: str`, `dir: Path`, `Session: sessionmaker`.
    - `create_project(settings, *, title: str, game_path: Path, extracted_dir: Path | None, game_exe: str | None) -> ProjectContext`.
      - It creates `<ws>/<slug>/` (adding `-2`, `-3`… on collision) and the Project row, storing `game_path`, `extracted_dir` and `game_exe`.
      - It seeds the default draft PromptTemplate from `DEFAULT_TEMPLATES["draft"]`.
      - It validates: `game_path` is an existing folder; `extracted_dir` is an existing folder or None; `game_exe` resolves inside `game_path`. A failure raises `ValueError` with a message.
    - `open_project(settings, slug) -> ProjectContext`: raises `KeyError` if the folder or DB is missing, or if the slug fails validation.
    - `list_projects(settings) -> list[Project]`, sorted by slug.
    - `parser_config(project) -> ParserConfig`.

- [ ] **Step 1: Write the failing tests**

```python
def test_create_and_list(tmp_path):
    game = tmp_path / "ゲーム フォルダ"; game.mkdir(); (game / "game.exe").write_bytes(b"MZ")
    s = load_settings()
    a = create_project(s, title="Fate/stay night", game_path=game, extracted_dir=None, game_exe="game.exe")
    b = create_project(s, title="Fate/stay night", game_path=game, extracted_dir=None, game_exe=None)
    assert (a.slug, b.slug) == ("fate-stay-night", "fate-stay-night-2")
    assert [p.id for p in list_projects(s)] == ["fate-stay-night", "fate-stay-night-2"]
    with a.Session() as db:
        assert db.query(PromptTemplate).filter_by(stage="draft", is_active=True).count() == 1

def test_slug_for_japanese_title(tmp_path):
    assert slugify("月姫") == "project"

def test_exe_outside_game_rejected(tmp_path):
    game = tmp_path / "g"; game.mkdir()
    with pytest.raises(ValueError):
        create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe="../evil.exe")

def test_extracted_dir_stored(tmp_path):
    game = tmp_path / "g"; game.mkdir(); ext = tmp_path / "ext"; ext.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=ext, game_exe=None)
    with ctx.Session() as db:
        assert db.query(Project).one().extracted_dir == str(ext)

def test_open_rejects_traversal():
    with pytest.raises(KeyError):
        open_project(load_settings(), "../x")

def test_stale_running_job_marked_failed(tmp_path):
    game = tmp_path / "g"; game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        db.add(Job(stage="draft", status="running", runner={}, scope={}, options={}, log=[])); db.commit()
    open_db.cache_clear()
    with open_project(load_settings(), ctx.slug).Session() as db:
        job = db.query(Job).one()
        assert job.status == "failed" and job.finished_at is not None
        assert job.log[-1] == {"line_ids": [], "error": "server restarted"}
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_projects_store.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the models, `open_db` (wrapped in `functools.cache`, so it exposes `cache_clear`) and `projects.py`. Create `app/translation/__init__.py` (empty) and `app/translation/prompt.py` holding only `DEFAULT_TEMPLATES = {"draft": ("Default draft", "", "")}`. Task 14 replaces the two empty strings with the spec text.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/db backend/app/projects.py backend/app/translation/__init__.py backend/app/translation/prompt.py backend/tests/test_projects_store.py && git commit -m "feat: project DB models and store"`.

### Task 9: Kirikiri import

**Files:**
- Create: `backend/app/engines/base.py`, `backend/app/engines/kirikiri/adapter.py`, `backend/app/core/tools.py`
- Modify: `backend/app/engines/__init__.py` (created empty in Task 3)
- Test: `backend/tests/engines/test_kirikiri_import.py`

**Interfaces:**
- Consumes (Tasks 3, 4, 7): `decode_script`, `parse`, `ParserConfig`, `read_index`, `read_entry`.
- Produces:
  - `base.py` (imports no adapter):
    - `ExtractedMessage(ordinal, line_type, speaker_raw, source_raw, source_hash)`, where `source_raw` is `Region.body_raw` and `source_hash` is `Region.source_hash`. Also `ExtractedFile(relative_path: str, source_sha256: str, messages: list[ExtractedMessage])` and `ImportResult(files: list[ExtractedFile], needs_unencrypted_dll: bool)`.
    - `ExportMessage(ordinal: int, source_hash: str, speaker: str | None, body: str)`, `InstallResult(name: str, sha256: str, dll_installed: bool)`.
    - Errors: `EncryptedArchive`, `NeedsEncryptionAnswer`, `ImportFailed(relative_path, line_no, reason)`, `StaleExport(relative_path)`, `InstallConflict(message)`.
    - `EngineAdapter(ABC)`, with these methods:
      - `identify(game_path: Path) -> bool`;
      - `import_scripts(game_path, extracted_dir, workdir, config: dict, exclude_archives: frozenset[str], encrypted: bool | None) -> ImportResult`;
      - `export_scripts`, `build_patch`, `install_patch`, `uninstall_patch` (signatures in Task 17).
    - `promote_source(workdir: Path) -> None`: replaces `workdir/source/` with the staged `workdir/source.new/`. It renames the old folder, if there is one, to `source.old/`, renames `source.new/` to `source/`, then deletes `source.old/`. Callers run it only after the DB transaction commits (spec 4.2 step 4: a failed import writes nothing).
  - `app/engines/__init__.py`: `ADAPTERS = [KirikiriAdapter]` and `detect(settings, game_path: Path) -> EngineAdapter | None`, which returns the first `cls(settings)` whose `identify(game_path)` is true. Keeping the list here, not in `base.py`, avoids a `base` ↔ `adapter` import cycle.
  - `core/tools.py`:
    - `ToolMissing(Exception)`.
    - `tool_path(settings, name: str) -> Path`: raises `ToolMissing(f"{name} not found in {tool_dir}; see tools/README.md")`.
    - `run_tool(settings, name: str, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess`: calls `subprocess.run([str(path), *args], cwd=cwd, capture_output=True, text=True, check=True)`.
  - `KirikiriAdapter(settings)`:
    - `identify`: true if the folder holds at least one `*.xp3` and one `*.exe`.
    - `import_scripts` follows spec 4.2 steps 1–3, and never touches `workdir/source/`:
      - encryption check on the archives, with `encrypted` answering the case where the index can't be parsed;
      - it starts from an empty `workdir/source.new/`, deleting any leftover first;
      - `FE FE` files are descrambled via `run_tool(settings, "KirikiriDescrambler.exe", [str(copy)])`, run on the copy in `workdir/source.new/`;
      - archive precedence per Decision 9, skipping `exclude_archives`;
      - basename uniqueness per Decision 8;
      - every chosen `.ks` is copied to `workdir/source.new/<relative_path>`, then parsed. `relative_path` always uses `/` separators (`PurePath.as_posix()`), including on Windows.
    - It raises:
      - `EncryptedArchive` when the scripts in the archives aren't text and no `extracted_dir` was given;
      - `NeedsEncryptionAnswer` when an index fails to parse and `encrypted is None`;
      - `ImportFailed` on a `ParseError`, and also when the only scenario files are `.scn` (reason `".scn not supported in v1"`).

- [ ] **Step 1: Write the failing tests** (they use `write_xp3` and `ks_bytes`)

```python
def game(tmp_path, files, name="data.xp3"):
    g = tmp_path / "game"; g.mkdir(exist_ok=True); (g / "game.exe").write_bytes(b"MZ")
    write_xp3(g / name, files); return g

def test_import_plain_archive(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": ks_bytes(SAMPLE_KS, "cp932"), "bg.png": b"x"})
    assert isinstance(detect(load_settings(), g), KirikiriAdapter)
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", SAMPLE_CONFIG.to_dict(), frozenset(), None)
    (f,) = res.files
    assert f.relative_path == "scenario/first.ks" and len(f.messages) == 7 and not res.needs_unencrypted_dll
    assert (tmp_path / "w/source.new/scenario/first.ks").read_bytes() == ks_bytes(SAMPLE_KS, "cp932")
    assert not (tmp_path / "w/source").exists()  # staged only
    promote_source(tmp_path / "w")
    assert (tmp_path / "w/source/scenario/first.ks").exists() and not (tmp_path / "w/source.new").exists()

def test_encrypted_without_folder_raises(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": bytes(range(256)) * 4})
    with pytest.raises(EncryptedArchive):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)

def test_encrypted_with_folder_sets_flag(tmp_path):
    g = game(tmp_path, {"scenario/first.ks": bytes(range(256)) * 4})
    ext = tmp_path / "ext/scenario"; ext.mkdir(parents=True); (ext / "first.ks").write_bytes(ks_bytes(SAMPLE_KS, "utf-16"))
    res = KirikiriAdapter(load_settings()).import_scripts(g, tmp_path / "ext", tmp_path / "w", {}, frozenset(), None)
    assert res.needs_unencrypted_dll and len(res.files) == 1

def test_unparseable_index_needs_answer(tmp_path):
    g = tmp_path / "game"; g.mkdir(); (g / "game.exe").write_bytes(b"MZ"); (g / "data.xp3").write_bytes(b"junk" * 20)
    with pytest.raises(NeedsEncryptionAnswer):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)

def test_patch_precedence_and_own_patch_excluded(tmp_path):  # Review Focus 3
    g = game(tmp_path, {"scenario/first.ks": ks_bytes("あ[p]\r\n", "utf-16")})
    write_xp3(g / "patch.xp3", {"first.ks": ks_bytes("い[p]\r\n", "utf-16")})
    write_xp3(g / "patch2.xp3", {"first.ks": ks_bytes("Ours[p]\r\n", "utf-16")})
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset({"patch2.xp3"}), None)
    assert res.files[0].messages[0].source_raw == "い"

def test_duplicate_basename_fails(tmp_path):
    g = game(tmp_path, {"a/x.ks": ks_bytes("あ[p]", "utf-16"), "b/x.ks": ks_bytes("い[p]", "utf-16")})
    with pytest.raises(ImportFailed, match="duplicate script name"):
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)

def test_scrambled_script_descrambled(tmp_path, monkeypatch):
    g = game(tmp_path, {"first.ks": b"\xfe\xfe\x01" + b"\x00" * 10})
    def fake_run(settings, name, args, cwd=None):
        assert name == "KirikiriDescrambler.exe"; Path(args[0]).write_bytes(ks_bytes("あ[p]", "utf-16"))
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_run)
    res = KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert res.files[0].messages[0].source_raw == "あ"

def test_parse_error_reports_file_and_line(tmp_path):
    g = game(tmp_path, {"first.ks": ks_bytes("あ\r\nい[voice\r\n", "utf-16")})
    with pytest.raises(ImportFailed) as e:
        KirikiriAdapter(load_settings()).import_scripts(g, None, tmp_path / "w", {}, frozenset(), None)
    assert e.value.relative_path == "first.ks" and e.value.line_no == 2
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_kirikiri_import.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `base.py`, `tools.py`, `engines/__init__.py`, and `KirikiriAdapter.identify` and `import_scripts`. For a scrambled file, test `decode_script` again after descrambling. The adapter imports `run_tool` by name (`from app.core.tools import run_tool`), so tests can monkeypatch `app.engines.kirikiri.adapter.run_tool`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/__init__.py backend/app/engines/base.py backend/app/engines/kirikiri/adapter.py backend/app/core/tools.py backend/tests/engines/test_kirikiri_import.py && git commit -m "feat: kirikiri import with encryption check and precedence"`.

### Task 10: Import into the DB with re-import matching

**Files:**
- Create: `backend/app/importer.py`
- Modify: `backend/tests/conftest.py` (fixtures `project_ctx` and `db`)
- Test: `backend/tests/test_importer.py`

**Interfaces:**
- Consumes (Tasks 4, 8, 9): `parse`, `render_script`, `Edit`, `decode_script`, models, `ImportResult`.
- Produces:
  - `ImportSummary(kept: int, moved: int, new: int, orphaned: int)`.
  - `apply_import(db: Session, result: ImportResult) -> ImportSummary`. It runs in the caller's transaction, upserts `ScriptFile` by `relative_path`, and matches messages per spec 4.2 re-import rules 1–3. Kept and moved lines get their `speaker_raw`, `source_raw` and `line_type` refreshed. Unmatched old lines become `orphaned` (Decision 10). Moves follow Decision 11.

- [ ] **Step 1: Write the failing tests**

```python
def msg(o, text):
    return ExtractedMessage(o, "narration", None, text, hashlib.sha1(text.encode()).hexdigest())

def run(db, *texts):
    return apply_import(db, ImportResult([ExtractedFile("a.ks", "sha", [msg(i, t) for i, t in enumerate(texts)])], False))

def test_first_import_all_new(db):
    assert run(db, "あ", "い") == ImportSummary(0, 0, 2, 0)

def test_reimport_keeps_moves_and_orphans(db):
    run(db, "あ", "い", "う")
    for line in db.query(Line): line.translation, line.status = f"T{line.source_raw}", "approved"
    s = run(db, "新", "あ", "う")  # inserted at front, "い" deleted; "う" keeps ordinal 2
    assert s == ImportSummary(kept=1, moved=1, new=1, orphaned=1)
    live = {l.source_raw: l for l in db.query(Line).filter(Line.status != "orphaned")}
    assert live["あ"].ordinal == 1 and live["あ"].translation == "Tあ"
    orphan = db.query(Line).filter_by(status="orphaned").one()
    assert orphan.source_raw == "い" and orphan.ordinal < 0 and orphan.translation == "Tい"

def test_same_ordinal_same_hash_is_kept(db):
    run(db, "あ"); assert run(db, "あ") == ImportSummary(1, 0, 0, 0)

def extracted(text, config=SAMPLE_CONFIG):
    msgs = [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash) for r in parse(text, config)]
    return ImportResult([ExtractedFile("a.ks", "sha", msgs)], False)

def test_full_translation_round_trip(db):  # spec 11.1: every translation comes back in its own line
    regions = parse(SAMPLE_KS, SAMPLE_CONFIG)
    edits = {r.ordinal: Edit(r.source_hash, "Saber" if r.speaker_raw else None, f"Line {r.ordinal} [[ok]") for r in regions}
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert apply_import(db, extracted(out)) == ImportSummary(0, 0, 7, 0)
    assert [(l.ordinal, l.source_raw) for l in db.query(Line).order_by(Line.ordinal)] == \
        [(r.ordinal, f"Line {r.ordinal} [[ok]") for r in regions]

def test_changed_speaker_pattern_orphans_nothing(db):  # spec 11
    apply_import(db, extracted(SAMPLE_KS))
    other = ParserConfig.from_dict({**SAMPLE_CONFIG.to_dict(), "speaker_pattern": "^#(.+?)#"})
    assert apply_import(db, extracted(SAMPLE_KS, other)) == ImportSummary(7, 0, 0, 0)
    assert db.query(Line).filter_by(ordinal=0).one().speaker_raw is None
```

Add these fixtures to `conftest.py`:
- `project_ctx(tmp_path)`: `create_project(load_settings(), title="t", game_path=<tmp_path/"g", created empty>, extracted_dir=None, game_exe=None)`, returning the `ProjectContext`. It imports nothing.
- `db(project_ctx)`: yields `project_ctx.Session()` and closes it afterwards. It starts with no lines.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_importer.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `apply_import`. Match within each file: first on `(ordinal, hash)`, then on `hash` alone, preferring the nearest old ordinal.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/importer.py backend/tests/conftest.py backend/tests/test_importer.py && git commit -m "feat: re-import line matching"`.

### Task 11: QC rules for M1

**Files:**
- Create: `backend/app/qc/__init__.py`, `backend/app/qc/rules.py`
- Test: `backend/tests/test_qc.py`

**Interfaces:**
- Consumes (Task 5): `keep_tags`, `stray_placeholders`.
- Produces:
  - `Issue`, a frozen dataclass: `rule: str`, `message: str`, `severity: Literal["error","warning"]`.
  - `run_qc(source_raw: str, translation: str | None, config: ParserConfig, ignored: list[str]) -> list[Issue]`. It applies the M1 rules `TAG_PRESERVATION` and `EMPTY_TRANSLATION`, both errors, as defined in spec 6. With no translation it returns `[]`.
    - It compares `keep_tags(source_raw, config)` with `keep_tags(translation, config, at_line_start=False)`.
    - It emits one `Issue` per problem, with exactly these messages (Task 13 derives its labels from them):
      - `Missing tag {inline form}` for each keep tag the translation lacks, for example `Missing tag [voice storage="s01"]`;
      - `Extra tag {inline form}` for each keep tag the source lacks;
      - `Unknown placeholder {text}` for each `stray_placeholders` match, for example `Unknown placeholder [[T3]]`;
      - `Translation is empty` for `EMPTY_TRANSLATION`.
  - `qc_status(issues) -> Literal["clean","warning","error"]`.
  - `apply_qc(line: Line, config) -> None`: sets `line.qc_status` and `line.qc_issues` (as a list of dicts).

- [ ] **Step 1: Write the failing tests**

```python
SRC = '@voice storage="s01"\r\n「シロウ」'
def test_tag_preserved_clean():
    assert run_qc(SRC, '[voice storage="s01"]"Shirou"', SAMPLE_CONFIG, []) == []
def test_missing_tag_is_error():
    (i,) = run_qc(SRC, '"Shirou"', SAMPLE_CONFIG, [])
    assert (i.rule, i.severity, i.message) == ("TAG_PRESERVATION", "error", 'Missing tag [voice storage="s01"]')
def test_stray_placeholder_is_error():
    (i,) = run_qc(SRC, '[voice storage="s01"]hi [[T3]]', SAMPLE_CONFIG, [])
    assert (i.rule, i.message) == ("TAG_PRESERVATION", "Unknown placeholder [[T3]]")
def test_empty_translation_error_and_ignored_rules_skipped():
    assert [(i.rule, i.message) for i in run_qc(SRC, " ", SAMPLE_CONFIG, ["TAG_PRESERVATION"])] == [("EMPTY_TRANSLATION", "Translation is empty")]
def test_reflow_tags_not_checked():
    assert run_qc("あ[r]い", "A B", SAMPLE_CONFIG, []) == []
def test_translation_starting_with_at_is_text():
    assert run_qc("「あ」", "@home", SAMPLE_CONFIG, []) == []
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_qc.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `rules.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/test_qc.py -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/qc/__init__.py backend/app/qc/rules.py backend/tests/test_qc.py && git commit -m "feat: tag preservation and empty translation QC"`.

### Task 12: Projects and import API

**Files:**
- Create: `backend/app/api/projects.py`, `backend/app/queries.py`
- Modify: `backend/app/main_app.py` (include the router), `backend/tests/conftest.py` (fixtures `sample_game`, `broken_game`, `project_slug`)
- Test: `backend/tests/api/test_projects_api.py`

**Interfaces:**
- Consumes: `create_project`, `open_project`, `list_projects`, `detect(settings, game_path)`, `promote_source`, `apply_import`, `require_host`, `require_session`.
- Produces `app/queries.py`, the one home of the Needs you rule and the counts. Tasks 13 and 18 import from it.
  - `latest_pipeline_job(db) -> Job | None`: the newest job (by id) with `options["pipeline"]` true.
  - `failed_line_ids(db) -> set[int]`: the union of `entry["line_ids"]` over `latest_pipeline_job(db).log` (an empty set when there is no such job). Every log entry is `{"line_ids": [int], "error": str}`.
  - `needs_you_filter(db) -> ColumnElement[bool]`, true for:
    - `drafted` lines whose `qc_status != "clean"` or whose `flags` are non-empty;
    - `orphaned` lines;
    - lines whose id is in `failed_line_ids(db)`.
  - `progress(db) -> dict` with keys `total` (non-orphaned lines), `translated` (non-orphaned with a translation), `accepted`, `approved`, `needs_you` (counted with `needs_you_filter`), `errors` (non-orphaned with `qc_status == "error"`) and `warnings` (likewise `"warning"`).
- Produces (every route needs a session):

  | Route | Access | Behaviour |
  | :--- | :--- | :--- |
  | `GET /api/projects` | any | `[ProjectOut]` |
  | `POST /api/projects {title, game_path, extracted_dir?, game_exe?}` | host | `201 ProjectOut`; `422` with a message on `ValueError`; `422 "no supported engine detected"` when `detect` returns None |
  | `GET /api/projects/{slug}` | any | `ProjectOut`; `404` if unknown |
  | `PATCH /api/projects/{slug} {chars_per_line?, lines_per_box?, parser_config?, stage_runners?, style_guide?}` | any | `ProjectOut`. `parser_config` is validated through `ParserConfig.from_dict` (`422` on bad types) |
  | `PATCH /api/projects/{slug}/game {game_path?, extracted_dir?, game_exe?}` | host | `ProjectOut` |
  | `POST /api/projects/{slug}/import {encrypted?: bool}` | any | see below |

  The import route works in this order, so a failed import writes nothing (spec 4.2 step 4):
  1. Run `adapter.import_scripts(game_path, extracted_dir, ctx.dir, project.parser_config, exclude_archives, encrypted)`, with `exclude_archives={installed_patch_name}` if one is set. It stages into `ctx.dir/source.new/`.
  2. Run `apply_import`, set `needs_unencrypted_dll`, and commit, all in one transaction.
  3. Then call `promote_source(ctx.dir)`.
  4. On any exception, roll back and delete `ctx.dir/source.new/`; `source/` is left untouched.

  Responses:
  - Success returns `{"kept","moved","new","orphaned","needs_unencrypted_dll"}`.
  - `NeedsEncryptionAnswer` returns `409 {"detail":"needs_encryption_answer"}`.
  - `EncryptedArchive` returns `409 {"detail":"encrypted", "message": "...extract with GARbro or KrkrExtract and set the extracted folder"}`.
  - `ImportFailed` returns `422 {"detail":"parse_error","file","line","reason"}`. `line` is null for a duplicate script name or the `.scn` case.

  These error bodies have top-level keys besides `detail`, so return them with `JSONResponse`, not `HTTPException`.
- `ProjectOut` holds:
  - every Project column except the installed-patch hash;
  - `progress`: `queries.progress(db)`;
  - `last_run`: `{"id","status","created_at","finished_at"}` of `latest_pipeline_job(db)`, or null.

- [ ] **Step 1: Write the failing tests**

```python
def test_lan_cannot_create(lan_client, sample_game):
    assert lan_client.post("/api/projects", json={"title": "x", "game_path": str(sample_game)}).status_code == 403

def test_create_import_and_reimport(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Sample", "game_path": str(sample_game)}).json()["id"]
    client.patch(f"/api/projects/{slug}", json={"parser_config": SAMPLE_CONFIG.to_dict()})
    assert client.post(f"/api/projects/{slug}/import", json={}).json()["new"] == 7
    assert client.post(f"/api/projects/{slug}/import", json={}).json()["kept"] == 7
    assert client.get(f"/api/projects/{slug}").json()["progress"]["total"] == 7

def test_bad_parser_config_rejected(client, project_slug):
    assert client.patch(f"/api/projects/{project_slug}", json={"parser_config": {"boundary_tags": 5}}).status_code == 422

def test_import_parse_error_shape(client, broken_game):
    slug = client.post("/api/projects", json={"title": "B", "game_path": str(broken_game)}).json()["id"]
    body = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert body["detail"] == "parse_error" and body["line"] == 2

def test_failed_reimport_leaves_source_untouched(client, project_slug, sample_game):  # spec 4.2: nothing is written
    src = load_settings().workspace_root / project_slug / "source/scenario/first.ks"
    before = src.read_bytes()
    write_xp3(sample_game / "data.xp3", {"scenario/first.ks": ks_bytes("あ\r\nい[voice\r\n", "cp932")})
    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 422
    assert src.read_bytes() == before and not (src.parents[2] / "source.new").exists()

def test_progress_counts_and_needs_you(client, project_slug):
    with open_project(load_settings(), project_slug).Session() as db:
        a, b, c = db.query(Line).order_by(Line.ordinal).limit(3)
        a.status, a.translation, a.qc_status = "drafted", "x", "error"
        b.status, b.translation, b.flags = "drafted", "y", [{"stage": "review", "author": "m", "note": "n", "created_at": "t"}]
        c.status, c.translation = "accepted", "z"
        db.add(Job(stage="draft", status="done", runner={}, scope={}, options={"pipeline": True}, log=[{"line_ids": [99999], "error": "x"}]))
        db.commit()
    p = client.get(f"/api/projects/{project_slug}").json()
    assert p["progress"] == {"total": 7, "translated": 3, "accepted": 1, "approved": 0, "needs_you": 2, "errors": 1, "warnings": 0}
    assert p["last_run"]["status"] == "done"
```

Add these fixtures to `conftest.py`:
- `sample_game`: the folder `tmp_path / "ゲーム フォルダ"` (a space and Japanese, Review Focus 4), holding `game.exe` (bytes `b"MZ"`) and a `data.xp3` with `scenario/first.ks` = `SAMPLE_KS` in CP932.
- `broken_game`: the folder `tmp_path / "broken"`, the same, except that `scenario/first.ks` holds `"あ\r\nい[voice\r\n"` in CP932.
- `project_slug(client, sample_game)`: posts `{"title": "Sample", "game_path": str(sample_game), "game_exe": "game.exe"}` to `/api/projects`, PATCHes `parser_config` to `SAMPLE_CONFIG.to_dict()`, posts `/import`, and returns the slug `"sample"`. Task 18's launch test relies on `game_exe`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_projects_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `queries.py` and `api/projects.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/queries.py backend/app/api/projects.py backend/app/main_app.py backend/tests/conftest.py backend/tests/api/test_projects_api.py && git commit -m "feat: projects and import API"`.

### Task 13: Lines API

**Files:**
- Create: `backend/app/api/lines.py`
- Modify: `backend/app/main_app.py` (include the router), `backend/tests/conftest.py` (fixture `db_for`)
- Test: `backend/tests/api/test_lines_api.py`

**Interfaces:**
- Consumes: `mask`, `mask_translation`, `unmask`, `apply_qc`, models, and from `app/queries.py` (Task 12) `needs_you_filter` and `failed_line_ids`. Plus the job log written by Task 16, whose entries look like `{"line_ids": [int], "error": str}`. Their `error` starts with `Runner error:` or `Invalid reply:`.
- Produces:
  - `LineOut`, with these fields:
    - `id`, `file_id`, `file_path`, `ordinal`, `line_type`, `speaker_raw`;
    - `source` (masked view), `translation` (`mask_translation` view, or null);
    - `status`, `qc_status`, `qc_issues`, `flags`;
    - `note`: the note of the line's latest `AiResponse`, or null;
    - `reasons: list[str]`: the labels of the line's reasons (table below), in table order. They are filled only when the list call has `needs_you=true`; every other response has `[]`;
    - `preview`: `{"lines": [str], "fits": bool, "chars_per_line": int, "lines_per_box": int}`. `lines` is `wrap_lines(<translation with tags removed>, chars_per_line)` from Task 6, so the frontend never re-implements wrapping. It is `[]` when there is no translation, and `fits` means `len(lines) <= lines_per_box`.
  - `GET /api/projects/{slug}/lines/{id}/detail` returns this, for the Needs you detail pane:
    - `line`: `LineOut`;
    - `before`: the 2 previous non-orphaned lines in the same file, as `{id, speaker_raw, source, translation}` (masked views);
    - `after`: the 1 next line, in the same shape;
    - `responses`: every `AiResponse` for the line, newest first, as `{stage, author, action, note, created_at}`;
    - `reasons`: why the line needs you, as `[{kind, label, message}]`. The kinds below come in this order, and each label names the real cause:

      | Kind | Source | Label | Message |
      | :--- | :--- | :--- | :--- |
      | `qc` | each `qc_issues` entry | `Missing tag [voice …]` gives "Missing voice tag" (the tag name from the inline form). `Extra tag [wait …]` gives "Extra wait tag". `Unknown placeholder …` gives "Unknown placeholder". `EMPTY_TRANSLATION` gives "Empty translation" | the issue message |
      | `flag` | each flag | "Flag" | the flag note |
      | `failed` | each latest-pipeline log entry whose `line_ids` holds the line | "Runner error" when `error` starts with `Runner error:`, otherwise "Invalid reply" | the `error` string |
      | `orphaned` | the line's status is orphaned | "Orphaned" | "Its source line disappeared on re-import." |
  - `GET /api/projects/{slug}/files` returns `[{"id": int, "relative_path": str, "lines": int}]`, ordered by `relative_path`. `lines` counts non-orphaned lines. It feeds the All lines file filter.
  - `GET /api/projects/{slug}/lines?offset=0&limit=200&file_id=&speaker=&status=&qc=&q=&needs_you=` returns `{"total": int, "items": [LineOut]}`. `needs_you=true` applies `needs_you_filter`, and `status=accepted` is a valid filter:
    - ordered by `ScriptFile.relative_path` then `ordinal`;
    - `limit` capped at 500;
    - orphaned lines are excluded unless `status=orphaned`;
    - `speaker` matches `speaker_raw` exactly;
    - `q` runs a case-insensitive `LIKE` over `source_raw` and `translation`;
    - the "flagged" filter waits for M3, because nothing sets flags in M1.
  - `PATCH /api/projects/{slug}/lines/{id} {translation: str}`:
    1. unmask against the source;
    2. append a `Revision(stage="human", author="human")`;
    3. set status `reviewed` and clear `flags`;
    4. run `apply_qc`;
    5. return `LineOut`.
  - `POST /api/projects/{slug}/lines/{id}/approve` sets status `approved`, clears `flags`, and returns `LineOut`. It returns `409` if the line has no translation.

- [ ] **Step 1: Write the failing tests**

```python
def test_window_and_filters(client, project_slug):
    body = client.get(f"/api/projects/{project_slug}/lines", params={"limit": 2}).json()
    assert body["total"] == 7 and len(body["items"]) == 2
    assert body["items"][0]["source"] == "[[T0]]「シロウ、下がって！」" and body["items"][0]["reasons"] == []
    assert client.get(f"/api/projects/{project_slug}/lines", params={"q": "聖杯"}).json()["total"] == 1
    assert client.get(f"/api/projects/{project_slug}/lines", params={"speaker": "リン"}).json()["total"] == 1
    capped = client.get(f"/api/projects/{project_slug}/lines", params={"limit": 10000})
    assert capped.status_code == 200 and len(capped.json()["items"]) <= 500
    assert client.get(f"/api/projects/{project_slug}/files").json() == \
        [{"id": body["items"][0]["file_id"], "relative_path": "scenario/first.ks", "lines": 7}]

def test_edit_unmasks_records_revision_and_qc(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": '[[T0]]"Get back!"'}).json()
    assert out["status"] == "reviewed" and out["qc_status"] == "clean" and out["translation"] == '[[T0]]"Get back!"'
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        assert line.translation == '[voice storage="s01"]"Get back!"'
        assert [r.stage for r in db.query(Revision).filter_by(line_id=line.id)] == ["human"]

def test_edit_and_approve_clear_flags(client, project_slug, db_for):  # spec 11: a human edit or approval clears flags
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    flag = [{"stage": "review", "author": "api:m", "note": "ambiguous subject", "created_at": "2026-10-22T00:00:00Z"}]
    with db_for(project_slug) as db:
        db.get(Line, items[0]["id"]).flags = flag
        second = db.get(Line, items[1]["id"]); second.flags, second.translation, second.status = flag, "Y", "drafted"
        db.commit()
    assert client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["flags"][0]["note"] == "ambiguous subject"
    assert client.patch(f"/api/projects/{project_slug}/lines/{items[0]['id']}", json={"translation": '[[T0]]"Back!"'}).json()["flags"] == []
    approved = client.post(f"/api/projects/{project_slug}/lines/{items[1]['id']}/approve").json()
    assert approved["status"] == "approved" and approved["flags"] == []

def test_edit_dropping_tag_flags_error(client, project_slug):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "Get back!"}).json()
    assert out["qc_status"] == "error"

def test_preview_uses_wrap_and_box_size(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]  # project defaults: 60 x 3
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "The Holy Grail War begins tonight. There is no turning back."}).json()
    assert out["preview"] == {"lines": ["The Holy Grail War begins tonight. There is no turning back."], "fits": True, "chars_per_line": 60, "lines_per_box": 3}

def test_detail_has_context_responses_and_reasons(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    target = items[2]
    with db_for(project_slug) as db:
        line = db.get(Line, target["id"])
        line.status, line.translation, line.qc_status = "drafted", "x", "error"
        line.qc_issues = [{"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error"}]
        db.add(AiResponse(line_id=line.id, stage="draft", author="api:m", action="translated", note="Kept 戦う as 'Fight'."))
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [line.id], "error": "Runner error: HTTP 401: bad key"}]))
        db.commit()
    d = client.get(f"/api/projects/{project_slug}/lines/{target['id']}/detail").json()
    assert [b["id"] for b in d["before"]] == [items[0]["id"], items[1]["id"]] and [a["id"] for a in d["after"]] == [items[3]["id"]]
    assert d["responses"][0]["note"] == "Kept 戦う as 'Fight'."
    assert d["reasons"] == [{"kind": "qc", "label": "Missing voice tag", "message": 'Missing tag [voice storage="s01"]'},
                            {"kind": "failed", "label": "Runner error", "message": "Runner error: HTTP 401: bad key"}]

def test_needs_you_filter(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    with db_for(project_slug) as db:
        a, b, c = (db.get(Line, items[i]["id"]) for i in (0, 1, 2))
        a.status, a.translation, a.qc_status = "drafted", "x", "error"
        a.qc_issues = [{"rule": "EMPTY_TRANSLATION", "message": "Translation is empty", "severity": "error"}]
        b.status, b.translation, b.flags = "drafted", "y", [{"stage": "review", "author": "m", "note": "n", "created_at": "t"}]
        c.status, c.translation = "accepted", "z"
        db.commit()
    got = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    assert {i["id"]: i["reasons"] for i in got["items"]} == {items[0]["id"]: ["Empty translation"], items[1]["id"]: ["Flag"]}
    assert client.get(f"/api/projects/{project_slug}/lines", params={"status": "accepted"}).json()["total"] == 1

def test_approve_requires_translation(client, project_slug):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    assert client.post(f"/api/projects/{project_slug}/lines/{first['id']}/approve").status_code == 409
```

Add the fixture `db_for` to `conftest.py`. `db_for(slug)` is a context manager that yields `open_project(load_settings(), slug).Session()` and closes it.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_lines_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `api/lines.py` and include its router in `main_app.py`. Clamp `limit` to 500.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/api/lines.py backend/app/main_app.py backend/tests/conftest.py backend/tests/api/test_lines_api.py && git commit -m "feat: lines window, edit, approve API"`.

### Task 14: Prompt rendering and chunk context

**Files:**
- Create: `backend/app/translation/chunker.py`
- Modify: `backend/app/translation/prompt.py` (created in Task 8 with a placeholder `DEFAULT_TEMPLATES`), `backend/tests/conftest.py` (helper `import_sample`, fixtures `imported_lines`, `make_job`, `many_lines`)
- Test: `backend/tests/translation/test_prompt_chunker.py`

**Interfaces:**
- Consumes: models, `mask`, `mask_translation`, plus for the fixtures `KirikiriAdapter`, `apply_import`, `promote_source` and `sample_game` (Task 12).
- Produces:
  - `prompt.py`:
    - `VARIABLES = {"source_lang","target_lang","style_guide","characters","glossary","history","preview","lines"}`.
    - `TemplateError(ValueError)`.
    - `validate(template: str) -> None`: raises `TemplateError(f"unknown variable: {name}")` for any other `{{name}}`.
    - `render(template: str, values: dict[str, str]) -> str`.
    - `DEFAULT_TEMPLATES = {"draft": ("Default draft", SYSTEM, USER)}`, with the spec 5.5 "Default draft template" text split at `[system]` and `[user]`, markers excluded.
    - `LANG_NAMES = {"ja": "Japanese", "en": "English"}`.
  - `chunker.py`:
    - `ContextLine(id: int, speaker: str | None, source: str, translation: str | None)`, where `source` and `translation` are masked views.
    - `ChunkContext(history: list[ContextLine], lines: list[ContextLine], preview: list[ContextLine])`.
    - `select_lines(db, job: Job) -> list[Line]`. M1 implements only the `draft` stage.
      - The selected statuses are `untranslated`, plus `drafted` and `accepted` with `include_drafted` (spec 3 and 11), plus `reviewed` and `approved` with `overwrite_reviewed`. `orphaned` is never selected.
      - It excludes lines with an `AiResponse` for this job, and filters by `job.scope.get("file_ids")`.
    - `make_chunks(lines: list[Line], size: int = 30) -> list[list[Line]]`: grouped by file and ordered by ordinal.
    - `build_context(db, chunk, config) -> ChunkContext`: history is the 10 lines before, preview the 3 after, both from the same file, excluding orphaned lines.
    - `format_context(lines: list[ContextLine], with_translation: bool) -> str`: one `speaker: source` line each (just `source` without a speaker), followed by `→ translation` on the next line when `with_translation` and a translation exists.
    - `lines_json(lines) -> str`: `json.dumps([{"id": str(id), "speaker": speaker, "text": source}], ensure_ascii=False)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_validate_rejects_unknown():
    validate("{{lines}} {{history}}")
    with pytest.raises(TemplateError, match="unknown variable: foo"):
        validate("{{foo}}")

def test_default_template_renders_all_vars():
    _, system, user = DEFAULT_TEMPLATES["draft"]
    out = render(user, {v: f"<{v}>" for v in VARIABLES})
    assert "<lines>" in out and "{{" not in out and "[[T0]]" in system

def test_selection_respects_lock_and_job_id(db, imported_lines, make_job):
    l = imported_lines
    l[0].status, l[1].status, l[3].status = "approved", "drafted", "accepted"
    job = make_job(stage="draft", options={})
    assert not {l[0], l[1], l[3]} & set(select_lines(db, job))
    job2 = make_job(stage="draft", options={"include_drafted": True, "overwrite_reviewed": True})
    assert {l[0], l[1], l[3]} <= set(select_lines(db, job2))
    job3 = make_job(stage="draft", options={"include_drafted": True})  # spec 11: include_drafted re-processes accepted lines
    assert l[3] in select_lines(db, job3) and l[0] not in select_lines(db, job3)
    db.add(AiResponse(job_id=job2.id, line_id=l[2].id, stage="draft", author="x", action="translated")); db.flush()
    assert l[2] not in select_lines(db, job2)

def test_chunks_and_context(db, many_lines):  # 75 lines in one file
    chunks = make_chunks(many_lines, 30)
    assert [len(c) for c in chunks] == [30, 30, 15]
    ctx = build_context(db, chunks[1], ParserConfig())
    assert len(ctx.history) == 10 and ctx.history[-1].id == chunks[0][-1].id and len(ctx.preview) == 3

def test_format_context():
    assert format_context([ContextLine(1, "Saber", "「x」", '"X"'), ContextLine(2, None, "y", None)], True) == \
        'Saber: 「x」\n→ "X"\ny'
```

Add these to `conftest.py`. Every fixture here works inside the `db` fixture's own project from Task 10, never in `project_slug`:
- helper `import_sample(ctx: ProjectContext, game: Path) -> None`:
  - sets the project's `parser_config` to `SAMPLE_CONFIG.to_dict()`;
  - runs `KirikiriAdapter(load_settings()).import_scripts(game, None, ctx.dir, SAMPLE_CONFIG.to_dict(), frozenset(), None)`, then `apply_import`;
  - commits, then calls `promote_source(ctx.dir)`.

  Task 16 reuses it.
- `imported_lines(db, project_ctx, sample_game)`: calls `import_sample(project_ctx, sample_game)`, then returns `db.query(Line).order_by(Line.ordinal).all()`, the 7 sample lines loaded in `db`.
- `make_job(db)`: a factory `make_job(*, stage, options, status="queued") -> Job`. It adds `Job(stage=stage, status=status, runner={}, scope={}, options=options, log=[])` to `db`, flushes, and returns it.
- `many_lines(db)`: one `ScriptFile("many.ks")` holding 75 `untranslated` narration lines with ordinals 0–74 and `source_raw = f"行{i}"`, flushed and returned in ordinal order.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_prompt_chunker.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `prompt.py` and `chunker.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/translation/prompt.py backend/app/translation/chunker.py backend/tests/conftest.py backend/tests/translation/test_prompt_chunker.py && git commit -m "feat: prompt templates and chunk context"`.

### Task 15: ApiRunner

**Files:**
- Create: `backend/app/translation/runners.py`
- Test: `backend/tests/translation/test_runners.py`

**Interfaces:**
- Consumes (Task 1): `RunnerConfig`.
- Produces:
  - `ChunkRequest`, a frozen dataclass: `system: str`, `user: str`, `line_ids: tuple[int, ...]`.
  - `RunnerError(Exception)`, and `InvalidReply(RunnerError)` for a reply with no JSON object.
  - `Reply`, a frozen dataclass: `text: str`, `note: str | None`.
  - `RunnerResult`, a frozen dataclass: `replies: dict[int, Reply]`, `tokens_in: int | None`, `tokens_out: int | None`, `latency_ms: int`, `model: str`.
  - `RetryHook = Callable[[int, float, str], None]`, called as `(attempt, wait_seconds, reason)` before each retry wait.
  - `Runner(Protocol)`, with attributes `author: str`, `name: str` (the runner name from Settings), `model: str` and `max_concurrency: int`, and the method `translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult`. The pipeline's event messages use `name` and `model`, and its worker count is `max_concurrency`.
  - `parse_reply(content: str, line_ids) -> dict[int, Reply]`:
    - it strips ```` ``` ```` fences and decodes the first JSON object (`json.JSONDecoder().raw_decode` from the first `{`);
    - keys are id strings converted with `int()`, and non-numeric keys are dropped;
    - a value is either a non-empty string (meaning text, no note) or an object `{"text": <non-empty str>, "note": <str, optional>}`; an empty or whitespace note becomes `None`;
    - ids outside `line_ids` are dropped;
    - with no JSON object at all it raises `InvalidReply("reply is not JSON")`.
  - `ApiRunner(config: RunnerConfig, api_key: str | None, transport: httpx.BaseTransport | None = None, sleep=time.sleep, clock=time.monotonic)`:
    - `author` is `f"api:{config.model}"`, `name` is `config.name`, `model` is `config.model`, and `max_concurrency` is `config.max_concurrency`.
    - `translate` sends `POST {base_url}/chat/completions` with `{"model", "messages": [system, user]}`, adding `"response_format": {"type": "json_object"}` when `json_mode`. A Bearer header is sent only when a key exists.
    - Timeout is `timeout_s`.
    - Retries, per spec 5.4:
      - It retries on 429, on any 5xx (500–599), and on httpx timeout or transport errors.
      - The delay is `Retry-After` (in seconds) when present. Otherwise it is `2 ** (attempt - 1)`, where `attempt` is the 1-based number of the attempt that failed: 1, 2, 4, 8.
      - Up to 5 attempts (4 retries), then `RunnerError(f"gave up after 5 attempts: {reason}")`.
      - `on_retry` is called before each wait with that `attempt`; the reason is the status code (`"429"`, `"503"`) or `"timeout"` or `"network"`.
    - A reply that `parse_reply` rejects with `InvalidReply` is not an error here: `translate` returns `RunnerResult` with `replies={}`. The pipeline then treats every id as missing and retries them once (spec 5.4).
    - `tokens_in` and `tokens_out` come from the response's `usage.prompt_tokens` and `usage.completion_tokens` when present, otherwise `None`. `latency_ms` is `round((clock() after the final response − clock() before the final request) × 1000)`.
    - Any other 4xx raises `RunnerError(f"HTTP {status}: {text[:300]}")` immediately. The key is never included.

- [ ] **Step 1: Write the failing tests**

```python
def test_parse_reply_tolerates_fences_and_prose():  # Review Focus 1
    assert parse_reply('```json\n{"1": "A", "2": "B"}\n```', (1, 2)) == {1: Reply("A", None), 2: Reply("B", None)}
    assert parse_reply('Sure! {"1": "A", "9": "x", "2": "", "id": "y"}', (1, 2)) == {1: Reply("A", None)}
    with pytest.raises(RunnerError):
        parse_reply("no json here", (1,))

def test_parse_reply_object_form_with_note():
    content = '{"1": {"text": "Ren-senpai!", "note": "Kept -senpai per style guide."}, "2": {"text": "Yes.", "note": " "}, "3": {"note": "no text"}}'
    assert parse_reply(content, (1, 2, 3)) == {1: Reply("Ren-senpai!", "Kept -senpai per style guide."), 2: Reply("Yes.", None)}

def test_translate_sends_json_mode_and_key():
    seen = {}
    def handler(req):
        seen["body"] = json.loads(req.content); seen["auth"] = req.headers.get("authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"7": "Hello"}'}}],
                                         "usage": {"prompt_tokens": 120, "completion_tokens": 9}})
    r = ApiRunner(RunnerConfig(name="x", base_url="http://llm/v1", model="m"), "sk-1", httpx.MockTransport(handler),
                  clock=iter([10.0, 10.25]).__next__)
    res = r.translate(ChunkRequest("s", "u", (7,)))
    assert res.replies == {7: Reply("Hello", None)} and (res.tokens_in, res.tokens_out, res.model) == (120, 9, "m")
    assert res.latency_ms == 250
    assert seen["body"]["response_format"] == {"type": "json_object"} and seen["auth"] == "Bearer sk-1"
    assert (r.author, r.name, r.model, r.max_concurrency) == ("api:m", "x", "m", 2)

def test_unparseable_reply_returns_no_replies():
    r = ApiRunner(RunnerConfig(name="x", base_url="http://l/v1", model="m"), None,
                  httpx.MockTransport(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "Sorry, I can't."}}]})))
    assert r.translate(ChunkRequest("s", "u", (1, 2))).replies == {}

def test_retries_429_with_retry_after_then_succeeds():
    calls, sleeps = [], []
    def handler(req):
        calls.append(1)
        if len(calls) < 3: return httpx.Response(429, headers={"retry-after": "3"})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"1": "A"}'}}]})
    r = ApiRunner(RunnerConfig(name="x", base_url="http://l/v1", model="m"), None, httpx.MockTransport(handler), sleeps.append)
    hooks = []
    res = r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append((a, w, why)))
    assert res.replies == {1: Reply("A", None)} and res.tokens_in is None and sleeps == [3, 3]
    assert hooks == [(1, 3, "429"), (2, 3, "429")]

@pytest.mark.parametrize("status", [503, 520])  # spec 5.4: any 5xx is retried
def test_gives_up_after_five_attempts(status):
    sleeps, hooks = [], []
    r = ApiRunner(RunnerConfig(name="x", base_url="http://l/v1", model="m"), None,
                  httpx.MockTransport(lambda req: httpx.Response(status)), sleeps.append)
    with pytest.raises(RunnerError):
        r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append((a, w, why)))
    assert sleeps == [1, 2, 4, 8] and [h[0] for h in hooks] == [1, 2, 3, 4] and hooks[0][2] == str(status)

def test_error_never_contains_key():
    r = ApiRunner(RunnerConfig(name="x", base_url="http://l/v1", model="m"), "sk-SECRET",
                  httpx.MockTransport(lambda req: httpx.Response(401, text="bad key")))
    with pytest.raises(RunnerError) as e:
        r.translate(ChunkRequest("s", "u", (1,)))
    assert "sk-SECRET" not in str(e.value)
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_runners.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `runners.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/translation/runners.py backend/tests/translation/test_runners.py && git commit -m "feat: OpenAI-compatible runner with retries"`.

### Task 16: Pipeline with activity events, pause and stop

**Files:**
- Create: `backend/app/translation/pipeline.py`, `backend/app/translation/events.py`, `backend/tests/fakes.py` (`FakeRunner`, shared with Task 16B)
- Modify: `backend/tests/conftest.py` (fixtures `ctx_with_lines`, `make_job_ctx`)
- Test: `backend/tests/translation/test_pipeline.py`

**Interfaces:**
- Consumes (Tasks 11, 14, 15): `select_lines`, `make_chunks`, `build_context`, `render`, `lines_json`, `format_context`, `Runner` (`author`, `name`, `model`, `max_concurrency`, `translate`), `RunnerResult`, `Reply`, `ChunkRequest`, `RunnerError`, `unmask`, `apply_qc`, `get_key`, and the conftest helper `import_sample`.
- Produces:
  - `events.py`:
    - `DECISION_KINDS = {"rewrote", "flagged", "settled", "guard", "fixed", "failed"}`.
    - `record(db, job_id: int, stage: str, kind: str, message: str, *, line_ids: Sequence[int] = (), data: dict | None = None) -> JobEvent`: adds the row with `decision = kind in DECISION_KINDS` and does not commit.
    - `prune_old_runs(db, keep: int = 5) -> None`: deletes `JobEvent` rows of pipeline jobs (`options.pipeline`) older than the `keep` most recent ones.
  - `pipeline.py`:
    - `build_request(db, project, chunk, config) -> ChunkRequest`: uses the active draft `PromptTemplate`. `style_guide` is `project.style_guide`; `characters` and `glossary` render as `""` in M1.
    - `save_translation(db, line, reply: Reply, *, stage, author, job_id, config) -> None`: `unmask` `reply.text`, append a Revision, set status `drafted`, run `apply_qc`, and add an `AiResponse(action="translated", note=reply.note, revision_id=<new revision>, job_id=job_id)`. Single-line re-translate passes `job_id=None` and still records the response and its note.
    - `run_job(ctx: ProjectContext, job_id: int, runner: Runner, *, chunk_size: int = 30, sleep=time.sleep, finish: bool = True) -> Literal["done", "done_with_errors", "cancelled"]`:
      1. **Start:** move the job from `queued` to `running` with one conditional update (`UPDATE … SET status='running' WHERE id=:id AND status='queued'`). A job that is already `paused` or `cancelled` keeps its status, so a Pause or Stop sent before the worker starts is honoured. Then compute `chunks_total`, and set `job.summary = {**job.summary, "files": {relative_path: selected_line_count}}`.
      2. **Workers:** process files in a `ThreadPoolExecutor(runner.max_concurrency)` (the runner's `RunnerConfig.max_concurrency`, spec 5.4), with each file's chunks in sequence and one session per worker.
      3. **Before each chunk**, call `db.refresh(job)`, then read `job.status`:
         - `cancelled`: stop this worker;
         - `paused`: record `info` "Paused" and commit it at once. Then loop `sleep(1)` and `db.refresh(job)` until the status changes. On `running`, record `info` "Resumed" and commit it; on `cancelled`, stop. "Paused" and "Resumed" are recorded once per pause, through a lock-guarded flag the workers share.
      4. **Events that commit at once,** in their own transaction, before any of the chunk's results (spec 3: events are written as they happen):
         - `chunk_sent`: "Chunk {i} of {n} sent: {relative_path}, lines {first} to {last}, {runner.name} ({runner.model})", with data `{chunk_index, chunks_total, file, first_ordinal, last_ordinal, model}`;
         - `context`: "Context: {h} lines before, {p} after, style guide {on|off}";
         - a `retry` event for each `on_retry` call: "{runner.name} returned {reason}. Retry {a} of 4 in {w} s", with data `{attempt, wait, reason}`.
      5. **Events that commit with the chunk's results,** in this order:
         - `reply`: "Reply in {s} s: {k} lines, {tin} tokens in, {tout} out" (the token part is omitted when unknown), with data `{latency_ms, tokens_in, tokens_out, lines}`;
         - `info`: "Translated {k} lines";
         - `qc`: "Checked {k} lines: {c} clean, {e} with errors (#ids)", with stage `"qc"` and the error line ids in `line_ids`.
      6. **Missing ids:** retry ids missing from a reply once, as a sub-chunk of only those lines. An empty `replies` from an unparseable reply counts as every id missing.
      7. **Failures:** append one entry to `job.log` and record a `failed` decision event, then keep going.
         - Lines still missing after that retry get `{"line_ids": [ids], "error": "Invalid reply: no valid entry after one retry"}`.
         - A `RunnerError` gets `{"line_ids": [all chunk ids], "error": f"Runner error: {exc}"}`.
         - The `failed` event's message is "Lines #{ids} failed: {error}", with data `{"note": error}`.
      8. **Progress:** commit after each chunk and increment `chunks_done`.
      9. **End:** return `"cancelled"` if the job was stopped, `"done_with_errors"` if anything was logged, else `"done"`. With `finish=True` (a standalone job), write that status and `finished_at` last, in one commit. With `finish=False`, write neither; `run_pipeline` does it after acceptance.
    - `runner_for(settings, project, stage) -> ApiRunner`: raises `LookupError(f"no runner set for {stage} stage")` when `project.stage_runners` has no valid runner name.
    - `accept_clean(db, scope: dict) -> int`: sets `accepted` on every `drafted` line in scope with `qc_status == "clean"` and empty `flags`, and returns the count. It never touches any other status.
    - `run_pipeline(ctx, job_id, runner, *, sleep=time.sleep) -> None`:
      1. Call `prune_old_runs`, then record `info` "Run started" and commit.
      2. Call `run_job(..., finish=False)`.
      3. If it returned `cancelled`, record `info` "Stopped. Finished lines are kept; nothing was accepted." and skip acceptance.
      4. Otherwise run `accept_clean` over the job's scope, set `job.summary = {**job.summary, "accepted": n}`, and record `info` "Accepted {n} lines".
      5. Last, in one commit: set the final status (`done`, `done_with_errors`, or keep `cancelled`) and `finished_at`. Task 16B's stream ends only once `finished_at` is set, so no final event is lost.
      6. In M1 the pipeline is draft → QC (inside `save_translation`) → acceptance. M2 and M3 insert their stages before acceptance.
- Implementation notes (traps these tests hit):
  - Commit "Paused" before calling `sleep`. Otherwise the worker holds SQLite's write lock, and the test's status update fails with "database is locked".
  - Sessions use `expire_on_commit=False` (Task 8), so `db.refresh(job)` is the only way a worker sees a status that another session changed. Call it before every status read.
  - JSON columns are `MutableDict`/`MutableList` (Task 8), and `job.summary` is still reassigned as a whole, for clarity.

- [ ] **Step 1: Write the failing tests**

`backend/tests/fakes.py`:

```python
class FakeRunner:
    author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 2
    def __init__(self, drop=(), retries=0): self.drop, self.retries, self.requests = set(drop), retries, []
    def translate(self, req, on_retry=None):
        self.requests.append(req)
        for a in range(1, self.retries + 1):
            if on_retry: on_retry(a, 1, "429")
        replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")
```

`backend/tests/translation/test_pipeline.py` (it imports `FakeRunner` from `tests.fakes`):

```python
def kinds(db, job_id):
    return [e.kind for e in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id)]

def test_run_job_drafts_untranslated_and_skips_locked(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines  # 7 sample lines; line 0 approved with translation "X"
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done" and job.finished_at is not None and job.chunks_done == job.chunks_total == 1
        assert db.get(Line, lines[0].id).translation == "X"
        drafted = db.query(Line).filter_by(status="drafted").all()
        assert len(drafted) == 6 and all(db.query(Revision).filter_by(line_id=l.id, job_id=job_id).count() == 1 for l in drafted)
        resp = db.query(AiResponse).filter_by(line_id=drafted[0].id, job_id=job_id).one()
        assert resp.action == "translated" and resp.note == f"note {drafted[0].id}"
        assert resp.revision_id == db.query(Revision).filter_by(line_id=drafted[0].id).one().id
        assert job.summary["files"] == {"scenario/first.ks": 6}

def test_chunk_events_in_order_with_tokens(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(retries=1))
    with ctx.Session() as db:
        assert kinds(db, job_id) == ["chunk_sent", "context", "retry", "reply", "info", "qc"]
        by_kind = {e.kind: e for e in db.query(JobEvent).filter_by(job_id=job_id)}
        assert by_kind["chunk_sent"].message == "Chunk 1 of 1 sent: scenario/first.ks, lines 1 to 6, fake (fake-model)"
        assert by_kind["retry"].message == "fake returned 429. Retry 1 of 4 in 1 s"
        reply = by_kind["reply"]
        assert reply.data["tokens_in"] == 100 and "100 tokens in" in reply.message and not reply.decision

def test_chunk_sent_visible_while_waiting(ctx_with_lines, make_job_ctx):  # spec 3: events are written as they happen
    ctx, _ = ctx_with_lines; seen = []
    class Peek(FakeRunner):
        def translate(self, req, on_retry=None):
            with ctx.Session() as db: seen.extend(e.kind for e in db.query(JobEvent).order_by(JobEvent.id))
            return super().translate(req, on_retry)
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), Peek())
    assert seen == ["chunk_sent", "context"]

def test_missing_ids_retried_once_then_failed_event(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    runner = FakeRunner(drop={lines[3].id})
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, runner)
    error = "Invalid reply: no valid entry after one retry"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        assert job.status == "done_with_errors" and job.log == [{"line_ids": [lines[3].id], "error": error}]
        assert db.get(Line, lines[3].id).status == "untranslated"
        failed = db.query(JobEvent).filter_by(job_id=job_id, kind="failed").one()
        assert failed.decision and failed.line_ids == [lines[3].id] and failed.data["note"] == error
    assert runner.requests[1].line_ids == (lines[3].id,)

def test_resume_skips_lines_written_by_same_job(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"include_drafted": True})
    run_job(ctx, job_id, FakeRunner()); second = FakeRunner()
    with ctx.Session() as db: db.get(Job, job_id).status = "queued"; db.commit()
    run_job(ctx, job_id, second)
    assert second.requests == []

def test_resume_retries_lines_that_failed(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={})
    run_job(ctx, job_id, FakeRunner(drop={lines[3].id})); second = FakeRunner()
    with ctx.Session() as db: db.get(Job, job_id).status = "queued"; db.commit()
    run_job(ctx, job_id, second)
    assert second.requests[0].line_ids == (lines[3].id,)

def test_pause_waits_then_resumes(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={}, status="paused")
    def fake_sleep(_):
        with ctx.Session() as db: db.get(Job, job_id).status = "running"; db.commit()
    run_job(ctx, job_id, FakeRunner(), sleep=fake_sleep)
    with ctx.Session() as db:
        ks = kinds(db, job_id)
        assert ks[:2] == ["info", "info"] and db.get(Job, job_id).status == "done"
        assert [e.message for e in db.query(JobEvent).filter_by(job_id=job_id, kind="info")][:2] == ["Paused", "Resumed"]

def test_prompt_contains_masked_lines_and_style_guide(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines; runner = FakeRunner()
    with ctx.Session() as db: db.query(Project).one().style_guide = "Keep honorifics (-san, -kun)."; db.commit()
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), runner)
    assert '"text": "夜の聖《せい》杯戦争が始まる。もう戻れない。"' in runner.requests[0].user
    assert "Keep honorifics (-san, -kun)." in runner.requests[0].user

def test_pipeline_auto_accepts_clean_lines_only(ctx_with_lines, make_job_ctx):
    ctx, lines = ctx_with_lines  # line 0 (the voice-tag line) is approved "X"
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True})
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert db.get(Line, lines[0].id).status == "approved"  # locked line untouched
        clean = [l for l in db.query(Line) if l.status == "accepted"]
        assert len(clean) == 6 and all(l.qc_status == "clean" and not l.flags for l in clean)
        job = db.get(Job, job_id)
        assert job.summary["accepted"] == 6 and job.status == "done" and job.finished_at is not None
        assert db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first().message == "Accepted 6 lines"

def test_stopped_pipeline_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage="draft", options={"pipeline": True}, status="cancelled")
    run_pipeline(ctx, job_id, FakeRunner())
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="accepted").count() == 0
        job = db.get(Job, job_id)
        assert job.status == "cancelled" and job.finished_at is not None
        assert "nothing was accepted" in db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id.desc()).first().message

def test_standalone_draft_job_accepts_nothing(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    run_job(ctx, make_job_ctx(ctx, stage="draft", options={}), FakeRunner())
    with ctx.Session() as db:
        assert db.query(Line).filter_by(status="accepted").count() == 0

def test_prune_keeps_last_five_runs(ctx_with_lines, make_job_ctx):
    ctx, _ = ctx_with_lines
    ids = [make_job_ctx(ctx, stage="draft", options={"pipeline": True}) for _ in range(7)]
    with ctx.Session() as db:
        for j in ids: record(db, j, "draft", "info", "x")
        db.commit(); prune_old_runs(db, keep=5); db.commit()
        assert {e.job_id for e in db.query(JobEvent)} == set(ids[2:])
```

Add these fixtures to `conftest.py`:
- `ctx_with_lines(sample_game)`:
  - creates a project with `create_project(load_settings(), title="Pipeline", game_path=sample_game, extracted_dir=None, game_exe="game.exe")`;
  - imports it with `import_sample(ctx, sample_game)` (Task 14), using `SAMPLE_CONFIG`, which gives 7 lines;
  - sets the ordinal-0 line (the voice-tag line) to `status="approved"`, `translation="X"`, and commits;
  - returns `(ctx, lines)`, the 7 lines ordered by ordinal. They stay readable after the session closes, because sessions use `expire_on_commit=False`.
- `make_job_ctx`: a factory `make_job_ctx(ctx, *, stage, options, status="queued") -> int`. It adds `Job(stage=stage, status=status, runner={}, scope={}, options=options, log=[])` in its own session, commits, and returns the id.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `events.py` and `pipeline.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/translation/pipeline.py backend/app/translation/events.py backend/tests/fakes.py backend/tests/conftest.py backend/tests/translation/test_pipeline.py && git commit -m "feat: pipeline with activity events, pause and stop, auto-accept"`.

### Task 16B: Jobs API, live stream, run stats and single-line re-translate

**Files:**
- Create: `backend/app/api/jobs.py`
- Modify: `backend/app/api/lines.py` (add retranslate), `backend/app/main_app.py`, `backend/tests/conftest.py` (fixture `ctx_for`)
- Test: `backend/tests/api/test_jobs_api.py` (it imports `FakeRunner` from `tests.fakes`, created in Task 16)

**Interfaces:**
- Consumes (Task 16): `run_pipeline`, `run_job`, `runner_for`, `save_translation`, `JobEvent`, `Job.finished_at`.
- Produces (`api/jobs.py`):
  - **Start a run:** `POST /api/projects/{slug}/pipeline {scope:{file_ids?}, options:{include_drafted?, overwrite_reviewed?}}` creates a draft Job with `options.pipeline = true`, starts `run_pipeline` in a daemon thread, and returns `201 {"id"}`. The worker count comes from the runner (`runner.max_concurrency`).
    - A missing runner (`runner_for` raises `LookupError`) gets `409 {"detail": "no draft runner"}`.
    - A pipeline job already `queued`, `running` or `paused` gets `409 {"detail":"a run is already active"}`.
  - **Start a single-stage job:** `POST /api/projects/{slug}/jobs {stage:"draft", ...}` is kept for single-stage jobs. It runs `run_job` (with `finish=True`) in a daemon thread. Any stage other than `draft` gets `422`.
  - **Read a job:** `GET /api/projects/{slug}/jobs/latest` returns the latest pipeline job's `JobOut`, or `404`. Declare this route before `/jobs/{id}`, or "latest" fails integer validation with `422`. `GET /api/projects/{slug}/jobs/{id}` returns `JobOut`, which has these fields:
    - `id`, `stage`, `status`, `chunks_done`, `chunks_total`, `created_at`, `finished_at`, `log`, `summary`;
    - `stats`: `{lines_processed, accepted, retries, tokens_in, tokens_out, avg_latency_ms}`:
      - `lines_processed`: the count of `AiResponse` rows for this job;
      - `accepted`: the count of lines with status `accepted` that have an `AiResponse` for this job;
      - `retries`: the count of `retry` events;
      - tokens and latency: summed or averaged from `reply` events (null when no event has them);
    - `files`: `[{path, total, processed}]`, from `summary.files` and the `AiResponse` counts per file.
  - **Controls:** each returns `JobOut`, or `409` for an invalid transition.
    - `POST .../jobs/{id}/pause`: from `running` to `paused`;
    - `POST .../jobs/{id}/resume`: from `paused` to `running`;
    - `POST .../jobs/{id}/stop`: from `queued`, `running` or `paused` to `cancelled`. The worker finishes its current chunk, then writes `finished_at`.
  - **History:** `GET .../jobs/{id}/log?after=0&limit=200&decisions=false` returns `[EventOut]` in id order. `EventOut` has `id`, `created_at`, `stage`, `kind`, `decision`, `message`, `line_ids`, `data`.
  - **Live stream:** `GET .../jobs/{id}/stream?after=0` returns `text/event-stream`.
    - A sync generator polls every 0.5 s.
    - For each new event it emits `id: <event id>`, `event: log` and `data: <EventOut JSON>`. Whenever the job row changes it emits `event: job` and `data: <JobOut JSON>`, with no `id:` line.
    - A `Last-Event-ID` request header (sent by a reconnecting `EventSource`) takes precedence over `after`.
    - It ends only once the job's `finished_at` is set and every event up to then is flushed. A `cancelled` status alone does not end it, because the worker may still be finishing a chunk.
  - **Re-translate one line:** `POST /api/projects/{slug}/lines/{id}/retranslate` runs a chunk of one line synchronously with the draft runner (lock bypass, `job_id=None`, `stage="draft"`), and returns `LineOut`. With no draft runner it returns `409 {"detail": "no draft runner"}`. `lines.py` imports `runner_for` by name, so tests can monkeypatch `app.api.lines.runner_for`.

- [ ] **Step 1: Write the failing tests**

```python
def stream(client, slug, jid, headers=None):
    return [l for l in client.get(f"/api/projects/{slug}/jobs/{jid}/stream", headers=headers or {}).iter_lines()
            if l.startswith(("id:", "event:", "data:"))]

def test_pipeline_stream_and_stats(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    lines = stream(client, project_slug, jid)
    assert "event: log" in lines and "event: job" in lines
    job = client.get(f"/api/projects/{project_slug}/jobs/latest").json()
    assert job["id"] == jid and job["status"] == "done" and job["finished_at"] is not None
    assert job["stats"]["lines_processed"] == 7 and job["stats"]["tokens_in"] == 100
    assert job["stats"]["accepted"] == 6  # the voice-tag line fails QC: FakeRunner drops [[T0]]
    assert job["files"] == [{"path": "scenario/first.ks", "total": 7, "processed": 7}]
    log = client.get(f"/api/projects/{project_slug}/jobs/{jid}/log", params={"limit": 500}).json()
    assert log[-1]["message"] == "Accepted 6 lines"  # streamed before the stream ended

def test_stream_resumes_after_last_event_id(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    ids = [int(l[3:]) for l in stream(client, project_slug, jid) if l.startswith("id:")]
    again = stream(client, project_slug, jid, headers={"Last-Event-ID": str(ids[-2])})
    assert [int(l[3:]) for l in again if l.startswith("id:")] == ids[-1:]

def test_controls_and_invalid_transitions(client, project_slug, ctx_for, make_job_ctx):
    jid = make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="running")
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/resume").status_code == 409
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/resume").json()["status"] == "running"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop").json()["status"] == "cancelled"
    assert client.post(f"/api/projects/{project_slug}/jobs/{jid}/pause").status_code == 409

def test_second_run_rejected_while_active(client, project_slug, ctx_for, make_job_ctx, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    make_job_ctx(ctx_for(project_slug), stage="draft", options={"pipeline": True}, status="paused")
    r = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert r.status_code == 409 and r.json()["detail"] == "a run is already active"

def test_failed_lines_reach_needs_you(client, project_slug, monkeypatch):
    first_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][2]["id"]
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner(drop={first_id}))
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    stream(client, project_slug, jid)
    needs = {i["id"]: i["reasons"] for i in client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()["items"]}
    assert needs[first_id] == ["Invalid reply"]
    decisions = client.get(f"/api/projects/{project_slug}/jobs/{jid}/log", params={"decisions": "true"}).json()
    assert [(e["kind"], e["decision"], e["line_ids"]) for e in decisions] == [("failed", True, [first_id])]

def test_single_stage_job_only_draft(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    assert client.post(f"/api/projects/{project_slug}/jobs", json={"stage": "review", "scope": {}, "options": {}}).status_code == 422

def test_retranslate_bypasses_lock(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: FakeRunner())
    line = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]
    client.patch(f"/api/projects/{project_slug}/lines/{line['id']}", json={"translation": "Mine"})
    out = client.post(f"/api/projects/{project_slug}/lines/{line['id']}/retranslate").json()
    assert out["status"] == "drafted" and out["translation"] == f"EN{line['id']}" and out["note"] == f"note {line['id']}"
```

Add the fixture `ctx_for` to `conftest.py`: `ctx_for(slug)` returns `open_project(load_settings(), slug)`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_jobs_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `api/jobs.py` and the retranslate route, and include the jobs router in `main_app.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/api/jobs.py backend/app/api/lines.py backend/app/main_app.py backend/tests/conftest.py backend/tests/api/test_jobs_api.py && git commit -m "feat: jobs API with live stream, run stats, pause/resume/stop"`.

### Task 17: Export, patch build and install in the adapter

**Files:**
- Modify: `backend/app/engines/kirikiri/adapter.py`, `backend/tests/conftest.py` (fixtures `fake_tools`, `imported_workdir`)
- Test: `backend/tests/engines/test_kirikiri_patch.py`

**Interfaces:**
- Consumes (Tasks 4, 9): `render_script`, `Edit`, `StaleRegion`, `run_tool`, `tool_path`.
- Produces (`KirikiriAdapter` methods):
  - `export_scripts(workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path) -> list[Path]`:
    - for each relative path that has messages, it writes `out_dir/<basename>` = `render_script(source bytes, config, {m.ordinal: Edit(...)})`;
    - it maps `StaleRegion` to `StaleExport(relative_path)`;
    - it empties `out_dir` before writing.
  - `build_patch(scripts_dir: Path, out_dir: Path) -> Path`: runs `run_tool(settings, "Xp3Pack.exe", [str(scripts_dir)])` and expects `scripts_dir.with_suffix(".xp3")`. It moves that file with `os.replace` to `out_dir/patch.xp3` and returns it. If the file is missing, it raises `RuntimeError` with the tool's stdout and stderr. Callers pass `scripts_dir = <dir>/build/scripts` (spec 4.2), so the packed file `build/scripts.xp3` is never the destination itself.
  - `install_patch(patch: Path, game_path: Path, needs_dll: bool, installed_name: str | None, installed_sha: str | None) -> InstallResult`:
    - the name is `installed_name` if that file exists with `installed_sha`; otherwise it's the first of `patch.xp3`, `patch2.xp3`, … that doesn't exist;
    - the file is copied, and its SHA-256 recorded;
    - if `needs_dll`: an existing `version.dll` whose SHA-256 differs from `tool_path("version.dll")` raises `InstallConflict` before anything is copied; otherwise the DLL is copied.
  - `uninstall_patch(game_path: Path, installed_name: str | None, installed_sha: str | None) -> None`: removes the patch only if its hash matches, and removes `version.dll` only if it matches the bundled one.

- [ ] **Step 1: Write the failing tests**

```python
def test_export_writes_only_changed_files_flat(tmp_path, imported_workdir):
    workdir, regions = imported_workdir  # sample at source/scenario/first.ks, SAMPLE_CONFIG
    out = tmp_path / "patch"
    files = KirikiriAdapter(load_settings()).export_scripts(workdir, SAMPLE_CONFIG.to_dict(),
        {"scenario/first.ks": [ExportMessage(0, regions[0].source_hash, "Saber", "Hi")]}, out)
    assert files == [out / "first.ks"]
    assert "【Saber】" in decode_script((out / "first.ks").read_bytes())[0]

def test_export_stale_raises(tmp_path, imported_workdir):
    workdir, _ = imported_workdir
    with pytest.raises(StaleExport):
        KirikiriAdapter(load_settings()).export_scripts(workdir, SAMPLE_CONFIG.to_dict(),
            {"scenario/first.ks": [ExportMessage(0, "0" * 40, None, "Hi")]}, tmp_path / "p")

def test_install_never_overwrites_official_patch(tmp_path, fake_tools):
    game = tmp_path / "ゲーム フォルダ"; game.mkdir()  # Review Focus 4
    (game / "patch.xp3").write_bytes(b"official")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings())
    r1 = a.install_patch(patch, game, False, None, None)
    assert r1.name == "patch2.xp3" and (game / "patch.xp3").read_bytes() == b"official"
    patch.write_bytes(b"ours v2")
    r2 = a.install_patch(patch, game, False, r1.name, r1.sha256)
    assert r2.name == "patch2.xp3" and (game / "patch2.xp3").read_bytes() == b"ours v2"

def test_install_conflicting_dll(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); (game / "version.dll").write_bytes(b"someone else")
    patch = tmp_path / "patch.xp3"; patch.write_bytes(b"ours")
    with pytest.raises(InstallConflict):
        KirikiriAdapter(load_settings()).install_patch(patch, game, True, None, None)
    assert not (game / "patch.xp3").exists()

def test_uninstall_removes_only_ours(tmp_path, fake_tools):
    game = tmp_path / "g"; game.mkdir(); patch = tmp_path / "p.xp3"; patch.write_bytes(b"ours")
    a = KirikiriAdapter(load_settings()); r = a.install_patch(patch, game, True, None, None)
    (game / "patch.xp3").write_bytes(b"changed by user")
    a.uninstall_patch(game, r.name, r.sha256)
    assert (game / "patch.xp3").exists() and not (game / "version.dll").exists()

def test_build_patch_calls_xp3pack(tmp_path, monkeypatch, fake_tools):
    scripts = tmp_path / "build/scripts"; scripts.mkdir(parents=True)
    def fake_run(settings, name, args, cwd=None):
        assert name == "Xp3Pack.exe" and args == [str(scripts)]; scripts.with_suffix(".xp3").write_bytes(b"XP3")
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_run)
    out = KirikiriAdapter(load_settings()).build_patch(scripts, tmp_path / "build")
    assert out == tmp_path / "build/patch.xp3" and out.read_bytes() == b"XP3"
    assert not scripts.with_suffix(".xp3").exists()
```

Add these fixtures to `conftest.py`:
- `fake_tools(tmp_path, request)`:
  - writes dummy `Xp3Pack.exe`, `KirikiriDescrambler.exe` and `version.dll` (bytes `b"bundled dll"`) into `tmp_path / "tools"`;
  - saves the settings file with `tool_dir` pointing there;
  - if the test also uses the `app` fixture (`"app" in request.fixturenames`), it sets `app.state.settings` to the same settings, since that app was built before this fixture ran.
- `imported_workdir(tmp_path)`: writes `tmp_path / "w/source/scenario/first.ks"` = `ks_bytes(SAMPLE_KS, "cp932")`, then returns `(tmp_path / "w", parse(SAMPLE_KS, SAMPLE_CONFIG))`.

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/engines/test_kirikiri_patch.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the four methods.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/engines -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/engines/kirikiri/adapter.py backend/tests/conftest.py backend/tests/engines/test_kirikiri_patch.py && git commit -m "feat: kirikiri export, patch build, safe install"`.

### Task 18: Patch API and launch

**Files:**
- Create: `backend/app/patching.py`, `backend/app/api/patch.py`
- Modify: `backend/app/main_app.py`, `backend/tests/conftest.py` (fixtures `project`, `settings_with_le`, `project_without_exe`)
- Test: `backend/tests/api/test_patch_api.py`

**Interfaces:**
- Consumes (Tasks 6, 8, 12, 17): `wrap_for_export`, `queries.progress`, the adapter methods, `require_host`. Also the fixtures `project_slug` (Task 12; it has `game_exe="game.exe"` and lives under `ゲーム フォルダ`), `sample_game`, `db` and `imported_lines` (Tasks 10 and 14; the 7 sample lines inside `db`'s own project).
- Produces:
  - `patching.py`:
    - `collect_exports(db, project) -> dict[str, list[ExportMessage]]`:
      - it covers lines with status `drafted`, `accepted`, `reviewed` or `approved` and `qc_status != "error"`, excluding orphaned lines;
      - `body` is `wrap_for_export(translation, project.chars_per_line)`, except for `choice` lines, which are not wrapped;
      - `speaker` is `None` in M1 (Character arrives in M2).
    - `readiness(db) -> dict`: returns `queries.progress(db)` (Task 12), with keys `total`, `translated`, `accepted`, `approved`, `needs_you`, `errors`, `warnings`.
    - `build(ctx, settings) -> Path`: exports into `<dir>/build/scripts/` (spec 4.2), then runs `build_patch(<dir>/build/scripts, <dir>/build)`, which yields `<dir>/build/patch.xp3`.
    - `install(ctx, settings) -> InstallResult` and `uninstall(ctx, settings)`: these update the Project's `installed_*` fields.
    - `launch(ctx, settings) -> None`:
      - it runs `subprocess.Popen([exe], cwd=game_path)`, or `Popen([locale_emulator_path, "-run", exe], cwd=game_path)` when one is set. Call it as `subprocess.Popen(args, cwd=...)` (module attribute, these two arguments only), so the test's monkeypatch applies;
      - `exe` is `str(game_path / game_exe)`, which must exist. The Locale Emulator path is not checked; `Popen` reports a missing one;
      - it raises `ValueError("set the game executable first")` when `game_exe` is not set.
  - Routes:

    | Route | Access | Result |
    | :--- | :--- | :--- |
    | `GET /api/projects/{slug}/patch/readiness` | any | readiness dict |
    | `POST /api/projects/{slug}/patch/build` | any | `{"patch": str, "readiness": {...}}`; `409 {"detail":"stale","file"}` on `StaleExport`; `424 {"detail": "<ToolMissing message>"}` |
    | `POST .../patch/install` | host | `{"name"}`; `409` on `InstallConflict` |
    | `POST .../patch/uninstall` | host | `204` |
    | `POST .../launch` | host | `204`; `422` on `ValueError` |

- [ ] **Step 1: Write the failing tests**

```python
def test_error_lines_not_exported(db, imported_lines, project):
    imported_lines[1].translation, imported_lines[1].status, imported_lines[1].qc_status = "Bad", "drafted", "error"
    imported_lines[2].translation, imported_lines[2].status = "Fight", "approved"
    ex = collect_exports(db, project)
    assert [m.ordinal for m in ex["scenario/first.ks"]] == [2]

def test_build_install_uninstall_and_lan_restrictions(client, lan_client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: Path(a[0]).with_suffix(".xp3").write_bytes(b"XP3"))
    assert lan_client.post(f"/api/projects/{project_slug}/patch/build").status_code == 200
    assert lan_client.post(f"/api/projects/{project_slug}/patch/install").status_code == 403
    assert lan_client.post(f"/api/projects/{project_slug}/launch").status_code == 403
    assert client.post(f"/api/projects/{project_slug}/patch/install").json()["name"] == "patch.xp3"
    assert (sample_game / "patch.xp3").read_bytes() == b"XP3"  # Review Focus 4: path with a space and Japanese
    assert client.post(f"/api/projects/{project_slug}/patch/uninstall").status_code == 204
    assert not (sample_game / "patch.xp3").exists()

def test_launch_uses_locale_emulator(client, project_slug, monkeypatch, settings_with_le):
    calls = []
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: calls.append((args, cwd)))
    assert client.post(f"/api/projects/{project_slug}/launch").status_code == 204
    (args, cwd), = calls
    assert args[1:] == ["-run", str(Path(cwd) / "game.exe")] and isinstance(args, list)

def test_launch_without_exe_is_422(client, project_without_exe):
    assert client.post(f"/api/projects/{project_without_exe}/launch").status_code == 422
```

Add these fixtures to `conftest.py`:
- `project(db)`: `db.query(Project).one()`, the Project row of `db`'s own project (the one `imported_lines` fills).
- `settings_with_le(app)`: sets `app.state.settings = app.state.settings.model_copy(update={"locale_emulator_path": "C:/LE/LEProc.exe"})`, then saves it with `save_settings`.
- `project_without_exe(client, sample_game)`: posts `{"title": "No exe", "game_path": str(sample_game)}` to `/api/projects` and returns the slug.

The sample game path for these tests is `sample_game`, which contains `ゲーム フォルダ` (Review Focus 4).

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_patch_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `patching.py` and `api/patch.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/patching.py backend/app/api/patch.py backend/app/main_app.py backend/tests/conftest.py backend/tests/api/test_patch_api.py && git commit -m "feat: patch build/install/launch API"`.

### Task 19: Settings API

**Files:**
- Create: `backend/app/api/settings.py`
- Modify: `backend/app/main_app.py`
- Test: `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Consumes (Tasks 1, 2): `save_settings`, `set_key`, `get_key`, `delete_key`, `require_host`, `app.state.settings_lock`.
- Produces (all updates replace `app.state.settings` with a `model_copy` and save it under the lock):

  | Route | Access | Behaviour |
  | :--- | :--- | :--- |
  | `GET /api/settings` | any | `{"runners": [RunnerConfig + "has_key": bool], "host": {"bind_host","port","workspace_root","locale_emulator_path"}}`. Never returns `access_token` or keys. |
  | `PUT /api/settings/runners [RunnerConfig]` | any | Names must be unique (`422`). Keys of removed runners are deleted. |
  | `PUT /api/settings/runners/{name}/key {key}` | any | `204`; `404` if the runner is unknown |
  | `DELETE /api/settings/runners/{name}/key` | any | `204` |
  | `PUT /api/settings/host {bind_host?, port?, workspace_root?, locale_emulator_path?}` | host | Takes effect on the next start. |

- [ ] **Step 1: Write the failing tests**

```python
RUNNER = {"name": "local", "base_url": "http://127.0.0.1:11434/v1", "model": "qwen"}

def test_runner_key_write_only(lan_client):
    assert lan_client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert lan_client.put("/api/settings/runners/local/key", json={"key": "sk-abc"}).status_code == 204
    body = lan_client.get("/api/settings").text
    assert "sk-abc" not in body and '"has_key":true' in body.replace(" ", "")
    assert "access_token" not in body

def test_duplicate_runner_names_rejected(client):
    assert client.put("/api/settings/runners", json=[RUNNER, RUNNER]).status_code == 422

def test_removed_runner_key_deleted(client):
    client.put("/api/settings/runners", json=[RUNNER]); client.put("/api/settings/runners/local/key", json={"key": "k"})
    client.put("/api/settings/runners", json=[])
    assert get_key("local") is None

def test_host_settings_host_only(client, lan_client):
    assert lan_client.put("/api/settings/host", json={"locale_emulator_path": "C:/x.exe"}).status_code == 403
    assert client.put("/api/settings/host", json={"bind_host": "127.0.0.1"}).status_code == 200
    assert load_settings().bind_host == "127.0.0.1"

def test_no_endpoint_returns_key(client, project_slug):  # spec 11: no endpoint ever returns an API key
    client.put("/api/settings/runners", json=[RUNNER]); client.put("/api/settings/runners/local/key", json={"key": "sk-zzz"})
    for path in ["/api/settings", "/api/projects", f"/api/projects/{project_slug}", "/api/session"]:
        assert "sk-zzz" not in client.get(path).text
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/api/test_settings_api.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `api/settings.py`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/app/api/settings.py backend/app/main_app.py backend/tests/api/test_settings_api.py && git commit -m "feat: settings API with write-only keys"`.

### Task 20: Entry point, `start.bat` and tools

**Files:**
- Create:
  - `backend/main.py`, `backend/frontend_stale.py`, `start.bat`
  - `tools/README.md`, `tools/LICENSE-KirikiriTools.txt`, `tools/Xp3Pack.exe`, `tools/KirikiriDescrambler.exe`, `tools/version.dll`
- Test: `backend/tests/test_main.py`

**Interfaces:**
- Consumes: `create_app`, `load_settings`.
- Produces:
  - `lan_urls(port: int, token: str) -> list[str]`: `http://<ipv4>:<port>/?token=<token>` for each non-loopback IPv4 from `socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)`, deduplicated. On any `OSError` (for example `socket.gaierror`, which macOS often raises for its own hostname), it returns `[]`.
  - `local_url(port: int, token: str) -> str`: `http://127.0.0.1:<port>/?token=<token>`.
  - `main(argv: list[str] | None = None) -> None`: prints the local URL, the LAN URLs, and the line `"Windows Firewall may ask for access: allow Private networks only."`. It opens the local URL with `webbrowser.open` unless `--no-browser` is given, then runs `uvicorn.run(app, host=s.bind_host, port=s.port)`. Call both through their modules (`import uvicorn`, `import webbrowser`), so the tests' monkeypatches apply.
  - `RedactTokenFilter(logging.Filter)`: added to the `uvicorn.access` logger before `uvicorn.run`. It rewrites `token=<value>` to `token=***` in log records, because the access log would otherwise record the token from `/?token=…` requests (spec 8: the token never goes into logs).
  - `backend/frontend_stale.py`:
    - `is_stale(frontend: Path) -> bool`: true when `frontend/dist/index.html` is missing, or is older than the newest mtime among the files under `frontend/src`, `frontend/index.html`, `frontend/package.json` and `frontend/package-lock.json` (whichever exist);
    - run as a script with the frontend folder as its argument, it exits `1` when stale, else `0`.
  - `start.bat` (spec 2.3; the venv is `backend\.venv`, as in Task 1):
    1. if `backend\.venv` is missing: check `py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))"`. On failure, print "Python 3.12 or newer is required." and exit 1. Otherwise run `py -3 -m venv backend\.venv`;
    2. runs `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt`;
    3. runs `backend\.venv\Scripts\python backend\frontend_stale.py frontend`, and when it exits 1, runs `npm ci` and `npm run build` in `frontend\`;
    4. runs `backend\.venv\Scripts\python backend\main.py`.
  - `tools/README.md` names the KirikiriTools release used (tag `1.7`, `https://github.com/arcusmaximus/KirikiriTools/releases/tag/1.7`) and the SHA-256 of `Xp3Pack.exe`, `KirikiriDescrambler.exe` and `version.dll`. The binaries are committed into `tools/` together with their MIT license.

- [ ] **Step 1: Write the failing tests**

```python
def test_urls(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.9", 0)), (2, 1, 6, "", ("127.0.0.1", 0)), (2, 1, 6, "", ("192.168.1.9", 0))])
    assert lan_urls(8765, "tok") == ["http://192.168.1.9:8765/?token=tok"]
    assert local_url(8765, "tok") == "http://127.0.0.1:8765/?token=tok"

def test_lan_urls_survive_resolution_error(monkeypatch):
    def boom(*a, **k): raise socket.gaierror(8, "nodename nor servname provided")
    monkeypatch.setattr("socket.getaddrinfo", boom)
    assert lan_urls(8765, "tok") == []

def test_frontend_staleness(tmp_path):
    (tmp_path / "src").mkdir(); (tmp_path / "src/main.tsx").write_text("x")
    assert is_stale(tmp_path)  # no build yet
    (tmp_path / "dist").mkdir(); (tmp_path / "dist/index.html").write_text("x")
    os.utime(tmp_path / "src/main.tsx", (1000, 1000)); os.utime(tmp_path / "dist/index.html", (2000, 2000))
    assert not is_stale(tmp_path)
    os.utime(tmp_path / "src/main.tsx", (3000, 3000))
    assert is_stale(tmp_path)

def test_main_prints_and_runs(monkeypatch, capsys):
    ran = {}
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [])
    monkeypatch.setattr("uvicorn.run", lambda app, host, port: ran.update(host=host, port=port))
    monkeypatch.setattr("webbrowser.open", lambda url: ran.update(url=url))
    main([])
    out = capsys.readouterr().out
    assert "Private networks only" in out and ran["host"] == "0.0.0.0" and ran["url"].startswith("http://127.0.0.1:8765/?token=")

def test_access_log_redacts_token():
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/1.1" %d', ("1.2.3.4", "GET", "/?token=abc123&x=1", 200), None)
    RedactTokenFilter().filter(rec)
    assert "abc123" not in rec.getMessage() and "token=***" in rec.getMessage()
```

- [ ] **Step 2: Run** `cd backend && .venv/bin/python -m pytest tests/test_main.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `main.py`, `frontend_stale.py`, `start.bat` and `tools/README.md`. Download KirikiriTools release 1.7; this works on any OS, macOS included. Run from the repository root:
  - `curl -fL -o tools/Xp3Pack.exe https://github.com/arcusmaximus/KirikiriTools/releases/download/1.7/Xp3Pack.exe`
  - `curl -fL -o tools/KirikiriDescrambler.exe https://github.com/arcusmaximus/KirikiriTools/releases/download/1.7/KirikiriDescrambler.exe`
  - `curl -fL -o tools/version.dll https://github.com/arcusmaximus/KirikiriTools/releases/download/1.7/version.dll`
  - `curl -fL -o tools/LICENSE-KirikiriTools.txt https://raw.githubusercontent.com/arcusmaximus/KirikiriTools/master/LICENSE`

  Then record the output of `shasum -a 256 tools/Xp3Pack.exe tools/KirikiriDescrambler.exe tools/version.dll` in `tools/README.md`.
- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add backend/main.py backend/frontend_stale.py backend/tests/test_main.py start.bat tools && git commit -m "feat: entry point, start.bat, bundled KirikiriTools"`.

### Task 21: Frontend scaffold, design tokens, shell, API client and session

**Files:**
- Create:
  - `frontend/`, from the `create-vite@9.3.1` `react-ts` template: `package.json`, `package-lock.json`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json`, `.gitignore`, `.oxlintrc.json`, `public/`
  - `frontend/vite.config.ts` (dev proxy from `/api` to `http://127.0.0.1:8765`, plus the Vitest config below), `frontend/index.html` (Google Fonts link for IBM Plex Sans, IBM Plex Sans JP and IBM Plex Mono)
  - `frontend/src/styles/tokens.css`
  - `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/context.ts`
  - `frontend/src/services/api.ts`, `frontend/src/services/session.ts`, `frontend/src/types.ts`
  - `frontend/src/components/layout/ProjectShell.tsx`, `frontend/src/components/layout/NavRail.tsx`
  - `frontend/src/test/setup.ts`, `frontend/src/test/factories.ts`
- Delete (template leftovers): `frontend/src/App.css`, `frontend/src/index.css`, `frontend/src/assets/`, `frontend/README.md`
- Test: `frontend/src/services/session.test.ts`, `frontend/src/services/api.test.ts`, `frontend/src/components/layout/NavRail.test.tsx`

**Interfaces:**
- Consumes the backend routes from Tasks 2, 12, 13, 16B, 18 and 19. Every state-changing request must carry an `Origin` matching `Host` (Decision 16); browsers add it to `fetch` POST, PUT, PATCH and DELETE on their own.
- Pinned packages (current stable releases, checked against npm), installed with `--save-exact`:
  - dependencies: `react@19.3.1`, `react-dom@19.3.1`, `react-router@8.5.0`, `lucide-react@1.61.0`, `@tanstack/react-virtual@3.14.21`;
  - devDependencies: `vite@8.3.5`, `@vitejs/plugin-react@6.1.2`, `typescript@6.0.3`, `@types/react@19.3.0`, `@types/react-dom@19.3.0`, `@types/node@24.19.2`, `tailwindcss@4.3.3`, `@tailwindcss/vite@4.3.3`, `vitest@5.0.5`, `jsdom@30.1.3`, `@testing-library/react@16.3.3`, `@testing-library/dom@10.4.2`, `@testing-library/jest-dom@7.0.1`, `@testing-library/user-event@14.6.8`.
- Test setup:
  - `vite.config.ts` imports `defineConfig` from `vitest/config`, uses the plugins `react()` and `tailwindcss()`, and sets `test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"] }`.
  - `src/test/setup.ts` imports `@testing-library/jest-dom/vitest` and registers `afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); })`.
  - `tsconfig.app.json` adds `"exclude": ["src/**/*.test.ts", "src/**/*.test.tsx", "src/test"]`, so `npm run build` (`tsc -b && vite build`) never type-checks tests.
  - `package.json` gets the script `"test": "vitest run"`.
  - The template sets `erasableSyntaxOnly`, so classes declare their fields explicitly (no constructor parameter properties).
  - Tests import `render`, `screen`, `within`, `waitFor`, `act` and `renderHook` from `@testing-library/react`, `userEvent` from `@testing-library/user-event`, `MemoryRouter` from `react-router`, and the API module as `import * as api from "../../services/api"` (relative to the test file).
- Produces:
  - `tokens.css` defines CSS variables, and the Tailwind theme maps names to them. The values come from the spec's design system ("Supervisor"):

    | Group | Values |
    | :--- | :--- |
    | Colours | `--paper #EEF1F4`, `--surface #FFFFFF`, `--ink #1D2433`, `--muted #5E6878`, `--rule #D6DCE4`, `--indigo #2F4A86`, `--indigo-tint #E6EBF5`, `--moss #4F7A43`, `--ochre #B7862B`, `--crimson #B23A3A`, `--textbox #1F2638`, `--textbox-ink #F2F4F8` |
    | Fonts | `--font-sans: "IBM Plex Sans", "IBM Plex Sans JP", sans-serif`; `--font-mono: "IBM Plex Mono", monospace` |
    | Type scale | body 13/20, Japanese 15/24, meta 12/16, pane title 14/20 semibold, page title 20/28 semibold |
    | Radius | 4px on controls; 6px on the message window only |

    - `tokens.css` starts with `@import "tailwindcss";` and maps the variables into Tailwind 4 with an `@theme` block. There is no `tailwind.config` file.
    - `body` uses the paper background, ink colour, sans font and `font-variant-numeric: tabular-nums`.
    - Rules for every component: no shadows except popovers, no gradients, sentence case, and monospace only in `[[Tn]]` chips and the message window.
  - `types.ts`, matching the backend field names exactly:
    - `ProjectOut` (including `progress` and `last_run`), `LineOut` (including `preview` and `reasons: string[]`), `LineDetail`, `LinesPage {total, items}`, `FileOut {id, relative_path, lines}`;
    - `JobOut` (including `finished_at: string | null`, `stats` and `files`), `EventOut`, `Readiness`;
    - `RunnerConfig & {has_key}`, `HostSettings`, `ImportSummary`.
  - `api.ts`:
    - `class ApiError extends Error`, with fields `status: number` and `body: unknown`, and the constructor `constructor(status: number, body: unknown)`. `body` is the parsed JSON error body, for example `{detail: "host only"}`, or null. The getter `get detail(): string | undefined` returns `body.detail` when it is a string. Components branch on `err.detail`.
    - `request<T>(method, path, body?) -> Promise<T>`: sends JSON with `credentials: "same-origin"`, returns `undefined` for `204`, and throws `ApiError(status, <parsed JSON or null>)` on any non-2xx status.
    - Typed wrappers:
      - projects and import: `listProjects`, `createProject`, `getProject`, `updateProject`, `importProject(slug, encrypted?)`, `getFiles(slug)`;
      - lines: `getLines(slug, params)` (params include `needs_you` and `speaker`), `getLineDetail`, `editLine`, `approveLine`, `retranslateLine`;
      - runs: `runPipeline(slug, scope?)`, `getLatestJob`, `pauseJob`, `resumeJob`, `stopJob`, `getJobLog(slug, id, {after, decisions})`;
      - `openJobStream(slug, id, after, {onLog, onJob}) -> () => void`:
        - it opens an `EventSource` on the URL `/api/projects/{slug}/jobs/{id}/stream?after={after}` and listens with `addEventListener("log" | "job")`;
        - it closes the `EventSource` on a `job` event whose `finished_at` is set. Otherwise the browser reconnects after the server ends the stream;
        - the returned function closes it;
      - patch: `getReadiness`, `buildPatch`, `installPatch`, `uninstallPatch`, `launchGame`;
      - settings: `getSettings`, `putRunners`, `putRunnerKey(name, key)`, `deleteRunnerKey(name)`, `putHostSettings`, `regenerateToken() -> Promise<{token: string}>` (`POST /api/settings/token/regenerate`).
  - `context.ts`: `export const IsHostContext = createContext<boolean>(false)`. Every component reads it from here.
  - `session.ts`: `bootstrapSession(): Promise<{ok: true; isHost: boolean} | {ok: false}>`:
    1. if `location.search` has `token`, call `POST /api/session`, then `history.replaceState` to remove it;
    2. then call `GET /api/session`;
    3. a `401` returns `{ok: false}`.
  - **Routes** (`react-router`), in `App.tsx`:
    - `/p/:slug` renders `ProjectShell`, and redirects to `/p/:slug/run` by default;
    - `App.tsx` also exports `WithSlug({page})`, which renders `page` with `slug` from `useParams`. Every page component takes `{slug: string}`;
    - each page task adds its own route to `App.tsx`: Task 22 `/`, Task 23 `run`, Task 24 `needs-you`, Task 25 `lines`, Task 26 `patch` and `settings`.
  - `NavRail({slug, project})`:
    - a white rail 208px wide with a right rule, showing the project title and a muted "Kirikiri, {total} lines";
    - items with lucide icons: Run (`Play`), Needs you (`Flag`, with `progress.needs_you` as an ochre count when above 0), All lines (`List`), Patch (`Package`), Settings (`Settings`);
    - the active item has a 3px indigo left bar and the indigo tint;
    - "All projects" (`FolderOpen`) sits at the bottom;
    - Spot-check and Setup are not shown in M1.
  - `App.tsx`: while the session is unauthenticated, it shows "Open the link printed by start.bat (it includes the access token)." It provides `IsHostContext` (from `context.ts`).
  - `src/test/factories.ts` (Tasks 23 and 24 add to it):
    - `project(progress)`: a `ProjectOut` (slug `"s"`, title `"Sample"`, `last_run: null`) whose `progress` is all zeros merged with `progress`;
    - `job(overrides)`: a `JobOut` with `{id: 1, stage: "draft", status: "running", chunks_done: 0, chunks_total: 1, created_at: "2026-10-22T00:00:00Z", finished_at: null, log: [], summary: {}, stats: {lines_processed: 0, accepted: 0, retries: 0, tokens_in: null, tokens_out: null, avg_latency_ms: null}, files: []}` merged with `overrides`;
    - `ev(overrides)`: an `EventOut` with `{id: 1, created_at: "2026-10-22T00:00:00Z", stage: "draft", kind: "info", decision: false, message: "m", line_ids: [], data: {}}` merged with `overrides`.

- [ ] **Step 0: Scaffold**:
  1. From the repository root, run `npm create vite@9.3.1 frontend -- --template react-ts --no-interactive --no-immediate`.
  2. Run `cd frontend && npm install`.
  3. Run `cd frontend && npm install --save-exact react@19.3.1 react-dom@19.3.1 react-router@8.5.0 lucide-react@1.61.0 @tanstack/react-virtual@3.14.21`.
  4. Run `cd frontend && npm install --save-exact --save-dev vite@8.3.5 @vitejs/plugin-react@6.1.2 typescript@6.0.3 @types/react@19.3.0 @types/react-dom@19.3.0 @types/node@24.19.2 tailwindcss@4.3.3 @tailwindcss/vite@4.3.3 vitest@5.0.5 jsdom@30.1.3 @testing-library/react@16.3.3 @testing-library/dom@10.4.2 @testing-library/jest-dom@7.0.1 @testing-library/user-event@14.6.8`.
  5. Delete the template leftovers listed under Files, then write the test setup above.
- [ ] **Step 1: Write the failing tests** (Vitest with jsdom; `fetch` mocked with `vi.fn`)

```ts
test("exchanges token from URL and strips it", async () => {
  history.replaceState(null, "", "/?token=abc");
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ is_host: true }));
  vi.stubGlobal("fetch", fetchMock);
  expect(await bootstrapSession()).toEqual({ ok: true, isHost: true });
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ token: "abc" });
  expect(location.search).toBe("");
});

test("401 means not authenticated", async () => {
  history.replaceState(null, "", "/");
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 401 })));
  expect(await bootstrapSession()).toEqual({ ok: false });
});

test("request throws ApiError with status and body", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail: "host only" }, { status: 403 })));
  await expect(request("POST", "/api/x")).rejects.toMatchObject({ status: 403, body: { detail: "host only" }, detail: "host only" });
});

test("openJobStream closes once the job has finished", () => {
  const sources: FakeSource[] = [];
  class FakeSource {
    url: string; closed = false; listeners: Record<string, (e: { data: string }) => void> = {};
    constructor(url: string) { this.url = url; sources.push(this); }
    addEventListener(kind: string, fn: (e: { data: string }) => void) { this.listeners[kind] = fn; }
    close() { this.closed = true; }
  }
  vi.stubGlobal("EventSource", FakeSource);
  const onJob = vi.fn();
  openJobStream("s", 9, 4, { onLog: () => {}, onJob });
  expect(sources[0].url).toBe("/api/projects/s/jobs/9/stream?after=4");
  sources[0].listeners.job({ data: JSON.stringify(job({ id: 9, status: "running" })) });
  expect(sources[0].closed).toBe(false);
  sources[0].listeners.job({ data: JSON.stringify(job({ id: 9, status: "done", finished_at: "2026-10-22T00:00:05Z" })) });
  expect(onJob).toHaveBeenCalledTimes(2);
  expect(sources[0].closed).toBe(true);
});

test("nav rail shows needs-you count and marks active item", () => {
  render(<MemoryRouter initialEntries={["/p/s/needs-you"]}><NavRail slug="s" project={project({ needs_you: 29 })} /></MemoryRouter>);
  expect(screen.getByRole("link", { name: /needs you/i })).toHaveAttribute("aria-current", "page");
  expect(screen.getByText("29")).toBeInTheDocument();
  expect(screen.queryByText(/spot-check/i)).toBeNull();
});
```

The `project`, `job` and `ev` helpers come from `src/test/factories.ts`, described above.

- [ ] **Step 2: Run** `cd frontend && npm test`. Expected: FAIL.
- [ ] **Step 3: Implement** the tokens, `context.ts`, `api.ts`, `session.ts`, `App.tsx`, `ProjectShell` and `NavRail`.
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build`. Expected: PASS, and the build succeeds.
- [ ] **Step 5: Commit** with `git add frontend && git commit -m "feat: frontend scaffold, design tokens, nav rail, API client"` (the template's `frontend/.gitignore` and the root `.gitignore` keep `node_modules/` and `dist/` out).

### Task 22: Projects page and import

**Files:**
- Create: `frontend/src/pages/ProjectsPage.tsx`, `frontend/src/components/projects/NewProjectFlow.tsx`, `frontend/src/components/projects/ImportPanel.tsx`
- Modify: `frontend/src/App.tsx` (route `/` renders `ProjectsPage`)
- Test: `frontend/src/components/projects/ImportPanel.test.tsx`, `frontend/src/components/projects/NewProjectFlow.test.tsx`

**Interfaces:**
- Consumes (Task 21): `listProjects`, `createProject`, `importProject`, `ApiError` (`constructor(status, body)`; read `err.detail` and `err.body`), and `IsHostContext` from `src/context.ts`.
- Produces:
  - **`ProjectsPage`** (at `/`):
    - a plain table: title; a progress bar with "{accepted + approved} of {total} done"; an ochre Needs you count; and last run, from `ProjectOut.last_run` ("{Finished, Stopped or Failed}, {date}", or "Never"). Each row links to `/p/:slug/run`.
    - Below the table, `NewProjectFlow` is always shown on `/`, so the first screen can create a project.
  - **`NewProjectFlow`:** three numbered steps. The numbering is genuine, because this is a sequence.
    1. "Point at the game", with the fields title, game folder (helper "The folder with the game's .exe and .xp3 files"), extracted scripts folder (optional; helper "Only for encrypted games. Extract with GARbro or KrkrExtract first.") and game exe (optional).
    2. "Import and prepare", explanatory text.
    3. "Run the pipeline", explanatory text.

    The button "Create project and import" creates the project, runs `ImportPanel`'s import, then navigates to `/p/:slug/run`. LAN clients see "Creating projects works only on the PC running Game Translator." and no button. A `422` shows `detail`.
  - **`ImportPanel({slug, autoStart?})`:** a summary line ("Kept X, moved X, new X, orphaned X") and a notice when `needs_unencrypted_dll` is set: "Encrypted game: version.dll will be installed with the patch."
    - `409 needs_encryption_answer` shows a checkbox, "This game uses encrypted archives", with Continue, which re-posts with `encrypted`.
    - `409 encrypted` shows `message`.
    - `422 parse_error` shows "file:line reason".

- [ ] **Step 1: Write the failing tests**

```tsx
test("asks encryption question then re-posts", async () => {
  const imp = vi.spyOn(api, "importProject")
    .mockRejectedValueOnce(new ApiError(409, { detail: "needs_encryption_answer" }))
    .mockResolvedValueOnce({ kept: 0, moved: 0, new: 7, orphaned: 0, needs_unencrypted_dll: true });
  render(<ImportPanel slug="s" />);
  await userEvent.click(screen.getByRole("button", { name: /import/i }));
  await userEvent.click(await screen.findByLabelText(/uses encrypted archives/i));
  await userEvent.click(screen.getByRole("button", { name: /continue/i }));
  expect(imp).toHaveBeenLastCalledWith("s", true);
  expect(await screen.findByText(/new 7/i)).toBeInTheDocument();
  expect(screen.getByText(/version\.dll will be installed/)).toBeInTheDocument();
});

test("parse error shows file and line", async () => {
  vi.spyOn(api, "importProject").mockRejectedValue(new ApiError(422, { detail: "parse_error", file: "a.ks", line: 2, reason: "unclosed tag" }));
  render(<ImportPanel slug="s" />);
  await userEvent.click(screen.getByRole("button", { name: /import/i }));
  expect(await screen.findByText("a.ks:2 unclosed tag")).toBeInTheDocument();
});

test("LAN client sees no create button", () => {
  render(<IsHostContext.Provider value={false}><MemoryRouter><NewProjectFlow /></MemoryRouter></IsHostContext.Provider>);
  expect(screen.getByText(/only on the PC running Game Translator/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /create project/i })).toBeNull();
});
```

- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/projects`. Expected: FAIL.
- [ ] **Step 3: Implement** the page and the two components, and add the `/` route to `App.tsx`.
- [ ] **Step 4: Run** `cd frontend && npm test`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add frontend/src/pages/ProjectsPage.tsx frontend/src/components/projects frontend/src/App.tsx && git commit -m "feat: projects page with new-project flow and import"`.

### Task 23: Run screen with live agent activity

**Files:**
- Create:
  - `frontend/src/pages/RunPage.tsx`
  - `frontend/src/components/run/useRunStream.ts`, `frontend/src/components/run/RunHeader.tsx`, `frontend/src/components/run/PipelineStrip.tsx`
  - `frontend/src/components/run/ActivityLog.tsx`, `frontend/src/components/run/RunSidebar.tsx`
- Modify: `frontend/src/App.tsx` (route `/p/:slug/run` renders `RunPage`)
- Test: `frontend/src/components/run/RunHeader.test.tsx`, `frontend/src/components/run/ActivityLog.test.tsx`, `frontend/src/components/run/useRunStream.test.ts`

**Interfaces:**
- Consumes (Task 21): `runPipeline`, `getLatestJob`, `pauseJob`, `resumeJob`, `stopJob`, `getJobLog`, `openJobStream` (which closes itself once `finished_at` is set), `getProject`, `ApiError.detail`, `JobOut`, `EventOut`, and the `job()`/`ev()` factories in `src/test/factories.ts`.
- Produces:
  - **`useRunStream(slug)`** returns `{job: JobOut | null, events: EventOut[], start(), pause(), resume(), stop()}`.
    - On mount, `getLatestJob` (a `404` means `job = null`), then `getJobLog(after=0)`.
    - If `job.finished_at` is null, `openJobStream(after=lastEventId)`: `onLog` appends, `onJob` replaces `job`. A finished job opens no stream.
    - `start()` calls `runPipeline` and then opens the stream.
    - The stream closes when the component unmounts.
  - **`RunHeader({job, onStart, onPause, onResume, onStop})`**:
    - **The title row:** "Run" plus a state dot and text ("Running, draft stage", "Paused", "Stopping", "Stopped", "Finished", "Failed", or "Not run yet"), then muted "{elapsed}, started {HH:mm}". Elapsed is `(finished_at ?? now) − created_at`.
    - **Buttons:**

      | Job state | Buttons |
      | :--- | :--- |
      | none, or `finished_at` set | primary "Run pipeline" |
      | `running` / `queued` | secondary "Pause" (lucide `Pause`) and outlined crimson "Stop" (`Square`) |
      | `paused` | primary "Resume" (`Play`) and "Stop" |
      | `cancelled` with `finished_at` null | no buttons; muted "Stopping after the current chunk" |

    - Muted 12px under the title: "Pause finishes the current chunk and waits. Stop ends the run; finished work is kept."
    - A `409` from Run pipeline shows "Choose a draft runner in Settings first." when `err.detail === "no draft runner"`, and "A run is already active." when `err.detail === "a run is already active"`.
  - **`PipelineStrip({job, progress})`** is one line:
    - "Draft {job.stats.lines_processed} of {sum of job.files totals}" (indigo while running, a moss check when done);
    - › "QC {job.stats.lines_processed} checked" (M1 checks every drafted line as it is saved);
    - › on the right "{progress.accepted} accepted" (moss) and "{progress.needs_you} need you" (ochre).

    M2 and M3 add their stages to this component.
  - **`ActivityLog({events, view, onViewChange})`**:
    - **Header row:** the title "What the agents are doing", a "Decisions" | "Verbose" segmented control (Decisions is the default), and a "Follow live" switch.
    - **Filter row:** stage chips; "All" plus each stage that appears in `events`.
    - **Rows:** a muted time (`HH:mm:ss`), the stage in its stage colour, and the message. Rows of kind `retry` or `failed` use ochre or crimson message text.
    - **Decision rows** with `data.note` show it below, indented, with a 2px left bar in the stage colour and no background. A `data.diff = {before, after}` renders as a crimson strikethrough line and a moss line.
    - The Decisions view shows only `decision` events. An empty Decisions view in M1 says "No decisions yet. Switch to Verbose to see every step."
    - "Follow live" scrolls to the newest row whenever events change, with `lastRowRef.current?.scrollIntoView?.({ block: "end" })`. The optional call matters because jsdom has no `scrollIntoView`. Scrolling up by more than 40px turns it off.
    - While the job is running, the last row is "Waiting for reply" with a pulsing indigo dot.
  - **`RunSidebar({job, progress})`**:
    - "This run": label/value rows, with a dash when null:
      - lines processed (`job.stats.lines_processed`);
      - accepted so far (`job.stats.accepted`);
      - need you (`progress.needs_you`);
      - retries;
      - "{tin} in, {tout} out" tokens, with k/M formatting;
      - average reply in seconds.
    - "Files": each `job.files` entry with a 2px progress line (moss when complete, indigo while in progress) and a word ("done", "{pct}%", "waiting").
  - **`RunPage({slug})`:** the header, then the strip, then a two-column body: `ActivityLog`, which grows, and `RunSidebar` at 320px with a left rule. It loads `progress` with `getProject(slug)` on mount and again whenever the job's `status` or `finished_at` changes.

- [ ] **Step 1: Write the failing tests**

```tsx
test("header buttons follow job state", async () => {
  const handlers = { onStart: vi.fn(), onPause: vi.fn(), onResume: vi.fn(), onStop: vi.fn() };
  const { rerender } = render(<RunHeader job={null} {...handlers} />);
  await userEvent.click(screen.getByRole("button", { name: "Run pipeline" }));
  expect(handlers.onStart).toHaveBeenCalled();
  rerender(<RunHeader job={job({ status: "running" })} {...handlers} />);
  await userEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(handlers.onPause).toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
  rerender(<RunHeader job={job({ status: "paused" })} {...handlers} />);
  expect(screen.getByRole("button", { name: "Resume" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Run pipeline" })).toBeNull();
  rerender(<RunHeader job={job({ status: "cancelled", finished_at: null })} {...handlers} />);
  expect(screen.getByText("Stopping after the current chunk")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<RunHeader job={job({ status: "cancelled", finished_at: "2026-10-22T00:01:00Z" })} {...handlers} />);
  expect(screen.getByRole("button", { name: "Run pipeline" })).toBeInTheDocument();
});

test("decisions view hides verbose events and shows notes", async () => {
  const note = "Invalid reply: no valid entry after one retry";
  const events = [
    ev({ id: 1, kind: "chunk_sent", message: "Chunk 1 of 1 sent: scenario/first.ks, lines 0 to 6, local (qwen)" }),
    ev({ id: 2, kind: "failed", decision: true, message: `Lines #3 failed: ${note}`, data: { note } }),
  ];
  const { rerender } = render(<ActivityLog events={events} view="decisions" onViewChange={() => {}} />);
  expect(screen.queryByText(/Chunk 1 of 1 sent/)).toBeNull();
  expect(screen.getByText(note)).toBeInTheDocument();
  rerender(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />);
  expect(screen.getByText(/Chunk 1 of 1 sent/)).toBeInTheDocument();
});

test("stage chip filters rows", async () => {
  const events = [ev({ id: 1, stage: "draft", message: "a" }), ev({ id: 2, stage: "qc", message: "b" })];
  render(<ActivityLog events={events} view="verbose" onViewChange={() => {}} />);
  await userEvent.click(screen.getByRole("button", { name: "QC" }));
  expect(screen.queryByText("a")).toBeNull();
  expect(screen.getByText("b")).toBeInTheDocument();
});
```

```ts
test("useRunStream loads history then streams new events", async () => {
  vi.spyOn(api, "getLatestJob").mockResolvedValue(job({ id: 9, status: "running" }));
  vi.spyOn(api, "getJobLog").mockResolvedValue([ev({ id: 1 }), ev({ id: 2 })]);
  let handlers: any;
  vi.spyOn(api, "openJobStream").mockImplementation((_s, _id, after, h) => { handlers = { after, ...h }; return () => {}; });
  const { result } = renderHook(() => useRunStream("s"));
  await waitFor(() => expect(handlers.after).toBe(2));
  act(() => handlers.onLog(ev({ id: 3 })));
  act(() => handlers.onJob(job({ id: 9, status: "done" })));
  expect(result.current.events.map(e => e.id)).toEqual([1, 2, 3]);
  expect(result.current.job?.status).toBe("done");
});

test("useRunStream opens no stream for a finished job", async () => {
  vi.spyOn(api, "getLatestJob").mockResolvedValue(job({ id: 9, status: "done", finished_at: "2026-10-22T00:01:00Z" }));
  vi.spyOn(api, "getJobLog").mockResolvedValue([ev({ id: 1 })]);
  const open = vi.spyOn(api, "openJobStream");
  const { result } = renderHook(() => useRunStream("s"));
  await waitFor(() => expect(result.current.events).toHaveLength(1));
  expect(open).not.toHaveBeenCalled();
});
```

The `job(overrides)` and `ev(overrides)` factories already exist in `src/test/factories.ts` (Task 21).

- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/run`. Expected: FAIL.
- [ ] **Step 3: Implement** the hook, components and page, and add the `run` route to `App.tsx`.
- [ ] **Step 4: Run** `cd frontend && npm test`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add frontend/src/pages/RunPage.tsx frontend/src/components/run frontend/src/App.tsx && git commit -m "feat: run screen with live agent log, pause, resume, stop"`.

### Task 24: Needs you screen and message window

**Files:**
- Create: `frontend/src/pages/NeedsYouPage.tsx`, `frontend/src/components/lines/MessageWindow.tsx`, `frontend/src/components/needs/NeedsList.tsx`, `frontend/src/components/needs/NeedsDetail.tsx`
- Modify: `frontend/src/test/factories.ts` (adds `line`, `detail`), `frontend/src/App.tsx` (route `/p/:slug/needs-you` renders `NeedsYouPage`)
- Test: `frontend/src/components/lines/MessageWindow.test.tsx`, `frontend/src/components/needs/NeedsYou.test.tsx`

**Interfaces:**
- Consumes (Tasks 13, 21): `getLines(slug, {needs_you: true})` (each item carries `reasons: string[]`, its reason labels), `getLineDetail`, `approveLine`, `editLine`, `retranslateLine`, `getProject`.
- Produces:
  - **`MessageWindow({speaker, preview})`**:
    - the dark textbox, `--textbox` background, 6px radius;
    - a name-plate tab (indigo) when `speaker` is set;
    - each entry of `preview.lines` is a separate line, in `--font-mono`;
    - the text area is exactly `${preview.chars_per_line}ch` wide;
    - under it, muted "Fits in {n} of {lines_per_box} lines", or, when `!fits`, crimson "Overflows: {n} of {lines_per_box} lines";
    - with no translation: muted "Not translated yet".
  - **`NeedsList`:** the title "Needs you" and muted "{total} lines the agents left for you".
    - Each row is an `<li>` showing the file and number, the truncated Japanese, and a chip with `line.reasons[0]`.
    - Chip colours: "Flag" is ochre, "Orphaned" is muted, and every other label is crimson.
    - The selected row has the indigo bar and tint.
  - **`NeedsDetail({slug, lineId, onDone})`**, rendered inside `<section aria-label="Line detail">`:
    - a muted header "{file}, line {n}, {line_type}" and the hint "J / K next, previous";
    - the context: `before`, then the current line in bold Japanese, then `after`, with English under each in muted text;
    - `MessageWindow` for the current translation;
    - "Why it's here": each `reasons` entry (`label`: `message`), then each `responses` note with a 2px bar and a meta line "{Stage}, {author}, {relative time}";
    - actions: primary "Approve as is" (`approveLine`), "Edit" (reveals a textarea, Save calls `editLine`), "Re-translate" (`retranslateLine`, then reload the detail).
    - After Approve or Save, the line leaves the queue and the next one is selected (`onDone`).
  - **`NeedsYouPage({slug})`:** the list (360px) and the detail, side by side. `J` and `K` move the selection, unless focus is in a textarea or input. An empty queue shows "Nothing needs you. {accepted} lines accepted." with a link to Run. It calls `getProject(slug)` only when the queue is empty, to get `progress.accepted`, so tests of a non-empty queue need not mock it.
  - `src/test/factories.ts` gains:
    - `line(id, overrides?)`: a `LineOut` with `{id, file_id: 1, file_path: "scenario/first.ks", ordinal: id, line_type: "narration", speaker_raw: null, source: "原文" + id, translation: null, status: "drafted", qc_status: "clean", qc_issues: [], flags: [], note: null, reasons: [], preview: {lines: [], fits: true, chars_per_line: 60, lines_per_box: 3}}` merged with `overrides`. `translation` defaults to null; Task 25 types into empty textareas.
    - `detail(id, overrides?)`: a `LineDetail` with `{line: line(id), before: [], after: [], responses: [], reasons: []}` merged with `overrides`.

- [ ] **Step 1: Write the failing tests**

```tsx
test("message window renders wrapped lines at the game's width", () => {
  render(<MessageWindow speaker="Ren" preview={{ lines: ["The cultural festival's tomorrow, right?", "You ready?"], fits: true, chars_per_line: 60, lines_per_box: 3 }} />);
  expect(screen.getByText("Ren")).toBeInTheDocument();
  expect(screen.getByTestId("message-text")).toHaveStyle({ width: "60ch" });
  expect(screen.getByText("Fits in 2 of 3 lines")).toBeInTheDocument();
});

test("overflow is called out", () => {
  render(<MessageWindow speaker={null} preview={{ lines: ["a", "b", "c", "d"], fits: false, chars_per_line: 60, lines_per_box: 3 }} />);
  expect(screen.getByText("Overflows: 4 of 3 lines")).toBeInTheDocument();
});

test("approve as is removes the line and selects the next", async () => {
  vi.spyOn(api, "getLines").mockResolvedValue({ total: 2, items: [line(1, { reasons: ["Missing voice tag"] }), line(2, { reasons: ["Flag"] })] });
  vi.spyOn(api, "getLineDetail").mockImplementation(async (_s, id) => detail(id, { reasons: [{ kind: "qc", label: "Missing voice tag", message: 'Missing tag [voice storage="s01"]' }] }));
  const approve = vi.spyOn(api, "approveLine").mockResolvedValue({ ...line(1), status: "approved" });
  render(<MemoryRouter><NeedsYouPage slug="s" /></MemoryRouter>);
  const pane = await screen.findByRole("region", { name: "Line detail" });
  expect(await within(pane).findByText(/Missing voice tag: Missing tag/)).toBeInTheDocument();
  expect(within(screen.getAllByRole("listitem")[0]).getByText("Missing voice tag")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Approve as is" }));
  expect(approve).toHaveBeenCalledWith("s", 1);
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith("s", 2));
});

test("J and K move selection", async () => {
  vi.spyOn(api, "getLines").mockResolvedValue({ total: 2, items: [line(1), line(2)] });
  vi.spyOn(api, "getLineDetail").mockImplementation(async (_s, id) => detail(id));
  render(<MemoryRouter><NeedsYouPage slug="s" /></MemoryRouter>);
  await screen.findAllByRole("listitem");
  await userEvent.keyboard("j");
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith("s", 2));
  await userEvent.keyboard("k");
  await waitFor(() => expect(api.getLineDetail).toHaveBeenLastCalledWith("s", 1));
});

test("empty queue shows the plain message", async () => {
  vi.spyOn(api, "getLines").mockResolvedValue({ total: 0, items: [] });
  vi.spyOn(api, "getProject").mockResolvedValue(project({ accepted: 6, needs_you: 0 }));
  render(<MemoryRouter><NeedsYouPage slug="s" /></MemoryRouter>);
  expect(await screen.findByText("Nothing needs you. 6 lines accepted.")).toBeInTheDocument();
});
```

The `line` and `detail` factories are described above.

- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/lines src/components/needs`. Expected: FAIL.
- [ ] **Step 3: Implement** the components, the page and the two factories, and add the `needs-you` route to `App.tsx`.
- [ ] **Step 4: Run** `cd frontend && npm test`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add frontend/src/pages/NeedsYouPage.tsx frontend/src/components/lines/MessageWindow.tsx frontend/src/components/lines/MessageWindow.test.tsx frontend/src/components/needs frontend/src/test/factories.ts frontend/src/App.tsx && git commit -m "feat: needs-you queue with message window and agent notes"`.

### Task 25: All lines grid

**Files:**
- Create: `frontend/src/pages/AllLinesPage.tsx`, `frontend/src/components/lines/LineGrid.tsx`, `frontend/src/components/lines/useLinePages.ts`, `frontend/src/components/lines/FilterBar.tsx`
- Modify: `frontend/src/App.tsx` (route `/p/:slug/lines` renders `AllLinesPage`)
- Test: `frontend/src/components/lines/LineGrid.test.tsx`, `frontend/src/components/lines/useLinePages.test.ts`

**Interfaces:**
- Consumes (Tasks 13, 21, 24): `getLines`, `getFiles`, `editLine`, `approveLine`, `retranslateLine`, and the `line(id)` factory (its `translation` defaults to null).
- Produces:
  - `useLinePages(slug, filters)`:
    - it returns `{total, rowAt(i): LineOut | undefined, ensure(start, end): Promise<void>, replace(line)}`;
    - on mount, and whenever `JSON.stringify(filters)` changes, it clears the cache and fetches page 0 (`offset 0, limit 200`) to learn `total`. The cache is keyed on the serialized filters, never on object identity;
    - `ensure` fetches any missing 200-row pages in the range (`offset = page*200`) and caches them in a `Map`.
  - `LineGrid({slug, filters, initialRect?})`:
    - a `@tanstack/react-virtual` list (estimated row height 64), with these columns: #, speaker, Japanese (read-only, whitespace preserved), English (a `<textarea>` showing `translation ?? ""`), and state. State shows a status shape and word, a QC icon, a flag icon, and a speech icon (`MessageSquareText`) when `note` is set, each with a tooltip;
    - `initialRect` is passed to `useVirtualizer({ initialRect })`. It is the test hook for jsdom, which has no layout;
    - saving happens when the textarea loses focus and its value differs from the row's `translation ?? ""` (`editLine`, then `replace`). A row saved by `Ctrl+Enter` is not saved again on the blur that follows.
  - Hotkeys on the grid container, each calling `preventDefault`. They match on `e.code`, so `Alt+R` also works in macOS browsers, where the key gives `®`:

    | Key | Action |
    | :--- | :--- |
    | `Ctrl+Enter` | save if changed, `approveLine`, focus the next row |
    | `Alt+ArrowDown` / `Alt+ArrowUp` | move focus |
    | `Alt+R` (`e.code === "KeyR"`) | `retranslateLine`, then replace the row |

  - `FilterBar`:
    - a file select filled from `getFiles(slug)` (`relative_path`, sending `file_id`);
    - a speaker text box (an exact match on `speaker_raw`, sending `speaker`);
    - a status select (`untranslated`, `drafted`, `accepted`, `reviewed`, `approved`, `orphaned`);
    - a QC select;
    - a debounced (300 ms) search box.

    The "flagged" filter waits for M3.

- [ ] **Step 1: Write the failing tests**

```ts
test("useLinePages fetches page 0 on mount, then pages of 200 on demand, cached", async () => {
  const get = vi.spyOn(api, "getLines").mockResolvedValue({ total: 450, items: Array.from({ length: 200 }, (_, i) => line(i)) });
  const filters = {};
  const { result } = renderHook(() => useLinePages("s", filters));
  await waitFor(() => expect(result.current.total).toBe(450));
  expect(get).toHaveBeenNthCalledWith(1, "s", expect.objectContaining({ offset: 0, limit: 200 }));
  await act(() => result.current.ensure(250, 260));
  expect(get).toHaveBeenNthCalledWith(2, "s", expect.objectContaining({ offset: 200, limit: 200 }));
  await act(() => result.current.ensure(210, 220));
  expect(get).toHaveBeenCalledTimes(2);
});
```

```tsx
const FILTERS = {};

async function renderGrid(lines: LineOut[]) {
  vi.spyOn(api, "getLines").mockResolvedValue({ total: lines.length, items: lines });
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(
    { x: 0, y: 0, top: 0, left: 0, width: 1000, height: 800, right: 1000, bottom: 800, toJSON: () => ({}) } as DOMRect);
  render(<div style={{ height: 800 }}><LineGrid slug="s" filters={FILTERS} initialRect={{ width: 1000, height: 800 }} /></div>);
  return screen.findAllByRole("textbox");
}

test("Ctrl+Enter saves, approves and moves focus", async () => {
  const edit = vi.spyOn(api, "editLine").mockImplementation(async (_s, id, t) => ({ ...line(id), translation: t, status: "reviewed" }));
  const approve = vi.spyOn(api, "approveLine").mockImplementation(async (_s, id) => ({ ...line(id), status: "approved" }));
  const [first, second] = await renderGrid([line(0), line(1)]);
  await userEvent.type(first, "Hello");
  await userEvent.keyboard("{Control>}{Enter}{/Control}");
  expect(edit).toHaveBeenCalledTimes(1);
  expect(edit).toHaveBeenCalledWith("s", 0, "Hello");
  expect(approve).toHaveBeenCalledWith("s", 0);
  expect(second).toHaveFocus();
});

test("Alt+R retranslates current row", async () => {
  vi.spyOn(api, "retranslateLine").mockResolvedValue({ ...line(0), translation: "EN0", status: "drafted" });
  const [first] = await renderGrid([line(0)]);
  first.focus();
  await userEvent.keyboard("{Alt>}r{/Alt}");
  expect(await screen.findByDisplayValue("EN0")).toBeInTheDocument();
});
```

- [ ] **Step 2: Run** `cd frontend && npm test -- src/components/lines`. Expected: FAIL.
- [ ] **Step 3: Implement** the page, the hook and the components, and add the `lines` route to `App.tsx`.
- [ ] **Step 4: Run** `cd frontend && npm test`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add frontend/src/pages/AllLinesPage.tsx frontend/src/components/lines/LineGrid.tsx frontend/src/components/lines/LineGrid.test.tsx frontend/src/components/lines/useLinePages.ts frontend/src/components/lines/useLinePages.test.ts frontend/src/components/lines/FilterBar.tsx frontend/src/App.tsx && git commit -m "feat: all-lines virtualized grid with hotkeys"`.

### Task 26: Patch and Settings screens

**Files:**
- Create: `frontend/src/pages/PatchPage.tsx`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/components/settings/PipelineStages.tsx`, `frontend/src/components/settings/RunnerEditor.tsx`, `frontend/src/components/settings/HostAccess.tsx`
- Modify: `frontend/src/App.tsx` (routes `/p/:slug/patch` and `/p/:slug/settings`)
- Test: `frontend/src/pages/PatchPage.test.tsx`, `frontend/src/components/settings/RunnerEditor.test.tsx`, `frontend/src/components/settings/PipelineStages.test.tsx`, `frontend/src/components/settings/HostAccess.test.tsx`

**Interfaces:**
- Consumes (Task 21): the readiness, build, install, uninstall and launch calls; the settings calls, including `regenerateToken`; `updateProject`; `ApiError.detail`; and `IsHostContext` from `src/context.ts`.
- Produces:
  - **`PatchPage({slug})`**, which calls only `getReadiness(slug)` on mount:
    - **"What ships"**: a plain list with status shapes:
      - "{accepted} accepted by the pipeline";
      - "{approved} approved by you";
      - "{needs_you} still need you. They ship as the agent's current version.", with a link to Needs you;
      - "{errors} errors. They ship as the original Japanese.";
      - "{total − translated} untranslated".
    - A stacked bar of those shares.
    - **Build** (any client) shows the patch path, or the `stale` message "Settings changed since import: import again first." (when `err.detail === "stale"`), or the `424` tool message (`err.detail`).
    - The buttons are labelled exactly "Build", "Install", "Uninstall" and "Launch". **Install, Uninstall, Launch** are disabled for LAN clients with the title "host only".
  - **`SettingsPage({slug})`** sections, in order:
    1. **"Pipeline"**: `PipelineStages({slug, stageRunners, runners})`.
       - A table of Stage, What it does, Runner (select). M1 shows the Draft row ("Translates every line from the Japanese"), with a select labelled "Draft runner".
       - The select saves on change, with no Save button: `updateProject(slug, {stage_runners: {...stageRunners, draft: value}})`.
       - A muted line underneath reads "Lines that come through clean are accepted automatically. Every stage explains non-obvious choices in a short note."
    2. **"Runners"** (`RunnerEditor({runners, onSaved})`):
       - a table of name, endpoint, model, JSON mode, parallel, timeout, with add and remove; Save calls `putRunners`;
       - a write-only key field per runner (`type="password"`, always empty, labelled "API key for {name}"). "Set key" reads the value, clears the field at once (before awaiting), calls `putRunnerKey(name, key)`, and shows "Key set". When `has_key` is set, the row shows "Key set" and a Clear button.
    3. **"Text box"**: `chars_per_line` and `lines_per_box`.
    4. **"Style guide"**: a textarea.
    5. **"Parser"**: a JSON textarea, validated with `JSON.parse` before saving, plus the note "Changing boundaries or choice tags needs a new import."
    6. **"Host and access"**, rendered only when `IsHostContext` is true: `HostAccess({host})`.
       - Fields: bind host, port, workspace root, Locale Emulator, and "Takes effect after restart."
       - A "Regenerate token" button (spec 8). It calls `regenerateToken()` and shows the new link `http://127.0.0.1:{port}/?token={token}`, with "Every session has ended, including this one. Open the new link."

- [ ] **Step 1: Write the failing tests**

```tsx
test("LAN client cannot install or launch but can build", async () => {
  vi.spyOn(api, "getReadiness").mockResolvedValue({ total: 7, translated: 6, accepted: 5, approved: 1, needs_you: 1, errors: 1, warnings: 0 });
  render(<IsHostContext.Provider value={false}><MemoryRouter><PatchPage slug="s" /></MemoryRouter></IsHostContext.Provider>);
  expect(await screen.findByText(/5 accepted by the pipeline/)).toBeInTheDocument();
  expect(screen.getByText(/1 still need you/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Install" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Uninstall" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Launch" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Build" })).toBeEnabled();
});

test("draft runner select saves on change", async () => {
  const upd = vi.spyOn(api, "updateProject").mockResolvedValue(project({}));
  const runner = { name: "local", type: "api", base_url: "http://x/v1", model: "m", json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false } as const;
  render(<PipelineStages slug="s" stageRunners={{}} runners={[runner]} />);
  await userEvent.selectOptions(screen.getByLabelText("Draft runner"), "local");
  expect(upd).toHaveBeenCalledWith("s", { stage_runners: { draft: "local" } });
});

test("regenerate token shows the new link", async () => {
  vi.spyOn(api, "regenerateToken").mockResolvedValue({ token: "new-tok" });
  render(<HostAccess host={{ bind_host: "0.0.0.0", port: 8765, workspace_root: "C:/ws", locale_emulator_path: null }} />);
  await userEvent.click(screen.getByRole("button", { name: "Regenerate token" }));
  expect(await screen.findByText("http://127.0.0.1:8765/?token=new-tok")).toBeInTheDocument();
});

test("key field is write-only", async () => {
  const put = vi.spyOn(api, "putRunnerKey").mockResolvedValue(undefined);
  render(<RunnerEditor runners={[{ name: "local", type: "api", base_url: "http://x/v1", model: "m", json_mode: true, max_concurrency: 2, timeout_s: 120, has_key: false }]} onSaved={() => {}} />);
  const field = screen.getByLabelText(/api key for local/i);
  expect(field).toHaveAttribute("type", "password");
  await userEvent.type(field, "sk-1");
  await userEvent.click(screen.getByRole("button", { name: /set key/i }));
  expect(put).toHaveBeenCalledWith("local", "sk-1");
  expect(field).toHaveValue("");
});
```

Put the tests in the files listed under Test: the first in `PatchPage.test.tsx`, "key field is write-only" in `RunnerEditor.test.tsx`, the select test in `PipelineStages.test.tsx`, and the token test in `HostAccess.test.tsx`.

- [ ] **Step 2: Run** `cd frontend && npm test -- src/pages src/components/settings`. Expected: FAIL.
- [ ] **Step 3: Implement** the pages and components, and add the `patch` and `settings` routes to `App.tsx`.
- [ ] **Step 4: Run** `cd frontend && npm test && npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** with `git add frontend/src/pages/PatchPage.tsx frontend/src/pages/PatchPage.test.tsx frontend/src/pages/SettingsPage.tsx frontend/src/components/settings frontend/src/App.tsx && git commit -m "feat: patch and settings screens"`.

### Task 27: End-to-end smoke test

**Files:**
- Create: `frontend/playwright.config.ts`, `frontend/e2e/smoke.spec.ts`, `frontend/e2e/fake_openai.py`, `frontend/e2e/seed.py`
- Modify: `frontend/package.json` (devDependency `@playwright/test@1.64.1`, script `"e2e": "playwright test"`), `frontend/package-lock.json`, `frontend/.gitignore` (append `test-results/` and `playwright-report/`)

**Interfaces:**
- Consumes: the whole app, the backend venv (`backend/.venv`, Task 1), `backend/tests/fixtures.py` and `backend/tests/helpers/xp3.py`.
- Produces:
  - `fake_openai.py`: a FastAPI app on `127.0.0.1:8799`, started with `uvicorn.run` from its `__main__`.
    - `GET /health` returns `200 {"ok": true}`; Playwright waits on it.
    - `POST /v1/chat/completions` parses the `{{lines}}` JSON array out of the user message. The array starts right after `Translate these lines:\n`; decode it with `json.JSONDecoder().raw_decode`.
    - It replies `{"<id>": {"text": "EN <id>", "note": "fake note <id>"}}`, with `usage: {prompt_tokens: 100, completion_tokens: 20}`.
  - `seed.py <dir>`: prepares the e2e world before the backend starts. It inserts `<repo>/backend` into `sys.path` so it can import `tests.fixtures` and `tests.helpers.xp3`. Then it:
    - deletes `<dir>` if present;
    - writes `<dir>/game/game.exe` (`b"MZ"`) and `<dir>/game/data.xp3` holding `scenario/first.ks` = `SAMPLE_KS` in CP932;
    - writes `<dir>/config/settings.json` = `{"access_token": "e2e-token", "runners": [{"name": "fake", "base_url": "http://127.0.0.1:8799/v1", "model": "fake"}]}`;
    - creates `<dir>/workspace/`.
  - `playwright.config.ts`. Playwright starts `webServer` entries before `globalSetup`, so seeding happens in the backend's webServer command, and there is no `globalSetup`.
    - Top-level constants, which are pure and identical in the runner and the workers:
      - `E2E_DIR = path.join(os.tmpdir(), "gt-e2e")`;
      - `PY = process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python" : "../backend/.venv/bin/python"`;
      - `process.env.GT_FIXTURE_GAME = path.join(E2E_DIR, "game")`.
    - `webServer[0]`: ``command: `${PY} e2e/fake_openai.py` ``, `url: "http://127.0.0.1:8799/health"`.
    - `webServer[1]`: ``command: `${PY} e2e/seed.py ${E2E_DIR} && ${PY} ../backend/main.py --no-browser` ``, `url: "http://127.0.0.1:8765/api/session"` (a `401` counts as ready), `env: { GT_CONFIG_DIR: path.join(E2E_DIR, "config"), GT_WORKSPACE: path.join(E2E_DIR, "workspace") }`, `reuseExistingServer: false`.
    - `use: { baseURL: "http://127.0.0.1:8765" }`, with one Chromium project.

- [ ] **Step 1: Write the smoke test**

```ts
test("create, import, run with live log, clear needs-you, build", async ({ page }) => {
  await page.goto("http://127.0.0.1:8765/?token=e2e-token");
  await page.getByLabel(/title/i).fill("Smoke");
  await page.getByLabel(/game folder/i).fill(process.env.GT_FIXTURE_GAME!);
  await page.getByRole("button", { name: /create project and import/i }).click();
  await expect(page).toHaveURL(/\/p\/smoke\/run$/);
  await page.getByRole("link", { name: "Settings" }).click();
  await Promise.all([
    page.waitForResponse(r => r.url().endsWith("/api/projects/smoke") && r.request().method() === "PATCH" && r.ok()),
    page.getByLabel(/draft runner/i).selectOption("fake"),
  ]);
  await page.getByRole("link", { name: "Run" }).click();
  await page.getByRole("button", { name: "Run pipeline" }).click();
  await page.getByRole("button", { name: "Verbose" }).click();
  await expect(page.getByText(/Chunk 1 of 1 sent/)).toBeVisible();
  await expect(page.getByText(/100 tokens in/)).toBeVisible();
  // The UI-created project uses the default parser_config, which gives 6 lines (no name tag or select choice).
  // The voice-tag line fails QC because the fake drops [[T0]], so 5 are accepted.
  await expect(page.getByText("Accepted 5 lines")).toBeVisible();
  await page.getByRole("link", { name: /needs you/i }).click();
  await expect(page.getByRole("region", { name: "Line detail" }).getByText(/Missing voice tag/)).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("textbox").fill("[[T0]]EN fixed");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/Nothing needs you/)).toBeVisible();
  await page.getByRole("link", { name: "Patch" }).click();
  await expect(page.getByText(/5 accepted by the pipeline/)).toBeVisible();
  if (process.platform === "win32") {
    await page.getByRole("button", { name: "Build" }).click();
    await expect(page.getByText(/patch\.xp3/)).toBeVisible();
  }
});
```

The expected count (5) comes from the fixture. Before trusting it, confirm it against the fixture: import `SAMPLE_KS` with the default `parser_config` and count the regions (Task 4's `test_default_config_ignores_name_tag_and_select` says 6), minus the one voice-tag line.

- [ ] **Step 0: Install Playwright:** `cd frontend && npm install --save-exact --save-dev @playwright/test@1.64.1 && npx playwright install chromium`.
- [ ] **Step 2: Run** `cd frontend && npm run build && npx playwright test`. Expected: it fails until the fixture scripts and config exist.
- [ ] **Step 3: Implement** `fake_openai.py`, `seed.py` and `playwright.config.ts`, add the `e2e` script, and append `test-results/` and `playwright-report/` to `frontend/.gitignore`.
- [ ] **Step 4: Run** `cd frontend && npm run build && npx playwright test`. Expected: PASS. The Build step runs only on Windows, where `tools/` holds Xp3Pack.
- [ ] **Step 5: Commit** with `git add frontend/playwright.config.ts frontend/e2e frontend/package.json frontend/package-lock.json frontend/.gitignore && git commit -m "test: end-to-end smoke with fake LLM and live run log"`.

### Task 28: M0 field check on a real game (manual, on Windows)

**Files:**
- Create: `docs/superpowers/notes/m0-field-check.md`
- Modify:
  - `backend/app/engines/kirikiri/ks_parser.py` (defaults only, if the findings require it)
  - `backend/tests/fixtures.py` (add one regression case per finding)
  - `backend/app/patching.py` and `backend/app/api/patch.py`, only if Step 4 finds that Xp3Pack refuses an empty folder

**Interfaces:**
- Consumes: the whole M1 build and VNTextPatch (downloaded only for this check; not committed).
- The owner runs this task by hand on a Windows machine. It is not dispatched to an implementer agent.

- [ ] **Step 0:** Run `start.bat` once, so `backend\.venv` exists. Then run `backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt` for pytest.
- [ ] **Step 1:** The owner picks the game. Create a project from it, import, and note the import summary and any parse errors in `m0-field-check.md`.
- [ ] **Step 2: Coverage diff.** Run `VNTextPatch extractlocal <source dir> <json dir>`. Compare its message list per file with our lines (`GET /api/projects/{slug}/lines?limit=500`, paged). In the notes, list each message we miss or split differently, and the `parser_config` change or parser fix it needs.
- [ ] **Step 3: Settings.** Set the game's page macros, speaker form, choice tags and inline tags in `parser_config`, then re-import. The summary must show no unexpected orphaned lines.
- [ ] **Step 4: Round trip in-game.** Build with zero translations.
  - Export writes only files that have translated lines, so `build\scripts\` must be empty. The original scripts then load unchanged, which is the spec 1.4 byte-identical round trip.
  - Install the resulting patch and confirm the game runs.
  - If Xp3Pack refuses an empty folder, record that in the notes, and make `patching.build` raise `ValueError("nothing to export")` for an empty export, with the build route returning `409 {"detail": "nothing_to_export"}`.
- [ ] **Step 5: Translated scene.** Translate one scene, then build, install and launch.
  - Confirm English wraps at word boundaries and doesn't overflow, voice plays, and ruby doesn't break.
  - Confirm the UTF-16 rewrite of a CP932 script loads.
  - Confirm `patchN.xp3` overrides `patch.xp3`.
  - Confirm `version.dll` works if the game is encrypted.
  - Confirm `chars_per_line` and `lines_per_box` are right, and record the tuned values.
- [ ] **Step 6:** For each finding, add a regression fixture and test, fix the default or the parser rule, and run `cd backend && .venv\Scripts\python -m pytest -v`. Expected: PASS.
- [ ] **Step 7: Commit** with `git add docs/superpowers/notes/m0-field-check.md backend/app/engines/kirikiri/ks_parser.py backend/tests/fixtures.py backend/tests/engines backend/app/patching.py backend/app/api/patch.py && git commit -m "docs: M0 field check findings and parser fixes"`.
