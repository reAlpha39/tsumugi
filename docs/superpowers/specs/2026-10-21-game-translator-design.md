
# Game Translator: Visual Novel Translation & Patching Studio

**Design Specification**
**Date:** 2026-10-21
**Status:** Approved for Implementation
**Path:** Architectural

---

## 1. Executive Summary

**Game Translator** is a modular, agent-centric desktop web application designed specifically for translating, reviewing, quality-controlling (QC), and patching visual novels (VNs), with an initial focus on Japanese-to-English translation.

The software addresses the unique challenges of visual novel localization:

1. **Proprietary Archive & Script Formats**: Extraction, deobfuscation/decryption, and repacking of engine-specific packages.
2. **Context-Aware Dialogue**: Preservation of character voices, speaker identification, and scene continuity via a sliding-window context mechanism.
3. **Control Tag Safety**: Isolation and 1:1 preservation of engine control codes (voice cues, ruby text, font styles, newlines).
4. **Composable Translation Runners**: Mix-and-match combinations of API (cloud/local LLM) and autonomous agent (`agy`) execution for multi-stage drafting, reviewing, and QC.
5. **Full Prompt Customizability**: User-editable system prompts, stage templates, dynamic variable interpolation, and live prompt testing.
6. **VNDB Integration**: Native project initialization using Visual Novel Database (VNDB) IDs to auto-populate metadata, character rosters, and lore.

---

## 2. System Architecture

The application is structured into a Python FastAPI backend and a React (Vite + Tailwind CSS) frontend running locally.

```
game-translator/
├── backend/
│   ├── app/
│   │   ├── api/                     # REST routes & WebSocket handlers
│   │   │   ├── projects.py          # Project creation, VNDB lookup, settings
│   │   │   ├── extraction.py        # Archive unpack and script parse endpoints
│   │   │   ├── translation.py       # Translation stage triggers & job status
│   │   │   ├── dialogue.py          # Line query, virtualized paging, line updates
│   │   │   ├── glossary.py          # Term and character CRUD
│   │   │   ├── qc.py                # Validation triggers and rule settings
│   │   │   └── patcher.py           # Patch generation and verification
│   │   ├── core/                    # App config, database session, logging
│   │   ├── db/                      # SQLite database models & migrations
│   │   ├── engines/                 # Pluggable Game Engine Adapters
│   │   │   ├── base.py              # BaseEngineAdapter abstract interface
│   │   │   ├── kirikiri/            # Kirikiri KAG (.xp3, .ks) reference adapter
│   │   │   │   ├── xp3_archive.py   # XP3 index unpacker & packer (zlib / filter)
│   │   │   │   ├── ks_parser.py     # KAG script tag parser & serializer
│   │   │   │   └── crypto.py        # XP3 decryption keys & XOR handlers
│   │   │   └── registry.py          # Adapter factory & auto-detection
│   │   ├── translation/             # Multi-stage translation engine
│   │   │   ├── runner_base.py       # Abstract TranslationRunner
│   │   │   ├── openai_runner.py     # OpenAI-compatible runner (Ollama, LM Studio, Cloud)
│   │   │   ├── agy_runner.py        # Antigravity (agy) CLI / subagent runner
│   │   │   ├── prompt_engine.py     # Template parser & variable injector
│   │   │   └── pipeline.py          # Multi-stage orchestrator (Draft -> Polish -> QC)
│   │   ├── qc/                      # Quality Control validation engine
│   │   │   ├── rules.py             # Rule implementations (Tags, Length, Kanji, Glossary)
│   │   │   └── validator.py         # Batch & single-line validation runner
│   │   └── patcher/                 # Drop-in game patch builder
│   │       └── builder.py           # Patch compiler & font/encoding injector
│   ├── main.py                      # FastAPI app entrypoint
│   └── requirements.txt
├── frontend/                        # React (Vite, Tailwind CSS, Lucide Icons)
│   ├── src/
│   │   ├── components/
│   │   │   ├── dialogue/            # Virtualized grid, line editor, diff viewer
│   │   │   ├── inspector/           # Context window, character profile, QC issue list
│   │   │   ├── glossary/            # Glossary manager & VNDB sync dialog
│   │   │   ├── prompts/             # Prompt & Personality Studio editor
│   │   │   └── layout/              # Navbar, sidebar, project header, hotkeys
│   │   ├── pages/
│   │   │   ├── ProjectDashboard.tsx # Project setup, engine detection, VNDB search
│   │   │   ├── Workspace.tsx        # Main dual-pane translation & review workspace
│   │   │   ├── Settings.tsx         # Provider configs (API keys, agy path, models)
│   │   │   └── PatchExport.tsx      # Patch builder, readiness audit, test run
│   │   ├── services/                # Axios API client & WebSocket streaming
│   │   └── types/                   # TypeScript interfaces matching backend models
│   ├── package.json
│   └── vite.config.ts
└── workspace/                       # Local projects storage (.db, unpacked, patches)
```

