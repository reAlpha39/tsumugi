import os
import secrets
import sys
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator

SETTINGS_FILE = "settings.json"
LOCK_FILE = "tsumugi.lock"
_REPO_ROOT = Path(__file__).resolve().parents[3]  # `app` in a release
TOOL_DIR = _REPO_ROOT / "tools"
_BUSY_FILE_WAIT_S = 2


def data_home() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) if sys.platform == "win32" else Path.home() / ".local" / "share"


def config_dir() -> Path:
    """The data folder: the settings, the log and, unless the user chose another place, the projects."""
    if env := os.environ.get("GT_CONFIG_DIR"):
        return Path(env)
    if (_REPO_ROOT / "python").is_dir():  # only a release has it; TsumugiServer.exe in it may fall to an antivirus
        return _REPO_ROOT.parent / "data"
    return data_home() / "Tsumugi"


def default_workspace() -> Path:
    if env := os.environ.get("GT_WORKSPACE"):
        return Path(env)
    return config_dir() / "projects"


def make_data_dir() -> Path:
    folder = config_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / LOCK_FILE).open("ab").close()
    except OSError as e:
        raise SystemExit(f"Tsumugi cannot write to {folder}. Move the Tsumugi folder to another place, such as "
                         f"C:\\Tsumugi or another drive.\n\n{e}") from e
    return folder


def put_in_place(source: Path, target: Path, seconds: float) -> None:
    """Renames a new file or folder over its place. Windows refuses while another program, such as a virus scanner,
    has a file of it open, so it is tried again for that long."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return os.replace(source, target)
        except PermissionError:
            if time.monotonic() > deadline:
                raise
        time.sleep(0.05)


class RunnerConfig(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z0-9 ._-]{1,64}$")  # keyring username; no exotic characters
    type: Literal["api", "agy", "codex"] = "api"  # agy and codex run a CLI: no endpoint, no key
    base_url: str | None = None
    model: str
    json_mode: bool = True
    structured_output: bool = False  # send a request's reply schema; put_runners refuses it without api and json_mode
    reasoning: Literal["default", "off", "low", "medium", "high", "xhigh", "max"] = "default"  # default sends no field; a provider without a level refuses the call
    batch: bool = False  # draft by OpenRouter batch; put_runners refuses it on any other runner
    max_concurrency: int = Field(default=2, ge=1, le=8)
    chunk_size: int = Field(default=30, ge=1, le=100, strict=True)
    timeout_s: float = 120

    @field_validator("base_url")
    @classmethod
    def _http_url(cls, v: str | None) -> str | None:
        if not v:  # None and "" both mean unset; an api runner is refused for that below
            return None
        parts = urlsplit(v)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("base_url must be an http(s) URL")
        return v

    @model_validator(mode="after")
    def _api_needs_base_url(self) -> "RunnerConfig":
        if self.type == "api" and not self.base_url:
            raise ValueError("base_url is required for an api runner")
        return self


class AssistantGroups(BaseModel):
    model_config = {"extra": "forbid"}

    run_control: bool = True
    setup_names: bool = True
    line_repair: bool = True
    line_edit: bool = True
    try_prompt: bool = True
    spot_check: bool = True


class AssistantSettings(BaseModel):
    runner: str | None = None
    default_mode: Literal["approval", "yolo"] = "approval"
    max_tool_calls: int = Field(default=10, ge=1, le=30)
    groups: AssistantGroups = Field(default_factory=AssistantGroups)


class Settings(BaseModel):
    workspace_root: Path = Field(default_factory=default_workspace)
    bind_host: str = "0.0.0.0"
    port: int = 8765
    access_token: str = ""
    runners: list[RunnerConfig] = Field(default_factory=list)
    assistant: AssistantSettings = Field(default_factory=AssistantSettings)
    locale_emulator_path: str | None = None
    # never saved: the folder can be moved, and a saved path would then name tools that are gone or older
    tool_dir: Path = Field(default_factory=lambda: TOOL_DIR, exclude=True)
    agy_path: str | None = None  # the agent CLI that Let an agent extract runs
    codex_path: str | None = None  # the Codex CLI that codex runners and the usage panel run
    user_tools_dir: str | None = None  # extra extraction tools the user offers that agent
    lan_host_actions: bool = False  # lets a LAN session do the host actions that do not need the Windows screen
    # one value per CLI runner type ("agy"): True sends its calls through Tsumugi's custom agent; a missing key is CLI default
    cli_custom_agent: dict[str, bool] = Field(default_factory=dict)
    # one value per CLI runner type; True keeps prompts with explicit words from that CLI; a missing key is off
    cli_content_guard: dict[str, bool] = Field(default_factory=dict)
    base_style_guide: str | None = None  # None: the shipped base guide (translation/base_style_guide.md)


def settings_json(s: Settings) -> str:
    """The default workspace is left out, so the data folder can be moved."""
    own = {"workspace_root"} if s.workspace_root == default_workspace() else None
    return s.model_dump_json(indent=2, exclude=own)


def unfinished(path: Path) -> Path:
    return path.with_name(f"{path.name}.tmp")


def write_unfinished(path: Path, text: str) -> None:
    """The new content beside the file, safely on the disk: a crash then leaves the old file or the new one, whole."""
    with unfinished(path).open("w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())


def save_settings(s: Settings) -> None:
    path = config_dir() / SETTINGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    write_unfinished(path, settings_json(s))
    put_in_place(unfinished(path), path, _BUSY_FILE_WAIT_S)


def save_changes(**changes) -> Settings:
    """Writes the changes on top of what settings.json holds, not on top of the running settings, so a bind host
    and port saved for the next start survive any other save. Returns the settings as saved."""
    saved = load_settings().model_copy(update=changes)
    save_settings(saved)
    return saved


def load_settings() -> Settings:
    path = config_dir() / SETTINGS_FILE
    if path.exists():
        s = Settings.model_validate_json(path.read_text(encoding="utf-8")).model_copy(update={"tool_dir": TOOL_DIR})
    else:
        s = Settings()
    if not s.access_token or not path.exists():
        s = s.model_copy(update={"access_token": s.access_token or secrets.token_urlsafe(32)})
        save_settings(s)
    return s
