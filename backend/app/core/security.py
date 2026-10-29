import ipaddress
import socket
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

SESSION_COOKIE = "gt_session"
STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
LOOPBACK = {"127.0.0.1", "::1"}


def _hostname(host_header: str) -> str:
    if host_header.startswith("["):  # [::1]:8765
        return host_header[1:].partition("]")[0]
    if host_header.count(":") == 1:  # name:port or v4:port
        return host_header.partition(":")[0]
    return host_header  # bare name or bare IPv6 literal


def host_allowed(host_header: str) -> bool:
    """IP literal, localhost or this machine's name, any port. Blocks DNS rebinding."""
    name = _hostname(host_header).lower()
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return name in {"localhost", socket.gethostname().lower()}


async def host_origin_middleware(request: Request, call_next):
    host = request.headers.get("host", "")
    if not host_allowed(host):
        return JSONResponse({"detail": "bad host"}, status_code=400)
    if request.method in STATE_CHANGING:
        origin = request.headers.get("origin")
        if not origin or urlsplit(origin).netloc.lower() != host.lower():
            return JSONResponse({"detail": "bad origin"}, status_code=403)
    return await call_next(request)


def require_session(request: Request) -> None:
    if request.cookies.get(SESSION_COOKIE) not in request.app.state.sessions:
        raise HTTPException(status_code=401, detail="login required")


def is_host(request: Request) -> bool:
    return request.client is not None and request.client.host in LOOPBACK


def require_host(request: Request) -> None:
    if not is_host(request):
        raise HTTPException(status_code=403, detail="host only")


def require_host_action(request: Request) -> None:
    """Host actions that need no one at the Windows screen: the host always, a LAN session when the switch is on."""
    if not (is_host(request) or request.app.state.settings.lan_host_actions):
        raise HTTPException(status_code=403, detail="host only")
