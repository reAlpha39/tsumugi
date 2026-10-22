"""Kirikiri Z `.scn` text layer: VNTextPatch messages to and from KAG-style markup, and the tool wrapper.

VNTextPatch hands over each message as plain text with PSB control codes. `to_kag` turns it into the markup the
tag masking, QC, prompts and grid already understand (`mask` with a default ParserConfig), `from_kag` turns a
translation back.
"""

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

from app.core.config import Settings
from app.core.tools import run_tool

VNTEXTPATCH = "VNTextPatch/VNTextPatch.exe"

# VNTextPatch v0.0.41 `KirikiriScnScript.ControlCodeRegex` without its ruby branch (`ruby` below).
_CODE = r"""
    \\.             # escape sequence
  | %f.*?;          # font
  | %[bise].        # bold, italic, shadow, edge on/off
  | %\d+;           # font size
  | %[BS]           # big, small font size
  | \#.*?;          # color
  | %[rCRL]         # reset, center, right, left
  | %[pdwD]\d*;     # pitch, delay, wait (percentage), delay (ms)
  | %D\$.*?;        # delay (label name)
  | \$.*?;          # eval
  | &.*?;           # image
"""

_PIECE = re.compile(
    rf"""
    (?P<ruby>\[(?P<reading>.+?)\])      # ruby text before its base character
  | (?P<br>\r\n)                        # a `\\n` in the PSB, a reflow break
  | (?P<code>
        \A[\t*;@]                       # a leading one would parse as KAG indentation, comment, label or command
      | {_CODE}
      | [\r\n]                          # a lone one would parse as a KAG line break
    )
  | (?P<bracket>\[)
    """,
    re.VERBOSE,
)
_UNSAFE_IN_ATTR = re.compile(r'[%"\]\r\n]')
_RUBY_TEXT = str.maketrans({'"': "”", "\r": None})  # the reading is display-only, and dropped on export
_KAG = re.compile(r'\[\[|\[r\]|\[scn c="([^"]*)"\]|\[ruby [^\]]*\]')
_RESTORED = {"[[": "[", "[r]": "\r\n"}


def _keep_tag(code: str) -> str:
    """`[scn c="…"]`, with what would end the tag or its quotes percent-encoded."""
    encoded = _UNSAFE_IN_ATTR.sub(lambda m: f"%{ord(m[0]):02X}", code)
    return f'[scn c="{encoded}"]'


def _piece(m: re.Match[str]) -> str:
    if m["ruby"]:
        return f'[ruby text="{m["reading"].translate(_RUBY_TEXT)}"]'
    if m["br"]:
        return "[r]"
    if m["code"]:
        return _keep_tag(m["code"])
    return "[["


def to_kag(message: str) -> str:
    return _PIECE.sub(_piece, message)


def from_kag(text: str) -> str:
    """Translated text back to a message: breaks and codes return, ruby tags go, `[[` becomes `[`."""
    return _KAG.sub(lambda m: unquote(m[1]) if m[1] is not None else _RESTORED.get(m[0], ""), text)


def to_psb(message: str) -> str:
    """A message as `insertlocal` must get it: it writes the text raw, and the PSB's own break is the two characters
    backslash and `n` (as in the game's scenes). `extractlocal` shows that as CR LF, which the game draws as a box."""
    return message.replace("\r\n", "\\n")


def entry_hash(name: str | None, message: str) -> str:
    return hashlib.sha1(json.dumps([name, message], ensure_ascii=False).encode("utf-8")).hexdigest()


def extract(settings: Settings, scn_dir: Path, json_dir: Path) -> None:
    json_dir.mkdir(parents=True, exist_ok=True)  # VNTextPatch fails if its output folder is missing
    run_tool(settings, VNTEXTPATCH, ["extractlocal", str(scn_dir), str(json_dir)])


def insert(settings: Settings, scn_dir: Path, json_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_tool(settings, VNTEXTPATCH, ["insertlocal", str(scn_dir), str(json_dir), str(out_dir)])
