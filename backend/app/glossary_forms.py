from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import Integer, bindparam, delete, func, select
from sqlalchemy.orm import Session

from app.characters import character_keys
from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, TermNote
from app.glossary_matching import source_mentioned

KIND_FIXED = "fixed"
KIND_FLEXIBLE = "flexible"
KINDS = (KIND_FIXED, KIND_FLEXIBLE)
FORM_CAP = 4
NOTE_ORIGIN = "note"  # a form read out of the entry's own note (app.translation.note_forms): nobody's edit
NOTE_CUT = 300
ENTRY_ACTIONS = ("add", "make_flexible", "suggest", "none")
CHARACTER_NAME_REASON = "a character's name stays fixed"


@dataclass(frozen=True)
class NewForm:
    entry_id: int
    form: str
    reason: str


def parse_new_form(extra: Mapping | None) -> NewForm | None:
    if not isinstance(extra, Mapping):
        return None
    value = extra.get("new_form")
    if not isinstance(value, Mapping):
        return None
    entry_id, form, reason = value.get("entry"), value.get("form"), value.get("reason")
    if isinstance(entry_id, bool) or not isinstance(entry_id, int) or not -(2**63) <= entry_id < 2**63 or not isinstance(form, str) or not isinstance(reason, str):
        return None
    return NewForm(entry_id, form, reason)


def check_new_form(db: Session, line: Line, new: NewForm, text: str) -> str | None:
    entry = db.get(GlossaryEntry, new.entry_id)
    if entry is None:
        return f"entry {new.entry_id} does not exist"
    if entry.kind != KIND_FLEXIBLE:
        return f"entry {new.entry_id} is fixed"
    if not new.form.strip():
        return "the form is empty"
    if new.form.casefold() in {form.casefold() for form in forms_of(db, entry)}:
        return None
    if new.form.casefold() not in text.casefold():
        return "the form is not in the rewrite"
    if not new.reason.strip():
        return "no reason given"
    if note_for(db, entry.id, line.id) is None:
        return "no Draft note on this line backs it"
    if form_count(db, entry) >= FORM_CAP:
        return f"entry {new.entry_id} already has {FORM_CAP} forms"
    return None


def add_pending_form(db: Session, line: Line, new: NewForm, origin: str) -> GlossaryForm | None:
    entry = db.get(GlossaryEntry, new.entry_id)
    if entry is None or new.form.casefold() in {form.casefold() for form in forms_of(db, entry)}:
        return None
    form = GlossaryForm(entry_id=new.entry_id, text=new.form.strip(), status="pending", origin=origin,
                        line_id=line.id, draft_note=note_for(db, new.entry_id, line.id) or "", reason=new.reason.strip())
    db.add(form)
    return form


@dataclass(frozen=True)
class JudgeWrite:
    ok: bool
    reason: str  # empty when ok
    wrote: str = field(default="", compare=False)  # status of the GlossaryForm row this call added, "" when none


def _is_character_key(db: Session, term: str) -> bool:
    return any(term in character_keys(character) for character in db.scalars(select(Character)))


def _judge_row(line: Line, entry_id: int, status: str, text: str, when_note: str, reason: str) -> GlossaryForm:
    return GlossaryForm(entry_id=entry_id, text=text, when_note=when_note, status=status, origin="judge",
                        line_id=line.id, reason=reason.strip())


def _refuse_and_flag(db: Session, line: Line, entry_id: int, text: str, reason: str) -> JudgeWrite:
    """One flag per entry, form and reason: a refusal the owner has not dismissed yet is not flagged again."""
    flagged = db.scalars(select(GlossaryForm.text).where(
        GlossaryForm.entry_id == entry_id, GlossaryForm.status == "flagged", GlossaryForm.reason == reason)).all()
    if text.casefold() in {t.casefold() for t in flagged}:
        return JudgeWrite(False, reason)
    db.add(_judge_row(line, entry_id, "flagged", text, "", reason))
    return JudgeWrite(False, reason, "flagged")


def judge_write(db: Session, line: Line, entry_id: int, action: str, form: str, when_note: str, reason: str) -> JudgeWrite:
    """Apply the one entry write a judge verdict asks for; a refusal says why and writes at most a flag."""
    entry = db.get(GlossaryEntry, entry_id)
    if entry is None:
        return JudgeWrite(False, f"entry {entry_id} does not exist")
    if action == "none":
        return JudgeWrite(True, "")
    if action not in ENTRY_ACTIONS:
        return JudgeWrite(False, f"unknown action {action}")
    text = form.strip()
    if not text:
        return JudgeWrite(False, "the form is empty")
    if action == "suggest":
        known = {*(t.casefold() for t in forms_of(db, entry)), *(t.casefold() for t in entry_hints(db, entry))}
        if text.casefold() not in known:
            db.add(_judge_row(line, entry_id, "suggested", text, "", reason))
            return JudgeWrite(True, "", "suggested")
        return JudgeWrite(True, "")
    if action == "add" and entry.kind != KIND_FLEXIBLE:
        return JudgeWrite(False, f"entry {entry_id} is fixed")
    if action == "make_flexible" and entry.kind != KIND_FLEXIBLE and _is_character_key(db, entry.source_term):
        return _refuse_and_flag(db, line, entry_id, text, CHARACTER_NAME_REASON)
    if text.casefold() in {t.casefold() for t in forms_of(db, entry)}:
        return JudgeWrite(True, "")
    if form_count(db, entry) >= FORM_CAP:
        return _refuse_and_flag(db, line, entry_id, text, f"entry already has {FORM_CAP} forms")
    entry.kind = KIND_FLEXIBLE
    db.add(_judge_row(line, entry_id, "listed", text, when_note.strip(), reason))
    return JudgeWrite(True, "", "listed")


