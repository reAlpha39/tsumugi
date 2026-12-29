"""Settings routes: runners, write-only API keys and host settings.
The session requirement is added where main_app includes the router.

Keys live only in the keyring and are never returned: responses carry `has_key`.
Runner routes are open to any session (the Settings screen is usable from the LAN), so the protection is in
the data: a stored key is bound to the base_url it was entered for (see core.secrets), runner names are
unique case-insensitively and restricted to safe characters. A rename carries its key only when the
base_url and type stay the same. An agy runner has no base_url and no key.
Host settings (paths the host later executes) are host-only. The paths and the LAN host-actions switch apply at
once; the bind host and port are only saved to settings.json, and the running server keeps its own until it
restarts. The CLI custom agent switch is open to any session, as runners are, and applies at once."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from app.agy_usage import UsageSnapshot
from app.core.config import AssistantSettings, RunnerConfig, Settings, load_settings, save_changes
from app.core.proc import drop_all_owners
from app.core.secrets import delete_key, get_key, set_key
from app.core.security import require_host
from app.db.session import has_live_job, open_db
from app.translation.prepare_style import BASE_GUIDE_CUT, BASE_STYLE_GUIDE, base_style_guide_text
from app.translation.runners import is_openrouter
from app.translation.order_check import has_active_check
from app.translation.studio_try import has_active_try

router = APIRouter(prefix="/api/settings")


class KeyBody(BaseModel):
    key: str = Field(min_length=1)


class RunnerUpdate(RunnerConfig):
    chunk_size: int | None = Field(default=None, ge=1, le=100, strict=True)  # omitted keeps the saved value
    previous_name: str | None = None  # identifies a saved row during a rename; never persisted


class HostBody(BaseModel):
    bind_host: str | None = Field(default=None, min_length=1)
    port: int | None = Field(default=None, ge=1, le=65535)
    workspace_root: Path | None = None
    locale_emulator_path: str | None = None  # an explicit null clears it, as for the two below
    agy_path: str | None = None
    codex_path: str | None = None
    user_tools_dir: str | None = None


class LanSwitchBody(BaseModel):
    enabled: bool


class CliAgentBody(BaseModel):
    cli: Literal["agy", "codex"]  # the CLI runner types; another one is a 422
    enabled: bool


NO_KEY = {"agy": "an agy runner has no key", "codex": "a codex runner has no key"}


class CliGuardBody(BaseModel):
    cli: Literal["agy", "codex"]  # the CLI runner types; another one is a 422
    enabled: bool


_CLEARABLE = {"locale_emulator_path", "agy_path", "codex_path", "user_tools_dir"}
_LIVE = _CLEARABLE | {"workspace_root"}  # the host settings that apply on save; the server listens on the other two
WORKSPACE_BUSY = ("a job is queued, running or paused, or the assistant or a prompt try is working; "
                  "stop it or let it finish before changing the workspace")


def _runners_view(settings: Settings) -> list[dict]:
    return [
        {**r.model_dump(), "has_key": r.type == "api" and get_key(r.name, r.base_url) is not None}
        for r in settings.runners
    ]


def _host_view(settings: Settings) -> dict:
    return {
        "bind_host": settings.bind_host,
        "port": settings.port,
        "workspace_root": str(settings.workspace_root),
        "locale_emulator_path": settings.locale_emulator_path,
        "agy_path": settings.agy_path,
        "codex_path": settings.codex_path,
        "user_tools_dir": settings.user_tools_dir,
        "lan_host_actions": settings.lan_host_actions,
    }


def _assistant_view(settings: Settings) -> dict:
    runner = next((r for r in settings.runners if r.name == settings.assistant.runner), None)
    return {**settings.assistant.model_dump(), "runner_ok": bool(runner and not runner.batch and runner.type in ("api", "agy"))}


@router.get("/agy-usage")
def get_agy_usage(request: Request, refresh: bool = False) -> UsageSnapshot:
    with request.app.state.settings_lock:
        path = request.app.state.settings.agy_path
    if not path:  # no agy on this machine: nothing to read and nothing to show
        return UsageSnapshot(unset=True)
    return request.app.state.agy_usage.get(path, refresh=refresh)


@router.get("/codex-usage")
def get_codex_usage(request: Request, refresh: bool = False) -> UsageSnapshot:
    with request.app.state.settings_lock:
        path = request.app.state.settings.codex_path
    if not path:  # no Codex on this machine: nothing to read and nothing to show
        return UsageSnapshot(unset=True)
    return request.app.state.codex_usage.get(path, refresh=refresh)


@router.get("/assistant")
def get_assistant(request: Request) -> dict:
    with request.app.state.settings_lock:
        return _assistant_view(request.app.state.settings)


@router.put("/assistant")
def put_assistant(body: AssistantSettings, request: Request) -> dict:
    app = request.app
    with app.state.settings_lock:
        if body.runner is not None:
            runner = next((r for r in app.state.settings.runners if r.name == body.runner), None)
            if runner is None:
                raise HTTPException(status_code=422, detail="unknown runner")
            if runner.batch:
                raise HTTPException(status_code=422, detail="a batch runner cannot be the assistant")
        save_changes(assistant=body)
        app.state.settings = app.state.settings.model_copy(update={"assistant": body})
        return _assistant_view(app.state.settings)


class BaseStyleGuideBody(BaseModel):
    text: str | None


def _base_guide_view(settings: Settings) -> dict:
    text = base_style_guide_text(settings)
    return {"text": text, "default_text": BASE_STYLE_GUIDE, "is_default": settings.base_style_guide is None}


@router.get("/base-style-guide")
def get_base_style_guide(request: Request) -> dict:
    with request.app.state.settings_lock:
        return _base_guide_view(request.app.state.settings)


@router.put("/base-style-guide")
def put_base_style_guide(body: BaseStyleGuideBody, request: Request) -> dict:
    app = request.app
    text = body.text.strip() if body.text is not None else None
    if text is not None and not text:
        raise HTTPException(status_code=422, detail="the base style guide cannot be empty")
    if text is not None and len(text) > BASE_GUIDE_CUT:
        raise HTTPException(status_code=422, detail=f"the base style guide is over {BASE_GUIDE_CUT} characters")
    stored = None if text in (None, BASE_STYLE_GUIDE) else text
    with app.state.settings_lock:
        save_changes(base_style_guide=stored)
        app.state.settings = app.state.settings.model_copy(update={"base_style_guide": stored})
        return _base_guide_view(app.state.settings)


@router.get("")
def get_settings(request: Request) -> dict:
    with request.app.state.settings_lock:
        saved = load_settings()  # the host settings as saved, which the next start uses
    with request.app.state.settings_lock:
        cli_agent = dict(request.app.state.settings.cli_custom_agent)
        cli_guard = dict(request.app.state.settings.cli_content_guard)
    return {"runners": _runners_view(request.app.state.settings), "host": _host_view(saved), "cli_custom_agent": cli_agent,
            "cli_content_guard": cli_guard}


@router.put("/runners")
def put_runners(updates: list[RunnerUpdate], request: Request) -> list[dict]:
    app = request.app
    with app.state.settings_lock:
        old = {r.name: r for r in app.state.settings.runners}
        if any(r.previous_name is not None and r.previous_name not in old for r in updates):
            raise HTTPException(status_code=422, detail="unknown previous runner name")
        sources = [r.previous_name if r.previous_name is not None else r.name for r in updates]
        kept = [name for name in sources if name in old]
        if len(set(kept)) != len(kept):
            raise HTTPException(status_code=422, detail="a runner can only be saved once")

        runners: list[RunnerConfig] = []
        for u in updates:
            source = u.previous_name if u.previous_name is not None else u.name
            previous = old.get(source)
            data = u.model_dump(exclude={"previous_name"})
            if data.get("chunk_size") is None:
                data["chunk_size"] = previous.chunk_size if previous else 30
            runners.append(RunnerConfig(**data))

        if any(r.batch and not (r.type == "api" and is_openrouter(r.base_url)) for r in runners):
            raise HTTPException(status_code=422, detail="batch needs an OpenRouter API runner")
        if any(r.batch and r.model.startswith("@preset/") for r in runners):  # OpenRouter /batches refuses presets
            raise HTTPException(status_code=422, detail="batch needs a model id, not a preset")
        if any(r.structured_output and not (r.type == "api" and r.json_mode) for r in runners):
            raise HTTPException(status_code=422, detail="structured output needs an API runner with JSON mode on")
        names = [r.name for r in runners]
        if any(n.strip(".") == "" for n in names):  # /runners/../key is normalised away, so its key could never be stored
            raise HTTPException(status_code=422, detail="runner name cannot be only dots")
        if len({n.casefold() for n in names}) != len(names):  # Credential Manager matches names case-insensitively
            raise HTTPException(status_code=422, detail="runner names must be unique")
        # Read all rename keys before deleting any: names may be swapped or differ only in case.
        transfers = []
        for source, r in zip(sources, runners):
            previous = old.get(source)
            if previous and source != r.name and r.type == previous.type == "api" and r.base_url == previous.base_url:
                key = get_key(source, previous.base_url)
                if key is not None:
                    transfers.append((previous, r, key))
        # Stale keys go first: if a keyring call fails nothing was saved, and no reader ever sees a new URL
        # next to an old key.
        try:
            for name in old.keys() - set(names):  # removed runners
                delete_key(name)
            for source, r in zip(sources, runners):
                if source != r.name or r.name not in old or (old[r.name].type, old[r.name].base_url) != (r.type, r.base_url):
                    delete_key(r.name)
            for _, r, key in transfers:
                set_key(r.name, r.base_url, key)
            save_changes(runners=runners)
        except Exception:
            for previous, _, key in transfers:
                set_key(previous.name, previous.base_url, key)
            raise
        settings = app.state.settings.model_copy(update={"runners": runners})
        app.state.settings = settings
    return _runners_view(settings)


def _runner(request: Request, name: str) -> RunnerConfig | None:
    return next((r for r in request.app.state.settings.runners if r.name == name), None)


@router.put("/runners/{name}/key", status_code=204)
def put_key(name: str, body: KeyBody, request: Request) -> None:
    with request.app.state.settings_lock:  # the key is bound to the base_url current at this moment
        runner = _runner(request, name)
        if runner is None:
            raise HTTPException(status_code=404, detail="unknown runner")
        if runner.type != "api":
            raise HTTPException(status_code=422, detail=NO_KEY[runner.type])
        set_key(runner.name, runner.base_url, body.key)


@router.delete("/runners/{name}/key", status_code=204)
def remove_key(name: str, request: Request) -> None:
    with request.app.state.settings_lock:
        runner = _runner(request, name)  # never delete by an unvetted name: the keyring may match loosely
        if runner is not None and runner.type == "api":
            delete_key(name)


def _check_new_workspace(app: FastAPI, root: Path) -> None:
    if not root.is_absolute() or (root.exists() and not root.is_dir()):
        raise HTTPException(status_code=422, detail="Workspace root must be the full path to a folder")
    try:
        busy = app.state.assistant_turns.busy() or has_active_try() or has_active_check() or has_live_job()
    except SQLAlchemyError:
        if app.state.settings.workspace_root.is_dir():
            raise
        busy = False  # the old workspace's drive is gone: nothing there to protect, and it must be possible to leave
    if busy:  # it would go on in the old workspace, where no page can show or stop it
        raise HTTPException(status_code=409, detail=WORKSPACE_BUSY)


@router.put("/host", dependencies=[Depends(require_host)])
def put_host(body: HostBody, request: Request) -> dict:
    app = request.app
    sent = body.model_dump(exclude_unset=True)
    update = {k: v for k, v in sent.items() if v is not None or k in _CLEARABLE}
    le = update.get("locale_emulator_path")
    if le is not None:  # Launch runs it: a folder fails there with "Access is denied"
        path = Path(le)
        if not (path.is_file() and path.suffix.lower() == ".exe"):
            raise HTTPException(status_code=422, detail="Locale Emulator must be the path to LEProc.exe, an existing .exe file")
    with app.state.settings_lock:
        # compared, because the form sends every field on each save
        moved = update.get("workspace_root", app.state.settings.workspace_root) != app.state.settings.workspace_root
        if moved:
            _check_new_workspace(app, update["workspace_root"])
        saved = save_changes(**update)
        app.state.settings = app.state.settings.model_copy(update={k: v for k, v in update.items() if k in _LIVE})
        if moved:
            drop_all_owners()
            open_db.cache_clear()  # Windows cannot move or delete the old workspace while its databases are open
        return _host_view(saved)


@router.put("/lan-host-actions", dependencies=[Depends(require_host)])
def put_lan_host_actions(body: LanSwitchBody, request: Request) -> dict:
    app = request.app
    with app.state.settings_lock:
        saved = save_changes(lan_host_actions=body.enabled)
        app.state.settings = app.state.settings.model_copy(update={"lan_host_actions": body.enabled})
        return _host_view(saved)


@router.put("/cli-custom-agent")  # not host-only: any signed-in session may change it (owner, 2026-12-15)
def put_cli_custom_agent(body: CliAgentBody, request: Request) -> dict:
    app = request.app
    with app.state.settings_lock:
        values = {**app.state.settings.cli_custom_agent, body.cli: body.enabled}
        save_changes(cli_custom_agent=values)
        app.state.settings = app.state.settings.model_copy(update={"cli_custom_agent": values})
        return {"cli_custom_agent": dict(values)}


@router.put("/cli-content-guard")  # not host-only, as the custom agent switch (owner, 2026-12-15)
def put_cli_content_guard(body: CliGuardBody, request: Request) -> dict:
    app = request.app
    with app.state.settings_lock:
        values = {**app.state.settings.cli_content_guard, body.cli: body.enabled}
        save_changes(cli_content_guard=values)
        app.state.settings = app.state.settings.model_copy(update={"cli_content_guard": values})
        return {"cli_content_guard": dict(values)}