---

## 3. Data Model & Storage

All project assets, lines, and metadata are stored in a local SQLite database per workspace (`workspace/projects.db` or `<project_id>/project.db`), managed via SQLAlchemy.

### 3.1 Entities

#### Project

- `id`: String (Primary Key, e.g. `v11` for Fate/stay night, derived from VNDB ID or slug).
- `vndb_id`: Optional string (e.g. `v11`).
- `title`: String.
- `developer`: Optional string.
- `cover_image_url`: Optional string (cached locally).
- `engine_type`: String (e.g. `kirikiri`).
- `game_path`: String (Absolute path to game root directory).
- `source_lang`: String (default `ja`).
- `target_lang`: String (default `en`).
- `created_at`: DateTime.
- `updated_at`: DateTime.

#### ScriptFile

- `id`: Integer (Primary Key).
- `project_id`: String (Foreign Key -> Project.id).
- `relative_path`: String (e.g. `scenario/first_day.ks`).
- `total_lines`: Integer.
- `translated_lines`: Integer.
- `approved_lines`: Integer.
- `status`: Enum (`extracted`, `drafting`, `reviewing`, `ready_to_patch`).

#### DialogueLine (Core Unit of Work)

- `id`: String (UUID, Primary Key).
- `file_id`: Integer (Foreign Key -> ScriptFile.id).
- `project_id`: String (Foreign Key -> Project.id).
- `line_number`: Integer (Line position in original script).
- `speaker_original`: Optional string (e.g. `セイバー`).
- `speaker_translated`: Optional string (e.g. `Saber`).
- `original_text`: String (Clean dialogue text without control tags).
- `translated_text`: Optional string.
- `control_tags`: JSON list (e.g. `["[voice storage=\"s01\"]", "[r]"]` with position markers).
- `status`: Enum (`untranslated`, `agent_drafted`, `human_reviewed`, `approved`).
- `qc_status`: Enum (`clean`, `warning`, `error`).
- `qc_issues`: JSON list of issue objects `[{"rule": "TAG_MISMATCH", "message": "...", "severity": "error"}]`.
- `revision_history`: JSON list of revision snapshots `[{"timestamp": "...", "author": "agent:agy", "text": "..."}]`.

#### GlossaryEntry

- `id`: Integer (Primary Key).
- `project_id`: String (Foreign Key -> Project.id).
- `source_term`: String (e.g. `聖杯戦争`).
- `target_term`: String (e.g. `Holy Grail War`).
- `category`: Enum (`character`, `location`, `item`, `concept`).
- `notes`: Optional string (Usage guidelines).

#### CharacterProfile

- `id`: Integer (Primary Key).
- `project_id`: String (Foreign Key -> Project.id).
- `name_jp`: String.
- `name_en`: String.
- `gender`: Optional string.
- `personality_prompt`: Text (e.g. `Speaks formal, archaic warrior Japanese. Never uses modern slang. Calls herself 'I' (私).`).
- `aliases`: JSON list of aliases or script speaker tags.

#### PromptTemplate

- `id`: Integer (Primary Key).
- `project_id`: String (Foreign Key -> Project.id).
- `stage`: Enum (`drafting`, `polishing`, `qc_autofix`).
- `name`: String.
- `system_prompt`: Text.
- `user_prompt_template`: Text.
- `is_active`: Boolean.

---

## 4. Engine Adapter Subsystem

### 4.1 Interface Specification

Every game engine integrates via `BaseEngineAdapter`:

```python
class BaseEngineAdapter(ABC):
    @abstractmethod
    def identify(self, game_path: Path) -> bool:
        """Detect whether this adapter can handle the target directory."""
        pass

    @abstractmethod
    def extract_archives(self, source_path: Path, output_dir: Path, crypto_key: Optional[str] = None) -> List[Path]:
        """Extract scenario and text archives into output_dir."""
        pass

    @abstractmethod
    def parse_script(self, script_path: Path) -> List[ExtractedLineData]:
        """Parse script into dialogue, speaker, and decoupled engine control tags."""
        pass

    @abstractmethod
    def serialize_script(self, original_script_path: Path, lines: List[DialogueLine], output_path: Path) -> None:
        """Recombine translated text with control tags, encoding into original/patched script syntax."""
        pass

    @abstractmethod
    def build_patch(self, project_path: Path, translated_scripts: List[Path], output_dir: Path) -> Path:
        """Create game-ready patch package (e.g. patch.xp3) or mod directory."""
        pass
```

