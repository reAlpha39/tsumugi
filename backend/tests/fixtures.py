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


def held_you_scene(db, you_line, hero_line):
    """`you_line` is a line of speech by Nana, `hero_line` the hero's line beside it; the hero holds the person
    entry おにいさん. Returns the line's source, which is clean when its English says "you"."""
    from app.db.models import Character, GlossaryEntry

    hero = Character(name_jp="主人公（名）", name_en="", aliases=[])
    nana = Character(name_jp="深山 ナナ", name_en="", aliases=["ナナ"])
    db.add_all([hero, nana])
    db.flush()
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id))
    you_line.source_raw, you_line.line_type, you_line.character_id = "「おにいさんの部屋で」", "dialogue", nana.id
    hero_line.character_id = hero.id
    db.flush()
    return you_line.source_raw
