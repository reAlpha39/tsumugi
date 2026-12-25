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

# An agy runner call goes through this agent when the agy switch is on (Settings.cli_custom_agent), written into the call's empty working folder and named with
# --agent=. It drops agy's own system prompt (the machine's plugins, skills, MCP servers, subagents and artifact
# guide: about 24k input tokens per call on the owner's box). The frontmatter keys come from the agy 1.5.27 binary,
# not its docs; a later agy may ignore them silently (docs/known-limits.md). tools: [] does not remove agy's
# built-in tools, so AGY_NO_TOOLS stays. Screened in docs/records/2026-12-09-agy-bare-agent-screen-results.md.
AGY_AGENT_NAME = "tsumugi-runner"
AGY_AGENT = """---
name: tsumugi-runner
description: Bare text-in text-out translator with no tools.
mainAgent: true
subagent: false
tools: []
inheritCustomizations: false
inheritMcp: false
skills: []
plugins: []
mcpServers: []
---
Follow the user's instructions exactly and reply with only what they ask for.
"""