### 4.2 Reference Adapter: Kirikiri / KAG (`KirikiriAdapter`)

1. **Detection**: Looks for `*.xp3` files (e.g. `data.xp3`, `scenario.xp3`) and game executable (`*.exe` with TVP / Kirikiri signatures).
2. **Extraction (`xp3_archive.py`)**:
   - Reads 11-byte XP3 header (`58 50 33 0D 0A 20 0A 1A 8B 67 01`).
   - Supports compressed File Table (`zlib`) and standard file entry indices.
   - Filters out non-script files (images, audio, videos) during extraction to save disk space, extracting only `.ks`, `.tjs`, and text data.
3. **Encryption & Deobfuscation (`crypto.py`)**:
   - Supports XOR masking and standard Kirikiri filter keys (including Fate/stay night XP3 table de-obfuscation).
   - Allows user-supplied XOR hex keys via project settings for protected titles.
4. **Script Tokenizer (`ks_parser.py`)**:
   - Parses KAG dialogue scripts:
     - Detects speaker lines (e.g. `【セイバー】`, `*saber`).
     - Extracts inline control tags: `[r]` (newline), `[p]` (page break), `[ruby text="..."]`, `[voice storage="..."]`, `[font ...]`, `@playbgm`.
     - Tags are replaced in translation payloads with numbered placeholders `[[TAG_0]]`, `[[TAG_1]]` to prevent LLM destruction, and safely resolved during re-serialization.
5. **Patch Generation (`builder.py`)**:
   - Generates a standalone `patch.xp3` container placed in the game directory.
   - Retains original text encoding compatibility (UTF-16 LE or CP932 with Shift-JIS surrogate handling).

---

## 5. Multi-Stage Translation & Custom Prompt Subsystem

### 5.1 Composable Stage Execution

Translation operates as a multi-stage pipeline where users configure the runner for each stage independently:

- **Supported Providers**:
  - `api`: OpenAI-compatible endpoint (supports Ollama, LM Studio, vLLM, OpenAI, Anthropic, Google Gemini, Groq, DeepSeek).
  - `agy`: Antigravity CLI / autonomous agent runner executing in a sandboxed subagent process.
- **Supported Pairings**:
  - `api + api`: Fast draft + high-tier API polish.
  - `api + agy`: Fast draft + autonomous agent deep QC and lore refinement.
  - `agy + agy`: Full agentic drafting + agentic adversarial review.
  - `agy + api`: Agentic nuanced draft + deterministic fast API validation.

### 5.2 Contextual Sliding Window

When processing line $i$, the prompt context includes:

1. **Scene History**: The previous $N$ lines ($N=5$ default) with speaker and translation.
2. **Current Target**: Line $i$ with speaker and original Japanese text.
3. **Scene Preview**: The upcoming $M$ lines ($M=2$ default) for lookahead subject/pronoun clarity.
4. **Active Character Profile**: Name, gender, relationship notes, and speaking style.
5. **Applicable Glossary Entries**: Terms found in the current line and surrounding context.

### 5.3 Prompt & Personality Studio

Users have total control over prompts with live variable injection:

#### Available Template Variables:

- `{{source_lang}}`, `{{target_lang}}`
- `{{speaker_name}}`, `{{character_profile}}`
- `{{context_history}}`, `{{context_preview}}`
- `{{glossary_terms}}`
- `{{original_text}}`

#### Default Drafting Prompt Example:

```
You are an expert visual novel translator localizing Japanese games into English.
Maintain character personality, cultural tone, and natural dialogue flow while strictly adhering to the project glossary.

Character Profile:
{{character_profile}}

Project Glossary:
{{glossary_terms}}

Context:
{{context_history}}

Translate the following line spoken by [{{speaker_name}}]:
"{{original_text}}"

Output ONLY the localized English translation. Do not remove or alter placeholder tags such as [[TAG_0]].
```

---

## 6. Quality Control (QC) & Validation Engine

Automated rules execute whenever a translation is generated or modified:

| Rule Name                | Check Performed                                                                                                             | Severity          | Behavior                                                                            |
| :----------------------- | :-------------------------------------------------------------------------------------------------------------------------- | :---------------- | :---------------------------------------------------------------------------------- |
| `TAG_PRESERVATION`     | Compares placeholders/tags in translated line against original.                                                             | **Error**   | Blocks line from patch build; highlights missing/corrupted tags.                    |
| `RESIDUAL_JAPANESE`    | Regex scan for untranslated Kanji (`[\u4e00-\u9faf]`), Hiragana (`[\u3040-\u309f]`), or Katakana (`[\u30a0-\u30ff]`). | **Warning** | Flags line for review; allows exception for intentional JP (e.g. untranslated SFX). |
| `GLOSSARY_CONSISTENCY` | Ensures terms in `GlossaryEntry` present in source are correctly translated in target.                                    | **Warning** | Highlights missing or inconsistent glossary usage.                                  |
| `LINE_LENGTH_OVERFLOW` | Checks line character count against engine text-box limit (default 80 characters without `[r]` break).                    | **Warning** | Suggests optimal line breaks.                                                       |
| `EMPTY_TRANSLATION`    | Ensures original non-empty text has a non-empty translation.                                                                | **Error**   | Blocks patch build.                                                                 |

