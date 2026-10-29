from secrets import compare_digest, token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.config import save_changes
from app.core.security import SESSION_COOKIE, is_host, require_host, require_session

router = APIRouter(prefix="/api")


class TokenBody(BaseModel):
    token: str


@router.post("/session", status_code=204)
def login(body: TokenBody, request: Request, response: Response) -> None:
    expected = request.app.state.settings.access_token
    if not compare_digest(body.token.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="bad token")
    sid = token_urlsafe(32)
    request.app.state.sessions.add(sid)
    response.set_cookie(SESSION_COOKIE, sid, httponly=True, samesite="strict", path="/")


@router.get("/session", dependencies=[Depends(require_session)])
def whoami(request: Request) -> dict[str, bool]:
    host = is_host(request)
    return {"is_host": host, "host_actions": host or request.app.state.settings.lan_host_actions}


@router.post(
    "/settings/token/regenerate",
    dependencies=[Depends(require_session), Depends(require_host)],
)
def regenerate_token(request: Request) -> dict[str, str]:
    app = request.app
    token = token_urlsafe(32)
    with app.state.settings_lock:
        save_changes(access_token=token)
        app.state.settings = app.state.settings.model_copy(update={"access_token": token})
        app.state.sessions.clear()
    return {"token": token}
