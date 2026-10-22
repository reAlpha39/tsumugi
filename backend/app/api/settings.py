"""Settings routes: runners, write-only API keys and host settings.
The session requirement is added where main_app includes the router.

Keys live only in the keyring and are never returned: responses carry `has_key`.
Runner routes are open to any session (the Settings screen is usable from the LAN), so the protection is in
the data: a stored key is bound to the base_url it was entered for (see core.secrets), runner names are
unique case-insensitively and restricted to safe characters, and a runner whose name is new or whose
base_url or type changed has its stored key deleted. An agy runner has no base_url and no key.
Host settings (paths the host later executes) are host-only, and are only saved to settings.json: the
running server keeps its own until it restarts."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.config import RunnerConfig, Settings, load_settings, save_changes
from app.core.secrets import delete_key, get_key, set_key
from app.core.security import require_host

router = APIRouter(prefix="/api/settings")


class KeyBody(BaseModel):
    key: str = Field(min_length=1)


class HostBody(BaseModel):
    bind_host: str | None = Field(default=None, min_length=1)
    port: int | None = Field(default=None, ge=1, le=65535)
    workspace_root: Path | None = None
    locale_emulator_path: str | None = None  # an explicit null clears it, as for the two below
    agy_path: str | None = None
    user_tools_dir: str | None = None


_CLEARABLE = {"locale_emulator_path", "agy_path", "user_tools_dir"}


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
        "user_tools_dir": settings.user_tools_dir,
    }


@router.get("")
def get_settings(request: Request) -> dict:
    with request.app.state.settings_lock:
        saved = load_settings()  # the host settings as saved, which the next start uses
    return {"runners": _runners_view(request.app.state.settings), "host": _host_view(saved)}


@router.put("/runners")
def put_runners(runners: list[RunnerConfig], request: Request) -> list[dict]:
    names = [r.name for r in runners]
    if len({n.casefold() for n in names}) != len(names):  # Credential Manager matches names case-insensitively
        raise HTTPException(status_code=422, detail="runner names must be unique")
    app = request.app
    with app.state.settings_lock:
        old = {r.name: r for r in app.state.settings.runners}
        # Stale keys go first: if a keyring call fails nothing was saved, and no reader ever sees a new URL
        # next to an old key.
        for name in old.keys() - set(names):  # removed runners
            delete_key(name)
        for r in runners:  # new runners, or ones sent to a different server or turned into another kind
            if r.name not in old or (old[r.name].type, old[r.name].base_url) != (r.type, r.base_url):
                delete_key(r.name)
        save_changes(runners=runners)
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
        if runner.type == "agy":
            raise HTTPException(status_code=422, detail="an agy runner has no key")
        set_key(runner.name, runner.base_url, body.key)


@router.delete("/runners/{name}/key", status_code=204)
def remove_key(name: str, request: Request) -> None:
    with request.app.state.settings_lock:
        runner = _runner(request, name)  # never delete by an unvetted name: the keyring may match loosely
        if runner is not None and runner.type == "api":
            delete_key(name)


@router.put("/host", dependencies=[Depends(require_host)])
def put_host(body: HostBody, request: Request) -> dict:
    sent = body.model_dump(exclude_unset=True)
    update = {k: v for k, v in sent.items() if v is not None or k in _CLEARABLE}
    with request.app.state.settings_lock:  # app.state.settings is left alone: these take effect after a restart
        return _host_view(save_changes(**update))
