import shutil

NO_AGY = "set the agy path in Settings"


def resolve_agy(path: str | None) -> str | None:
    """The agy executable the path names, or None. which() finds `agy.exe` from `agy` on Windows (PATHEXT) and, on
    POSIX, only a file with the exec bit."""
    return shutil.which(path) if path else None
