"""Name readings that contradict each other: a Japanese name sitting inside a longer one (`一登` in `常坂一登`) must
have its English at the start of a word in the longer name's English. Pure, apart from the project read."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.characters import character_keys, name_part_english
from app.db.models import Character, GlossaryEntry, Proposal
from app.proposals import flag

CONFLICT = "name reading conflicts with"
CHECKER = "the name check"
_PROPOSAL_STATUSES = ("pending", "flagged")  # an accepted one is frozen at accept time; the owner's rows hold the truth


@dataclass(frozen=True)
class Reading:
    key: str
    english: str
    proposal_id: int | None  # None for owner data
    is_name: bool = False  # a reading of a person's name: only these can be the shorter side of a conflict


def conflict_reason(other: Reading) -> str:
    return f"{CONFLICT} {other.key} = {other.english}"


_KATAKANA = "[\u30a1-\u30fa\u30fc]"  # ァ to ヺ and ー; the middle dot ・ separates names
_HIRAGANA = "[\u3041-\u3096]"


def _as_word_in(short: str, long: str) -> bool:
    """`short` occurs in `long` as a word: a kana key flanked by the same kana on either side (トラ in レストラン)
    is a piece of another word. Any other key counts wherever it occurs."""
    for script in (_KATAKANA, _HIRAGANA):
        if re.fullmatch(f"{script}+", short):
            return re.search(f"(?<!{script}){re.escape(short)}(?!{script})", long) is not None
    return short in long


def _conflicts(a: Reading, b: Reading) -> bool:
    """`a`, a name reading, sits inside `b`'s key as a word and its English, a capitalised name, starts no word of
    `b`'s."""
    return (
        a.is_name
        and len(a.key) >= 2
        and a.key != b.key
        and _as_word_in(a.key, b.key)
        and a.english[:1].isupper()
        and re.search(rf"(?<!\w){re.escape(a.english.casefold())}", b.english.casefold()) is None
    )


def find_conflicts(readings: Sequence[Reading]) -> list[tuple[Reading, Reading]]:
    """Each (shorter, longer) pair that conflicts."""
    return [(a, b) for a in readings for b in readings if _conflicts(a, b)]


def first_conflict(reading: Reading, readings: Sequence[Reading]) -> Reading | None:
    return next((o for o in readings if _conflicts(reading, o) or _conflicts(o, reading)), None)


def _is_new_speaker(p: Proposal) -> bool:
    return p.kind == "character" and p.status == "pending" and bool(p.payload.get("is_new"))


def is_description(c: Character) -> bool:
    """A character speaker naming made from a one-word tag (`レストラン店員` = Restaurant Staff, `客Ａ` = Customer A),
    untouched by the owner: it describes a role, so it is not a name reading. One with a family name, a name in
    parts, an owner edit or another origin (VNDB, by hand) is a person's name."""
    return c.auto_named and not c.user_edited_fields and not c.family_en and len(c.name_jp.split()) == 1


def project_readings(db: Session) -> list[Reading]:
    """Every name reading the project holds: the owner's characters (not descriptions) and glossary entries and the
    open proposals, of which only the pending ones carry their id (the only ones a check may flag)."""
    readings: list[Reading] = []
    held: set[str] = set()  # keys a character holds: a stale new-speaker proposal for one is not a reading
    for c in db.query(Character):
        held.update(character_keys(c))
        if is_description(c):
            continue
        keys = [*character_keys(c), *c.name_jp.split(), "".join(c.name_jp.split())]
        for key in dict.fromkeys(keys):
            if english := name_part_english(c, key):
                readings.append(Reading(key, english, None, is_name=True))
    names = {r.key for r in readings}  # a glossary key naming a character is a name reading too
    proposals = db.query(Proposal).filter(Proposal.status.in_(_PROPOSAL_STATUSES)).order_by(Proposal.id).all()
    proposals = [p for p in proposals if not (_is_new_speaker(p) and p.key in held)]
    names |= {p.key for p in proposals if _is_new_speaker(p)}
    readings += [Reading(e.source_term, e.target_term, None, e.source_term in names)
                 for e in db.query(GlossaryEntry) if e.target_term]
    for p in proposals:
        if p.kind == "glossary":
            english, is_name = p.payload.get("english"), p.key in names
        elif _is_new_speaker(p):
            english, is_name = p.payload.get("name"), True
        else:
            continue
        if english:
            readings.append(Reading(p.key, english, p.id if p.status == "pending" else None, is_name))
    return readings


def flag_conflicts(db: Session) -> list[tuple[Proposal, str]]:
    """Flags each pending proposal on either side of a conflict, so the owner decides and the judge skips it."""
    flagged: list[tuple[Proposal, str]] = []
    for a, b in find_conflicts(project_readings(db)):
        for mine, other in ((a, b), (b, a)):
            prop = db.get(Proposal, mine.proposal_id) if mine.proposal_id is not None else None
            if prop is None or prop.status != "pending":
                continue
            reason = conflict_reason(other)
            flag(db, prop, reason, by=CHECKER)
            prop.payload = {**prop.payload, "judged": {"verdict": "flag", "gate": reason, "runner": "name check"}}
            flagged.append((prop, reason))
    return flagged
