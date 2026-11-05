"""A Siglus game's message font: read and rewrite the one line in its encrypted `Gameexe.dat`.

A Siglus game draws its text in the font `#CONFIG.FONT.NAME` of `Gameexe.dat` (encrypted), and a Japanese game names
one that has no Latin letters worth reading, so the translated English needs another. `siglus-ssu --gei` restores the
file to an `.ini` and compiles it back, encrypted only when a `暗号.dat` sits beside the `.ini`. The build therefore
restores the original, replaces that one value, compiles it, and reads the result back before anything is installed.
"""

import re
import shutil
from pathlib import Path

from app.engines.siglus import tool
from app.engines.siglus.extract import Run

GAMEEXE = "Gameexe.dat"
GAMEEXE_ORIGINAL = "Gameexe.original.dat"
INI = "Gameexe.ini"
KEY_TABLE = "暗号.dat"
_FONT_LINE = re.compile(r'^#CONFIG\.FONT\.NAME\s*=\s*"([^"\r\n]*)"', re.MULTILINE)
_BAD_NAME_CHARS = '"\r\n'
_WRONG_KEY = "Failed to decode Gameexe.dat payload"  # what siglus-ssu prints when the key source is not the file's


def font_name(ini: str) -> str | None:
    """The font the one `#CONFIG.FONT.NAME` line names, or None when the file does not hold exactly one."""
    found = _FONT_LINE.findall(ini)
    return found[0] if len(found) == 1 else None


def check_font_name(name: str) -> None:
    """ValueError unless `name` can sit between the quotes of the font line: not blank, no `"`, no line break."""
    if not name.strip() or any(char in name for char in _BAD_NAME_CHARS):
        raise ValueError(f"{name!r} is not a font name that can be written into Gameexe.dat")


def with_font(ini: str, name: str) -> str:
    """`ini` with only the value of its one font line replaced; ValueError for a bad name or a wrong line count."""
    check_font_name(name)
    found = list(_FONT_LINE.finditer(ini))
    if len(found) != 1:
        raise ValueError(f"Gameexe.ini holds {len(found)} #CONFIG.FONT.NAME lines, expected exactly one")
    value = found[0]
    return ini[:value.start(1)] + name + ini[value.end(1):]


def _failed(step: str, returncode: int, lines: list[str]) -> RuntimeError:
    tail = "; ".join([line.strip() for line in tool.scrub(lines) if line.strip()][-3:])
    return RuntimeError(f"siglus-ssu {step} failed (exit {returncode}): {tail}")


def _restore(dat: Path, key_source: Path | None, out: Path, run: Run) -> tuple[int, list[str], Path]:
    out.mkdir(parents=True, exist_ok=True)
    ini = out / INI
    ini.unlink(missing_ok=True)
    args = ["-x", "--gei", str(dat), str(out), *(["--angou", str(key_source)] if key_source else [])]
    returncode, lines = run(tool.command(*args), out)
    return returncode, lines, ini


def restore_ini(dat: Path, key_source: Path, out: Path, run: Run) -> str:
    """The `Gameexe.ini` text `dat` restores to under the key `key_source` (the game's `Scene.pck`) provides."""
    returncode, lines, ini = _restore(dat, key_source, out, run)
    if returncode != 0:
        raise _failed("-x --gei", returncode, lines)
    if not ini.is_file():
        raise RuntimeError(f"siglus-ssu -x --gei wrote no {INI}")
    return ini.read_bytes().decode("utf-8")  # bytes, so a BOM and CRLF stay in the text


def readable_with(dat: Path, key_source: Path, work: Path, run: Run) -> bool:
    """Whether `dat` restores under the key `key_source` provides. A game may encrypt its `Gameexe.dat` with the key
    in `SiglusEngine.exe` instead of the `Scene.pck` one; the tool then says so and False comes back. Any other
    failure still raises, so a broken tool is never read as a game with a key of its own."""
    returncode, lines, ini = _restore(dat, key_source, work, run)
    if returncode == 0 and ini.is_file():
        return True
    if any(_WRONG_KEY in line for line in lines):
        return False
    raise _failed("-x --gei", returncode, lines)


def build_gameexe(original: Path, key_source: Path, key_table: Path, font: str, work: Path, run: Run) -> Path:
    """The original `Gameexe.dat` with its font replaced, as `work/gei/Gameexe.dat`, proven by reading it back."""
    check_font_name(font)  # before any tool call
    edited = with_font(restore_ini(original, key_source, work / "restore", run), font)
    gei = work / "gei"
    shutil.rmtree(gei, ignore_errors=True)
    gei.mkdir(parents=True)
    (gei / INI).write_bytes(edited.encode("utf-8"))
    shutil.copyfile(key_table, gei / KEY_TABLE)
    returncode, lines = run(tool.command("-c", "--gei", str(gei), str(gei)), gei)
    if returncode != 0:
        raise _failed("-c --gei", returncode, lines)
    built = gei / GAMEEXE
    if not built.is_file() or not built.stat().st_size:
        raise RuntimeError(f"siglus-ssu -c --gei wrote no {GAMEEXE}")
    _read_back(built, key_source, edited, work / "check", run)
    return built


def _read_back(built: Path, key_source: Path, edited: str, check: Path, run: Run) -> None:
    """The result must restore to the edited text with the key, and must not restore without it: the game cannot
    read a plain file where it expects an encrypted one. The keyless call gets a copy with no `暗号.dat` beside it."""
    if restore_ini(built, key_source, check / "keyed", run) != edited:
        raise RuntimeError(f"the built {GAMEEXE} does not restore to the edited text")
    lone = check / "lone"
    lone.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(built, lone / GAMEEXE)
    returncode, _, plain_ini = _restore(lone / GAMEEXE, None, check / "plain", run)
    if returncode == 0 or plain_ini.exists():
        raise RuntimeError(f"the built {GAMEEXE} is not encrypted: it restores without the key")
