import shutil

NO_AGY = "set the agy path in Settings"


class AgyPathError(LookupError):
    """agy_path is unset or names no executable. The message is the text for the owner."""


def resolve_agy(path: str | None) -> str | None:
    """The agy executable the path names, or None. which() finds `agy.exe` from `agy` on Windows (PATHEXT) and, on
    POSIX, only a file with the exec bit."""
    return shutil.which(path) if path else None

# --settings replaces only the keys it names; the owner's settings.json still applies to the rest. So every key that
# loosens a permission is pinned: agentMode "auto" approved run_command and a plain read outside the folder ran on
# agy 1.4.12 (Windows) with only an empty allow list. The deny rules hold even under "auto"; null is agy's default mode.
AGY_NO_TOOLS = ('{"permissions":{"allow":[],"deny":["command(*)","read_file(*)","write_file(*)","mcp(*)"]},'
                '"agentMode":null,"allowNonWorkspaceAccess":false}')
