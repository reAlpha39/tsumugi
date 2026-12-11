"""Finds two characters the script says are one person (`由岐子って瑞花の本名なんですか？`), asks the model, and
turns its answer into an `identity` proposal. Accepting it is app.identities' business.

Code picks the evidence: a line holding an identity marker, with both characters' names within WINDOW lines of it in
the same file. Without that evidence no pair is asked about."""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.characters import character_keys
from app.db.models import Character, Line, Proposal
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.importer import ORPHANED
from app.translation.candidates import plain_text
from app.translation.names import MIN_MENTION_KEY, _flat
from app.translation.runners import ChunkRequest, Reply

IDENTITY_KIND = "identity"
WINDOW = 3  # lines on each side of a marker line
MAX_PAIRS = 20  # per Reference run
MAX_WINDOWS = 5  # evidence windows per pair
IDENTITY_BATCH = 5
NOTE_CUT = 200
# A statement that a name is someone's real, false or other name: both names may sit in nearby lines.
MARKERS = re.compile(r"本名|偽名|正体|同一人物|名乗|呼び名|旧姓")
# A correction such as 「瑞花ではない、由岐子様だ」: too common alone, so both names must be in that line.
CORRECTIONS = re.compile(r"ではない|ではなく|じゃなくて")

SYSTEM = """You help set up the characters of a visual novel translation.
Each numbered pair is two characters the script lists separately, with the lines where both names occur near a statement about names.
Decide whether the two are one person under two names (a real name and a used name, an alias, a former name, a title).
Answer "same" only when the lines say so; two people who share a scene, a family or a role are "different".
Reply with only one JSON object from each pair number to:
- "text": "same" or "different".
- "note": a short reason, citing the line.
- "note_a": for "same", one English sentence for the first character's notes, under 200 characters, naming the other name and which is the real name, so a translator knows lines about or to that name are about or to this character. "" for "different".
- "note_b": the same for the second character.
Write no other text.
Example reply: {"1": {"text": "same", "note": "#12 says 由岐子 is 瑞花's real name.", "note_a": "Her real name is 由岐子 (Yukiko); lines about or to 由岐子 are about or to her.", "note_b": "由岐子 is the real name of 瑞花 (Mizuha): the same person."}}"""


@dataclass(frozen=True)
class IdentityPair:
    a_id: int
    b_id: int
    a_name: str
    b_name: str
    a_en: str
    b_en: str
    marker_ids: tuple[int, ...]
    window_lines: tuple[tuple[int, str], ...]  # (line id, "speaker: text") in script order, windows joined
    windows: int


def pair_key(a_id: int, b_id: int) -> str:
    low, high = sorted((a_id, b_id))
    return f"{low}-{high}"


def _keys(c: Character) -> set[str]:
    keys = {"".join(k.split()) for k in character_keys(c)}
    return {k for k in keys if len(k) >= MIN_MENTION_KEY}


def _linked(a: Character, a_keys: set[str], b: Character, b_keys: set[str]) -> bool:
    """A pair whose notes already name each other needs no proposal."""
    return any(k in (a.notes or "") for k in b_keys) or any(k in (b.notes or "") for k in a_keys)


def _texts(lines: Sequence[Line], config: ParserConfig) -> dict[int, list[tuple[Line, str]]]:
    by_file: dict[int, list[tuple[Line, str]]] = defaultdict(list)
    for line in sorted(lines, key=lambda l: (l.file_id, l.ordinal)):
        if line.status == ORPHANED:
            continue
        try:
            by_file[line.file_id].append((line, plain_text(line, config)))
        except ParseError:
            continue
    return by_file


def _decided(db: Session) -> set[str]:
    return {key for (key,) in db.query(Proposal.key).filter(Proposal.kind == IDENTITY_KIND)}


