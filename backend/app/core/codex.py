import shutil

from app.core.agy import AgyPathError

NO_CODEX = "set the Codex path in Settings"


class CodexPathError(AgyPathError):
    """codex_path is unset or names no executable. An AgyPathError so every route that reports a missing CLI path
    reports this one too; the message is the text for the owner."""


def resolve_codex(path: str | None) -> str | None:
    """The Codex executable the path names, or None. which() finds `codex.exe` or the npm `codex.cmd` on Windows."""
    return shutil.which(path) if path else None