def entry_hints(db: Session, entry: GlossaryEntry) -> tuple[str, ...]:
    return tuple(db.scalars(
        select(GlossaryForm.text)
        .where(GlossaryForm.entry_id == entry.id, GlossaryForm.status == "suggested")
        .order_by(GlossaryForm.id)
    ).all())


def parse_term_notes(extra: Mapping | None) -> dict[int, str]:
    if not isinstance(extra, Mapping) or not isinstance(extra.get("term_notes"), Mapping):
        return {}
    result = {}
    for key, note in extra["term_notes"].items():
        try:
            entry_id = int(key)
        except (TypeError, ValueError):
            continue
        if isinstance(note, str) and -(2**63) <= entry_id < 2**63:
            result[entry_id] = note
    return result


def forms_of(db: Session, entry: GlossaryEntry) -> tuple[str, ...]:
    if entry.kind == KIND_FIXED:
        return (entry.target_term,)
    forms = db.scalars(
        select(GlossaryForm.text)
        .where(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))
        .order_by(GlossaryForm.id)
    ).all()
    return (entry.target_term, *forms)


def _name_keys(db: Session) -> set[str]:
    """Character keys and the parts of each name: Japanese often leaves out a name the English needs."""
    return {key for character in db.scalars(select(Character))
            for key in (*character_keys(character), *character.name_jp.split())}


def guarded_entries(db: Session, source_plain: str | None = None) -> list[GlossaryEntry]:
    """The entries whose English the fluency guard protects on a line with this plain source.

    An entry counts when the source mentions it by the rule prompts and QC use, or when it is a character name.
    Without a source (none given, or it no longer parses) every entry counts.
    """
    entries = [e for e in db.scalars(select(GlossaryEntry).order_by(GlossaryEntry.id)).all() if e.target_term]
    if source_plain is None:
        return entries
    names = _name_keys(db)
    sources = [e.source_term for e in entries]
    return [e for e in entries
            if e.source_term in names or source_mentioned(source_plain, e.source_term, e.source_exclusions, sources)]


def guard_terms(db: Session, source_plain: str | None = None) -> tuple[list[str], list[tuple[str, ...]]]:
    """Return fixed targets and flexible form groups for the fluency guard on a line with this plain source."""
    fixed: list[str] = []
    flexible: list[tuple[str, ...]] = []
    for entry in guarded_entries(db, source_plain):
        if entry.kind == KIND_FLEXIBLE:
            flexible.append(forms_of(db, entry))
        else:
            fixed.append(entry.target_term)
    return fixed, flexible


def form_count(db: Session, entry: GlossaryEntry) -> int:
    count = db.scalar(
        select(func.count())
        .where(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))
    )
    return 1 + (count or 0)


def add_owner_form(db: Session, entry: GlossaryEntry, text: str, when_note: str = "") -> GlossaryForm:
    form = GlossaryForm(entry_id=entry.id, text=text, when_note=when_note, status="listed", origin="owner")
    db.add(form)
    return form


def keep_form(form: GlossaryForm, when_note: str) -> None:
    if form.status != "pending":
        raise ValueError("form is not pending")
    form.when_note = when_note
    form.status = "listed"


def remove_form(db: Session, form: GlossaryForm) -> None:
    db.delete(form)


def delete_entry_children(db: Session, entry_id: int) -> None:
    db.execute(delete(GlossaryForm).where(GlossaryForm.entry_id == entry_id))
    db.execute(delete(TermNote).where(TermNote.entry_id == entry_id))


def write_term_notes(db: Session, line_id: int, notes: Mapping[int, str]) -> None:
    db.execute(delete(TermNote).where(TermNote.line_id == line_id))
    entry_ids = set(notes)
    if entry_ids:
        existing = set(db.scalars(select(GlossaryEntry.id).where(GlossaryEntry.id.in_(entry_ids))).all())
        db.add_all(
            TermNote(entry_id=entry_id, line_id=line_id, note=note.strip()[:NOTE_CUT])
            for entry_id, note in notes.items()
            if entry_id in existing and note.strip()
        )


def drop_term_notes(db: Session, line_ids: Iterable[int]) -> None:
    ids = tuple(line_ids)
    if ids:
        param = bindparam("line_ids", ids, type_=Integer, expanding=True, literal_execute=True)
        db.execute(delete(TermNote).where(TermNote.line_id.in_(param)))


def note_for(db: Session, entry_id: int, line_id: int) -> str | None:
    return db.scalar(
        select(TermNote.note).where(TermNote.entry_id == entry_id, TermNote.line_id == line_id)
    )


def notes_for_lines(db: Session, line_ids: Iterable[int]) -> dict[int, list[tuple[int, str]]]:
    ids = tuple(line_ids)
    if not ids:
        return {}
    param = bindparam("line_ids", ids, type_=Integer, expanding=True, literal_execute=True)
    rows = db.execute(
        select(TermNote.line_id, TermNote.entry_id, TermNote.note)
        .where(TermNote.line_id.in_(param))
        .order_by(TermNote.line_id, TermNote.entry_id)
    ).all()
    result: dict[int, list[tuple[int, str]]] = {}
    for line_id, entry_id, note in rows:
        result.setdefault(line_id, []).append((entry_id, note))
    return result