def find_identity_pairs(db: Session, lines: Sequence[Line], config: ParserConfig) -> list[IdentityPair]:
    """The pairs to ask about, most evidence first, at most MAX_PAIRS. Pairs already proposed in any status, or
    already linked in their notes, are left out."""
    characters = sorted(db.query(Character).all(), key=lambda c: c.id)
    keys = {c.id: _keys(c) for c in characters}
    decided = _decided(db)
    found: dict[tuple[int, int], list[tuple[int, list[tuple[Line, str]]]]] = defaultdict(list)
    for rows in _texts(lines, config).values():
        for i, (line, text) in enumerate(rows):
            if MARKERS.search(text):
                window = rows[max(0, i - WINDOW) : i + WINDOW + 1]
            elif CORRECTIONS.search(text):
                window = [(line, text)]
            else:
                continue
            joined = "\n".join(t for _, t in window)
            present = [c for c in characters if any(k in joined for k in keys[c.id])]
            for x in range(len(present)):
                for y in range(x + 1, len(present)):
                    found[(present[x].id, present[y].id)].append((line.id, window))
    by_id = {c.id: c for c in characters}
    pairs: list[IdentityPair] = []
    for (a_id, b_id), hits in found.items():
        a, b = by_id[a_id], by_id[b_id]
        if pair_key(a_id, b_id) in decided or _linked(a, keys[a_id], b, keys[b_id]):
            continue
        pairs.append(_pair(a, b, hits[:MAX_WINDOWS], len(hits)))
    pairs.sort(key=lambda p: (-p.windows, p.a_id, p.b_id))
    return pairs[:MAX_PAIRS]


def _pair(a: Character, b: Character, hits: list[tuple[int, list[tuple[Line, str]]]], count: int) -> IdentityPair:
    seen: dict[int, str] = {}
    for _, window in hits:
        for line, text in window:
            seen.setdefault(line.id, f"{line.speaker_raw}: {text}" if line.speaker_raw else text)
    return IdentityPair(
        a_id=a.id, b_id=b.id, a_name=a.name_jp, b_name=b.name_jp,
        a_en=(a.name_en or "").strip(), b_en=(b.name_en or "").strip(),
        marker_ids=tuple(marker for marker, _ in hits),
        window_lines=tuple(sorted(seen.items())),
        windows=count,
    )


def _named(name: str, english: str) -> str:
    return f"{name} ({english})" if english else name


def identity_request(pairs: Sequence[IdentityPair]) -> ChunkRequest:
    sections = []
    for n, p in enumerate(pairs, start=1):
        evidence = "\n".join(f"  #{line_id} {_flat(text)}" for line_id, text in p.window_lines)
        sections.append(f"{n}. {_named(p.a_name, p.a_en)} and {_named(p.b_name, p.b_en)}\n{evidence}")
    user = "Pairs, each with its lines:\n" + "\n\n".join(sections)
    return ChunkRequest(system=SYSTEM, user=user, line_ids=tuple(range(1, len(pairs) + 1)))


def _note(value: object) -> str:
    return _flat(value)[:NOTE_CUT] if isinstance(value, str) else ""


def _proposal(job_id: int, p: IdentityPair, reply: Reply) -> Proposal | None:
    answer = (reply.text or "").strip().lower()
    note = _note(reply.note)
    payload = {
        "character_ids": [p.a_id, p.b_id],
        "names": [p.a_name, p.b_name],
        "note_a": _note(reply.extra.get("note_a")),
        "note_b": _note(reply.extra.get("note_b")),
        "sample_line_ids": list(p.marker_ids),
    }
    key = pair_key(p.a_id, p.b_id)
    if answer == "different":
        return Proposal(kind=IDENTITY_KIND, key=key, payload=payload, status="declined", note=note, job_id=job_id)
    if answer != "same" or not payload["note_a"] or not payload["note_b"]:
        return None
    return Proposal(kind=IDENTITY_KIND, key=key, payload=payload, status="pending", note=note, job_id=job_id)


def collect_identity(job_id: int, pairs: Sequence[IdentityPair], replies: Mapping[int, Reply]) -> list[Proposal]:
    """One proposal per pair the model answered usably; replies are numbered as the request numbers the pairs."""
    proposals = []
    for n, p in enumerate(pairs, start=1):
        if (reply := replies.get(n)) is not None and (prop := _proposal(job_id, p, reply)) is not None:
            proposals.append(prop)
    return proposals
