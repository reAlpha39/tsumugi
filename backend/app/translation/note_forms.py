"""Lists the other wordings a flexible glossary entry's note allows, so QC accepts what the note tells a translator
to write. The models read the note, but the glossary check knows only the main wording and the listed forms.

The model reads the note; code keeps only a wording that stands in the note and that the note does not forbid."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import AbstractSet

from sqlalchemy.orm import Session

from app.db.models import Character, GlossaryEntry, GlossaryForm
from app.glossary_forms import FORM_CAP, KIND_FLEXIBLE, NOTE_ORIGIN
from app.glossary_matching import target_mentioned
from app.translation.name_conflicts import is_description
from app.translation.names import _flat
from app.translation.runners import ChunkRequest, Reply

NOTE_BATCH = 20
WHEN_CUT = 80

SYSTEM = """You read the glossary notes of a visual novel translation.
Each numbered entry has a Japanese term, its main English and a note for translators. A check refuses a line whose English holds neither the main English nor a listed wording, so list every other English wording the note allows for that term.
A wording is English that can stand in the translated line exactly as it is. Copy it from the note word for word, without quotation marks and without a person's name on it. Leave out:
- words that describe what to write instead of being it, such as "a polite greeting", "the fitting title" or "freely"
- a wording that only adds a possessive or a name to the main English, or changes its capitals
- a pronoun such as "you" or "I"
- a wording the note forbids
- a wording the note gives for another Japanese word; a longer word that holds the term is not another word
Most notes allow no other wording; then the list is empty.
Reply with only one JSON object from each entry number to:
- "text": "ok".
- "forms": a list of {"form": the wording, "when": where the note allows it, in a few words}."""

_LETTERS = re.compile(r"[^\W\d_]+")
_QUOTES = str.maketrans("“”‘’", "\"\"''")
_ASIDE = re.compile(r"\([^()]*\)")
_ABBREVIATION = re.compile(r"\b(?:mrs?|ms|dr|e\.g|i\.e)\.")
_CLAUSE_END = re.compile(r"[.(]|;(?!\s*[\"'])")  # a semicolon before a quoted wording goes on with a list
_BAN = re.compile(
    r"\b(?:never|not|no|cannot|drop|avoid|instead of|rather than)\b|n't\b|\bprefer\b.*\bover\b|\bwithout\s+[\"']?$"
)
_BANNED_AFTER = re.compile(
    r"[\"']?\s+(?:never\b(?!\s*[\"'])|(?:(?:is|are)\s+(?:not|never|wrong|forbidden)|(?:isn|aren|shouldn|mustn)'t"
    r"|(?:should|must)\s+(?:not|never|be\s+avoided))\b)"
)
TITLE_WORDS = "lady|lord|liege|highness|majesty|grace|excellency"
_POSSESSIVES = "his or her|my|your|his|her|our|their"
# What is cut in front of a wording. A possessive stays in a title ("Your Highness", "my lady"), and a capital A can be
# a grade ("A rank").
_LEADING = re.compile(
    rf"(?:(?:a|[Aa]n|[Tt]he)\s+|(?i:{_POSSESSIVES})\s+(?=[a-z])(?!(?:or|{TITLE_WORDS})\b))(?!(?:one|own|other|same)$)"
)
_JAPANESE = "([ぁ-ヿ一-鿿々]+)"
_FOR_JAPANESE = re.compile(rf"[\"',]*\s*(?:(?:is\s+)?(?:for|in)\b|=|(?=\())\s*[\"'「『(]*{_JAPANESE}")
_JAPANESE_IS = re.compile(rf"{_JAPANESE}[\"'」』)]*\s*(?:=|→|:|\b(?:is|as)\b)\s*[\"']?(?:(?:an?|the|{_POSSESSIVES})\s+)?$")


@dataclass(frozen=True)
class NoteForm:
    text: str
    when: str


def english_names(characters: Iterable[Character]) -> frozenset[str]:
    """Each word of the characters' English names, in lower case. A role tag (Manager) is no name."""
    names = (n for c in characters if not is_description(c) for n in (c.name_en, c.family_en, c.given_en, c.speaker_en) if n)
    return frozenset(word for name in names for word in _LETTERS.findall(name.casefold()))


def note_request(entries: Sequence[GlossaryEntry]) -> ChunkRequest:
    items = [f"{n}. {e.source_term} = {e.target_term}\n   Note: {_flat(e.notes)}" for n, e in enumerate(entries, start=1)]
    return ChunkRequest(system=SYSTEM, user="Entries:\n" + "\n".join(items), line_ids=tuple(range(1, len(entries) + 1)))


def _plain(text: str) -> str:
    return _flat(text.translate(_QUOTES)).casefold()


