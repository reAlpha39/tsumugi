from typing import Literal

from app.engines.kirikiri.ks_parser import ParserConfig, encode_utf16

_LINES = [
    ";コメント",
    "*start|開始",
    "[cm]",
    "【セイバー】",
    '@voice storage="s01"',
    "「シロウ、下がって！」[p]",
    '夜の[ruby text="せい"]聖杯戦争が始まる。[r]',
    "もう戻れない。[l][p]",
    "[link target=*a]戦う[endlink][r]",
    "[link target=*b]逃げる[endlink]",
    "[s]",
    "*a",
    "[iscript]",
    'var x = "[p]テキスト";',
    "[endscript]",
    '[name text="リン"]',
    "「待ちなさい」[p]",
    '[select text="はい" target=*c]',
    "\t「[[括弧]」[p]",
]
SAMPLE_KS = "\r\n".join(_LINES) + "\r\n"
SAMPLE_CONFIG = ParserConfig.from_dict({"speaker_tag": "name.text", "text_attrs": ["select.text"]})


def ks_bytes(text: str, encoding: Literal["utf-16", "cp932"]) -> bytes:
    return encode_utf16(text) if encoding == "utf-16" else text.encode("cp932")
