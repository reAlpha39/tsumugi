import sys
from pathlib import Path

import pytest

from app.core.agy import resolve_agy


def test_resolve_agy_finds_an_executable(tmp_path):
    name = "agy.exe" if sys.platform == "win32" else "agy"
    agy = tmp_path / name
    agy.write_bytes(b"MZ")
    agy.chmod(0o755)  # which() needs the exec bit on POSIX
    assert resolve_agy(str(agy)) == str(agy)


def test_resolve_agy_none_for_missing_or_empty(tmp_path):
    assert resolve_agy(None) is None
    assert resolve_agy("") is None
    assert resolve_agy(str(tmp_path / "agy")) is None


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows adds .exe through PATHEXT")
def test_resolve_agy_adds_exe(tmp_path):
    (tmp_path / "agy.exe").write_bytes(b"MZ")
    assert Path(resolve_agy(str(tmp_path / "agy"))) == tmp_path / "agy.exe"


def test_no_tools_settings_deny_every_own_tool_and_pin_the_loose_owner_keys():
    # The owner's agy settings.json still applies under --settings for every key not named here.
    # On the Windows box agentMode "auto" approved run_command, and a plain read outside the folder ran.
    import json
    from app.core.agy import AGY_NO_TOOLS
    settings = json.loads(AGY_NO_TOOLS)
    assert settings['permissions'] == {
        'allow': [], 'deny': ['command(*)', 'read_file(*)', 'write_file(*)', 'mcp(*)']}
    assert settings['agentMode'] is None
    assert settings['allowNonWorkspaceAccess'] is False
