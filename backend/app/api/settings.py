"""Settings routes: runners, write-only API keys and host settings.
The session requirement is added where main_app includes the router.

Keys live only in the keyring and are never returned: responses carry `has_key`.
Runner routes are open to any session (the Settings screen is usable from the LAN), so a runner whose
name is new or whose base_url changed loses any stored key, otherwise a LAN client could point a
runner that holds the host's key at its own server. Host settings (paths the host later executes)
are host-only."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.config import RunnerConfig, Settings, save_settings
from app.core.secrets import delete_key, get_key, set_key
from app.core.security import require_host

router = APIRouter(prefix="/api/settings")


class KeyBody(BaseModel):
    key: str = Field(min_length=1)


class HostBody(BaseModel):
    bind_host: str | None = Field(default=None, min_length=1)
    port: int | None = Field(default=None, ge=1, le=65535)
    workspace_root: Path | None = None
    locale_emulator_path: str | None = None  # an explicit null clears it


def _runners_view(settings: Settings) -> list[dict]:
    return [{**r.model_dump(), "has_key": get_key(r.name) is not None} for r in settings.runners]


def _host_view(settings: Settings) -> dict:
    return {
        "bind_host": settings.bind_host,
        "port": settings.port,
        "workspace_root": str(settings.workspace_root),
        "locale_emulator_path": settings.locale_emulator_path,
    }


def _replace(request: Request, **update) -> Settings:
    app = request.app
    with app.state.settings_lock:
        settings = app.state.settings.model_copy(update=update)
        save_settings(settings)
        app.state.settings = settings
    return settings


@router.get("")
def get_settings(request: Request) -> dict:
    settings = request.app.state.settings
    return {"runners": _runners_view(settings), "host": _host_view(settings)}


@router.put("/runners")
def put_runners(runners: list[RunnerConfig], request: Request) -> list[dict]:
    names = [r.name for r in runners]
    if len(set(names)) != len(names):
        raise HTTPException(status_code=422, detail="runner names must be unique")
    app = request.app
    with app.state.settings_lock:
        old = {r.name: r for r in app.state.settings.runners}
        settings = app.state.settings.model_copy(update={"runners": runners})
        save_settings(settings)
        app.state.settings = settings
        for name in old.keys() - set(names):  # removed runners
            delete_key(name)
        for r in runners:  # new runners, or ones sent to a different server
            if r.name not in old or old[r.name].base_url != r.base_url:
                delete_key(r.name)
    return _runners_view(settings)


@router.put("/runners/{name}/key", status_code=204)
def put_key(name: str, body: KeyBody, request: Request) -> None:
    if not any(r.name == name for r in request.app.state.settings.runners):
        raise HTTPException(status_code=404, detail="unknown runner")
    set_key(name, body.key)


@router.delete("/runners/{name}/key", status_code=204)
def remove_key(name: str) -> None:
    delete_key(name)


@router.put("/host", dependencies=[Depends(require_host)])
def put_host(body: HostBody, request: Request) -> dict:
    sent = body.model_dump(exclude_unset=True)
    update = {k: v for k, v in sent.items() if v is not None or k == "locale_emulator_path"}
    return _host_view(_replace(request, **update))
