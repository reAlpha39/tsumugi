import shutil

NO_AGY = "set the agy path in Settings"


class AgyPathError(LookupError):
    """agy_path is unset or names no executable. The message is the text for the owner."""


def resolve_agy(path: str | None) -> str | None:
    """The agy executable the path names, or None. which() finds `agy.exe` from `agy` on Windows (PATHEXT) and, on
    POSIX, only a file with the exec bit."""
    return shutil.which(path) if path else None

AGY_NO_TOOLS = '{"permissions":{"allow":[]}}'
