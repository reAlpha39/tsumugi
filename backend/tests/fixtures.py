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


def held_you_project(db, *, linked=True, hero_exists=True, status="accepted", hero_aliases=()):
    """For the API tests: on the sample project's first two lines, Nana's "In your room." (a held "you" line, QC applied)
    beside the hero's line, both with speaker tags. `linked` ties the person entry おにいさん to the hero;
    `hero_exists` False leaves the hero without a character, so the tag matches none; `hero_aliases` can name the
    entry's Japanese, so the hero holds it by name with no link. Returns (entry, you_line, hero_line)."""
    from app.db.models import Character, GlossaryEntry, Line
    from app.qc.rules import apply_qc

    hero_line, you_line = db.query(Line).order_by(Line.ordinal).limit(2).all()
    nana = Character(name_jp="深山 ナナ", name_en="", aliases=["ナナ"])
    hero = Character(name_jp="主人公（名）", name_en="", aliases=list(hero_aliases)) if hero_exists else None
    db.add_all([nana, *([hero] if hero else [])])
    db.flush()
    entry = GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person",
                          character_id=hero.id if hero and linked else None)
    db.add(entry)
    you_line.speaker_raw, you_line.character_id = "ナナ", nana.id
    hero_line.speaker_raw, hero_line.character_id = "主人公（名）", hero.id if hero else None
    you_line.source_raw, you_line.line_type = "「おにいさんの部屋で」", "dialogue"
    you_line.translation, you_line.status = '"In your room."', status
    db.flush()
    apply_qc(you_line, SAMPLE_CONFIG)
    db.flush()
    return entry, you_line, hero_line
