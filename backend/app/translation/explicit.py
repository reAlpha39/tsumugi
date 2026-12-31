"""Explicit-text checks shared by the Context line's sample picker, the CLI runners' content guard and Route review."""

import re
import unicodedata
from collections.abc import Sequence
from typing import NamedTuple

from app.translation.runners import RunnerError

# An h that stands alone in a script name (`03h_a`, `09ah`, `ゆりh`, `_h01`, `h01`), but not the scene after it
# (`01h_after`, `02h後`) and not a route called h (`h01_01`).
H_FILE = re.compile(r"(?i)((?:(?<=[^a-z])|(?<=\d[a-z]))h(?![a-z]|後|_after)|_exh\.|^h_|^h\d+\.)")
HEARTS = re.compile(r"[♥♡❤]")
# ponytail: a fixed word list (a dropped line only costs a sample).
# Upgrade path: a per-game list, or the runner's own block signal.
EXPLICIT = re.compile(
    "ペニス|チンポ|チンチン|ちんぽ|おちんちん|マンコ|まんこ|オマンコ|クリトリス|精液|ザーメン|射精|挿入|膣|子宮|乳首"
    "|フェラ|セックス|アナル|ケツマンコ|イク|イッちゃ|イっちゃ|陰毛|勃起|愛液|潮吹|中出し|精子|おっぱい|パイズリ"
    "|処女膜|絶頂|犯さ|犯し|レイプ|輪姦|性器|肉棒|おしっこ|オシッコ|ァー|ンッ|ぁっ|ぁん"
    "|我慢汁|ナイズリ|チンコ|ちんこ|カウパー|オナニー|淫|痴女"
    "|(?<![スユ])イッ"  # not スイッチ (a switch) or ユイット
)
# For Route review only: `is_explicit` leaves it out, so it changes nothing in what the runners' guard holds back.
# `re.A`, because a kana or kanji next to a Latin word would otherwise count as part of it.
SEXUAL_EN = re.compile(
    r"(?i)\b(cum\w*|able to come|make (me|you|her|him) come|com(e|ing) inside|came inside|sex\w*|dicks?|cocks?|puss\w*"
    r"|penis\w*|breasts?|boobs?|tits?|nipples?|horny|orgasm\w*|condoms?|naked|erect\w*|thrust\w*|blowjobs?"
    r"|masturbat\w*|wet down|virgin\w*)\b",
    re.A,
)
AROUND_EXPLICIT = 15  # rows on either side of an explicit one: about the call of 30 lines the guard blocks for it


class GuardRow(NamedTuple):
    id: int
    speaker: str | None
    source: str
    translation: str | None


def base_name(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]


def is_explicit_script(path: str) -> bool:
    """Also with fullwidth letters, as Group scripts reads the names."""
    return bool(H_FILE.search(base_name(unicodedata.normalize("NFKC", path))))


def is_explicit(text: str) -> bool:
    return bool(HEARTS.search(text) or EXPLICIT.search(text))


def is_sexual(text: str) -> bool:
    """`is_explicit` or a sexual English word, also in fullwidth letters or right after a raw `\\n` line break."""
    return is_explicit(text) or bool(SEXUAL_EN.search(unicodedata.normalize("NFKC", text.replace("\\n", " "))))


def kept_out(script: str, rows: Sequence[GuardRow]) -> frozenset[int]:
    """The ids of a script's rows, given in story order, that a Route review session must not see: all of an h-scene
    script, the rows around an explicit one, and each row with a sexual English word."""
    if is_explicit_script(script):
        return frozenset(row.id for row in rows)
    texts = ["\n".join((row.speaker or "", row.source, row.translation or "")) for row in rows]
    around = {
        near
        for at, text in enumerate(texts) if is_explicit(text)
        for near in range(at - AROUND_EXPLICIT, at + AROUND_EXPLICIT + 1)
    }
    return frozenset(row.id for at, row in enumerate(rows) if at in around or is_sexual(texts[at]))


def guard_error(cli: str) -> RunnerError:
    """What a CLI runner raises when the content guard keeps a prompt from it: a block the pipeline can tell apart."""
    return RunnerError(f"kept from {cli} by the content guard", reason="blocked", guarded=True)
