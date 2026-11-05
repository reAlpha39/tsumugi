"""Sana-chan's text routine drops every English `n`, and the two edits that stop it.

The game's `@T` macro prints through `$fkds_sys_text` in its own scene `_00_fkds.ss`, which walks a string one
character at a time. Both of its paths (the message window and the speech-bubble loop) test for `N` to find the `NLI`
line-break token and have no branch for an `N` that is not one. Siglus compares strings without case, so every `n` and
`N` in an English line is swallowed. Japanese text never holds an ASCII `N`, which is why the game works as shipped.

The fix is keyed to this exact routine, not to any script that tests `=="N"`: `patch_routine` rewrites the two known
sites and gives up (`None`) unless each occurs exactly once, so code nobody has read is never changed. It works on
decoded text and leaves line endings alone. The patched routine still reads `nli` in any case as a line break, which
`nli_warning` reports for an English line.
"""

from pathlib import Path

ROUTINE_SCENE = "_00_fkds"

# Bubble path: take the `N` branch only for a real `NLI`, so a lone `N` falls through to the ordinary-character branch.
_BUBBLE_SITE = 'IF($stmp[00]=="N"){'
_BUBBLE_FIX = 'IF(($stmp[00]=="N")&&($msg_fk.mid($count[00],3)=="NLI")){'

# Window path: a lone `N` (no `NLI`) is appended like any other character.
_WINDOW_SITE = 'case("N")\tIF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}'
_WINDOW_FIX = _WINDOW_SITE + "else{$msg_bl += $msg_org.mid($tmp[00],1)}"

_SITES = ((_BUBBLE_SITE, _BUBBLE_FIX), (_WINDOW_SITE, _WINDOW_FIX))


def find_routine(source: Path) -> Path | None:
    """The `_00_fkds.ss` under `source` (any case), or None."""
    target = f"{ROUTINE_SCENE}.ss"
    return next((p for p in sorted(source.rglob("*")) if p.name.casefold() == target and p.is_file()), None)


def patch_routine(text: str) -> str | None:
    """`text` with both `N` checks rewritten, or None when either site is missing or occurs more than once."""
    if any(text.count(site) != 1 for site, _ in _SITES):
        return None
    for site, fix in _SITES:
        text = text.replace(site, fix)
    return text


def patched_routine(routine: Path) -> str | None:
    """The patched text of the routine file at `routine`, or None when it is not cp932 or not the known routine."""
    try:
        return patch_routine(routine.read_bytes().decode("cp932"))
    except UnicodeDecodeError:
        return None


def nli_warning(rel: str, ordinal: int, body: str) -> str | None:
    """A warning when English `body` holds `nli` in any case, which the routine reads as a line break."""
    if "nli" not in body.casefold():
        return None
    return f'{rel}:{ordinal} holds "nli", which this game\'s text routine reads as a line break'
