"""Explicit-text checks shared by the Context line's sample picker and the CLI runners' content guard."""

import re

from app.translation.runners import RunnerError

H_FILE = re.compile(r"(?i)(_h[._\d]|\dh\.|^h_|_h$)")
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


def is_explicit(text: str) -> bool:
    return bool(HEARTS.search(text) or EXPLICIT.search(text))


def guard_error(cli: str) -> RunnerError:
    """What a CLI runner raises when the content guard keeps a prompt from it: a block the pipeline can tell apart."""
    return RunnerError(f"kept from {cli} by the content guard", reason="blocked", guarded=True)