### 6.1 Agent Auto-Fix

Each flagged line provides a 1-click **"Auto-Fix with Agent"** action. The system sends the original line, failed translation, and exact QC violations to the configured QC runner, prompting a targeted fix that resolves the issue while keeping the translation natural.

---

## 7. Web User Interface

Built with React, Vite, Tailwind CSS, and Lucide Icons.

### 7.1 Key Views:

1. **Project Dashboard**:
   - Quick VNDB search by title or ID (fetches game cover, developers, original title, characters).
   - Game directory picker and engine detection badge.
   - Global progress stats (% translated, % reviewed, % QC clean).
2. **Translation Workspace (Dual-Pane Grid)**:
   - Virtualized data table supporting 100,000+ lines with 60 FPS scrolling.
   - Dual columns: Original Japanese vs Editable English translation.
   - Filter bar: Filter by File, Speaker, Status (`untranslated`, `drafted`, `warning`, `error`), or Search keyword.
   - Keyboard Shortcuts:
     - `Ctrl + Enter`: Approve line and advance to next.
     - `Ctrl + R`: Re-translate current line with active runner.
     - `Ctrl + Up / Down`: Navigate lines.
     - `Ctrl + Shift + F`: Trigger Auto-Fix on flagged line.
3. **Side-by-Side Context & QC Inspector**:
   - Displays sliding window dialogue context.
   - Speaker card with portrait/icon, VNDB character info, and tone profile.
   - Active QC issue panel with 1-click auto-fix button.
4. **Prompt Studio & Playground**:
   - Full-featured prompt editor for Drafting, Polish, and QC stages.
   - Interactive tester: Select any script line to preview the interpolated prompt and test model output.
5. **Patch Builder & Game Launcher**:
   - Readiness checklist (e.g. "0 Tag Errors, 12 Warnings, 98% Translated").
   - "Build Patch" button: Compiles and generates `patch.xp3`.
   - "Launch Game" button: Executes game binary with patch overlay for instant in-game testing.

---

## 8. Error Handling & Edge Cases

1. **Custom Encryption / Corrupt Archives**:
   - If XP3 extraction fails due to custom filters, UI prompts the user to provide an XOR key, select a known game preset, or designate an external CLI decryptor (e.g. GARbro).
2. **API Rate Limiting & Network Drops**:
   - Exponential backoff retry logic (up to 5 retries).
   - All completed lines are committed immediately to SQLite; batch jobs can be paused and resumed seamlessly without losing progress.
3. **Subprocess / `agy` Timeouts**:
   - Agent runner processes run with configurable timeout limits and health heartbeats. Hanging runs are aborted safely and logged with error diagnostics.
4. **Encoding & Font Handling**:
   - Original Japanese VNs often rely on Shift-JIS (CP932) fonts that lack Western accented characters or fail on certain punctuation. The serializer replaces unsupported characters with standard ASCII equivalents or provides UTF-16 LE encoding options.

---

## 9. Testing Strategy

1. **Unit Tests**:
   - Engine parser test suite: Parse sample `.ks` scripts with complex tags (`[ruby]`, `[voice]`, `[r]`), verify tag decoupling and clean re-serialization.
   - XP3 archive test suite: Compress and decompress test payloads, verify checksum integrity.
   - QC rule validator test suite: Test tag mismatches, residual Japanese regex, length boundaries.
   - Prompt engine test suite: Verify variable substitution and edge cases with missing speaker profiles.
2. **Integration Tests**:
   - End-to-end extraction -> translate -> QC -> patch build flow on a fixture Kirikiri project.
   - Provider tests with mock API endpoints and simulated `agy` agent responses.
3. **UI Verification**:
   - Component rendering tests for the virtualized dialogue table.
   - Hotkey response and state synchronization via WebSocket.

---

## 10. Spec Review Checklist

- [X] **Placeholder Scan**: No "TBD", "TODO", or vague requirements.
- [X] **Internal Consistency**: Data model, adapter interface, and UI specifications match.
- [X] **Scope Check**: Focused on v1 MVP (Kirikiri engine reference, dual-stage API/agy runners, custom prompt studio, SQLite persistence, React web UI).
- [X] **Ambiguity Check**: Formats, encoding, error handling, and pipeline combinations are explicitly defined.