def _places(note: str, form: str, term: str) -> list[bool]:
    """For each place where the note holds the wording as whole words, True when it does not forbid it there. Empty when
    the note gives the wording for another Japanese word."""
    places: list[bool] = []
    for place in re.finditer(rf"(?<![\w-]){re.escape(form)}(?![\w-])", note):
        before = note[: place.start()]
        words = (_FOR_JAPANESE.match(note, place.end()), _JAPANESE_IS.search(before))
        if any(word and term not in word[1] for word in words):
            return []
        clause = _CLAUSE_END.split(_ABBREVIATION.sub("", _ASIDE.sub("", before)))[-1]
        places.append(not (_BAN.search(clause) or _BANNED_AFTER.match(note, place.end())))
    return places


def _cut(text: str) -> str:
    return text[found.end() :] if (found := _LEADING.match(text)) else text


def _bare(note: str, text: str, term: str, taken: AbstractSet[str], answered: AbstractSet[str]) -> str:
    """The wording without its leading article or possessive: "a guest" listed as "guest" also covers "what guest". It
    stays whole when the note forbids the bare word somewhere or gives it for another term, holds it with a suffix
    ("guest-san", which the check would accept too), or quotes it alone and the model did not list it."""
    bare = _cut(text)
    form = bare.casefold()
    places = _places(note, form, term)
    suffixed = re.search(rf"(?<![\w-]){re.escape(form)}-", note)
    left_out = form not in answered and re.search(rf"[\"']{re.escape(form)}[\"']", note)
    return bare if places and all(places) and form not in taken and not suffixed and not left_out else text


def _answered(item: object) -> str:
    """The wording of one item of the reply; empty when it has none."""
    raw = item.get("form") if isinstance(item, dict) else None
    return _flat(raw.translate(_QUOTES)).strip("\"' ") if isinstance(raw, str) else ""


def kept_forms(
    entry: GlossaryEntry, reply: Reply, *, listed: Sequence[str], names: AbstractSet[str], entries: Iterable[GlossaryEntry]
) -> list[NoteForm] | None:
    """The wordings of the reply the entry may list beside its main English and the ones `listed`; None when the
    reply has no usable list."""
    from app.translation.audit import _only_pronouns  # it imports prepare, which imports this module

    answer = reply.extra.get("forms")
    if not isinstance(answer, list):
        return None
    note = _plain(entry.notes)
    # A longer term with its own entry (お兄さん beside 兄さん) is checked there, so its English is not allowed here.
    longer = [_plain(e.target_term) for e in entries if e.source_term != entry.source_term and entry.source_term in e.source_term]
    taken = {*longer, *map(_cut, longer)}
    answered = {_answered(item).casefold() for item in answer}
    accepted = [entry.target_term, *listed]
    kept: list[NoteForm] = []
    for item in answer:
        text = _answered(item)
        form, words = text.casefold(), _LETTERS.findall(text)
        named = any(word[0].isupper() and word.casefold() in names for word in words)  # "the cook" is a role, Cook a name
        if len(accepted) >= FORM_CAP or not words or named or form.lstrip("-") in taken or _only_pronouns(text):
            continue
        if any(target_mentioned(form, known, hyphen_optional=True) for known in accepted):
            continue
        term = entry.source_term.casefold()
        if any(_places(note, form, term)):
            when = item.get("when")
            text = _bare(note, text, term, taken, answered)
            kept.append(NoteForm(text, _flat(when)[:WHEN_CUT] if isinstance(when, str) else ""))
            accepted.append(text)
    return kept


def notes_to_read(db: Session) -> list[GlossaryEntry]:
    """The flexible entries whose note has not been read as it stands now, the newest first: a note the runner refuses
    in every run then does not stand before the new ones."""
    rows = db.query(GlossaryEntry).filter(GlossaryEntry.kind == KIND_FLEXIBLE, GlossaryEntry.notes != GlossaryEntry.notes_read)
    return [e for e in rows.order_by(GlossaryEntry.id.desc()) if e.notes.strip()]


def save_note_forms(
    db: Session, entry: GlossaryEntry, reply: Reply, names: AbstractSet[str], entries: Iterable[GlossaryEntry]
) -> list[str] | None:
    """Lists what the reply found in place of what an earlier note gave; None, and nothing written, when the reply is
    unusable. The owner's, the judge's and the pipeline's forms stay and count toward the cap."""
    held = db.query(GlossaryForm).filter(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))
    listed = [f.text for f in held.filter(GlossaryForm.origin != NOTE_ORIGIN)]
    forms = kept_forms(entry, reply, listed=listed, names=names, entries=entries)
    if forms is None:
        return None
    db.query(GlossaryForm).filter_by(entry_id=entry.id, origin=NOTE_ORIGIN).delete()
    db.add_all(GlossaryForm(entry_id=entry.id, text=f.text, when_note=f.when, status="listed", origin=NOTE_ORIGIN) for f in forms)
    entry.notes_read = entry.notes
    return [f.text for f in forms]
