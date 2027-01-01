"""Glossary routes (spec 2.1, 2.7). The session requirement is added where main_app includes the router.
Text is trimmed; source_term is unique, and the database's constraint is what reports a duplicate."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.characters import CharacterBody, Required, Trimmed, add_character, _outs as character_outs
from app.api.projects import project_ctx
from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, TermNote
from app.glossary_forms import FORM_CAP, NOTE_ORIGIN, add_owner_form, delete_entry_children, form_count, keep_form, remove_form
from app.person_names import expected_english, is_group, name_kind, name_part, owners_of
from app.projects import ProjectContext
from app.qc.recheck import recheck_terms

router = APIRouter(prefix="/api/projects/{slug}")

Category = Literal["location", "item", "concept", "other", "person"]
Kind = Literal["fixed", "flexible"]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class GlossaryBody(BaseModel):
    source_term: Required
    target_term: Required
    category: Category = "other"
    notes: Trimmed = ""
    kind: Kind = "fixed"
    source_exclusions: list[NonEmpty] = Field(default_factory=list)
    character_id: int | None = None


class GlossaryPatch(BaseModel):
    """Any of the fields; the ones left out stay as they are."""

    source_term: Required | None = None
    target_term: Required | None = None
    category: Category | None = None
    notes: Trimmed | None = None
    kind: Kind | None = None
    source_exclusions: list[NonEmpty] | None = None
    character_id: int | None = None  # null unlinks the row from its character

    @model_validator(mode="before")
    @classmethod
    def _no_nulls(cls, data):
        if isinstance(data, dict) and any(v is None for k, v in data.items() if k != "character_id"):
            raise ValueError("a field cannot be null")
        return data


def _person_out(entry: GlossaryEntry, characters: list[Character]) -> dict:
    if entry.category != "person":
        return {"owner_ids": [], "name_kind": None, "name_part": None, "mismatch": False}
    found = owners_of(entry, characters)
    owner = found[0] if len(found) == 1 else None
    part = name_part(owner, entry.source_term) if owner else None
    expected = expected_english(owner, entry.source_term) if part else None
    return {"owner_ids": [c.id for c in found], "name_kind": name_kind(entry, characters), "name_part": part,
            "mismatch": expected is not None and expected != entry.target_term.strip()}


def _out(entry: GlossaryEntry, characters: list[Character]) -> dict:
    return {
        **_person_out(entry, characters),
        "character_id": entry.character_id,
        "id": entry.id,
        "source_term": entry.source_term,
        "target_term": entry.target_term,
        "category": entry.category,
        "notes": entry.notes,
        "kind": entry.kind,
        "source_exclusions": entry.source_exclusions,
        "forms": [_form_out(form) for form in _forms(entry)],
        "note_count": entry._note_count if hasattr(entry, "_note_count") else 0,
    }


def _form_out(form: GlossaryForm) -> dict:
    return {"id": form.id, "text": form.text, "when_note": form.when_note, "status": form.status,
            "origin": form.origin, "line_id": form.line_id, "reason": form.reason, "draft_note": form.draft_note,
            "created_at": form.created_at.isoformat()}


def _forms(entry: GlossaryEntry) -> list[GlossaryForm]:
    return list(getattr(entry, "_forms", ()))


def _populate(db: Session, entries: list[GlossaryEntry]) -> list[dict]:
    if not entries:
        return []
    ids = [entry.id for entry in entries]
    # Flagged rows belong to the Flagged tab (GET /glossary/flags), not to the entry's forms.
    forms = db.scalars(select(GlossaryForm).where(GlossaryForm.entry_id.in_(ids), GlossaryForm.status != "flagged").order_by(GlossaryForm.id)).all()
    counts = dict(db.execute(select(TermNote.entry_id, func.count()).where(TermNote.entry_id.in_(ids)).group_by(TermNote.entry_id)).all())
    grouped: dict[int, list[GlossaryForm]] = {}
    for form in forms:
        grouped.setdefault(form.entry_id, []).append(form)
    characters = list(db.scalars(select(Character).order_by(Character.id)))
    for entry in entries:
        entry._forms = grouped.get(entry.id, [])
        entry._note_count = counts.get(entry.id, 0)
    return [_out(entry, characters) for entry in entries]


class FormBody(BaseModel):
    text: NonEmpty
    when_note: Trimmed = ""


class WhenBody(BaseModel):
    when_note: Trimmed = ""


def _entry(db: Session, entry_id: int) -> GlossaryEntry:
    if (entry := db.get(GlossaryEntry, entry_id)) is None:
        raise HTTPException(status_code=404, detail="glossary entry not found")
    return entry


def _form(db: Session, form_id: int) -> GlossaryForm:
    if (form := db.get(GlossaryForm, form_id)) is None:
        raise HTTPException(status_code=404, detail="glossary form not found")
    return form


def _flush_unique(db: Session, source_term: str) -> None:
    try:
        db.flush()
    except IntegrityError:  # the session closes unsaved, so nothing changed
        raise HTTPException(status_code=409, detail=f'"{source_term}" is already in the glossary') from None


def _owner(db: Session, category: str, character_id: int | None) -> int | None:
    """The character a row may belong to: only a person row has one, it must exist and it is not a group speaker."""
    if character_id is None:
        return None
    if category != "person":
        raise HTTPException(status_code=422, detail="Only a person can belong to a character.")
    if (character := db.get(Character, character_id)) is None:
        raise HTTPException(status_code=404, detail="character not found")
    if is_group(character, list(db.scalars(select(Character)))):
        raise HTTPException(status_code=422, detail="A group speaker cannot own a name.")
    return character.id


def _exclusions(source: str, phrases: list[str]) -> list[str]:
    if any(source not in phrase or len(phrase) <= len(source) for phrase in phrases):
        raise HTTPException(status_code=422, detail="Each exclusion must be a longer phrase containing the Japanese term.")
    return list(dict.fromkeys(phrases))


@router.get("/glossary")
def list_glossary(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        return _populate(db, db.scalars(select(GlossaryEntry).order_by(GlossaryEntry.id)).all())


@router.post("/glossary", status_code=201)
def create_entry(body: GlossaryBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        values = body.model_dump()
        values["character_id"] = _owner(db, body.category, body.character_id)
        entry = GlossaryEntry(**values)
        entry.source_exclusions = _exclusions(entry.source_term, entry.source_exclusions)
        db.add(entry)
        _flush_unique(db, entry.source_term)
        recheck_terms(db, [entry.source_term], "glossary entry")
        db.commit()
        return _populate(db, [entry])[0]


@router.patch("/glossary/{entry_id}")
def edit_entry(entry_id: int, body: GlossaryPatch, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        entry = _entry(db, entry_id)
        old_source_term = entry.source_term
        exclusions = _exclusions(body.source_term or entry.source_term,
                                 body.source_exclusions if body.source_exclusions is not None else entry.source_exclusions)
        changes = body.model_dump(exclude_unset=True)
        category = changes.get("category", entry.category)
        if "character_id" in changes:
            changes["character_id"] = _owner(db, category, changes["character_id"])
        elif category != "person":  # a row that stops being a person leaves its character
            changes["character_id"] = None
        was_person, linked = entry.category == "person", entry.character_id
        for field, value in changes.items():
            setattr(entry, field, value)
        if entry.character_id != linked or (was_person and entry.category != "person"):
            entry.link_settled = True  # the owner's word on whose name it is: call_owner leaves the row alone
        entry.source_exclusions = exclusions
        _flush_unique(db, entry.source_term)
        if not entry.notes.strip():  # no Reference run reads an empty note, so its wordings go now
            db.query(GlossaryForm).filter_by(entry_id=entry.id, origin=NOTE_ORIGIN).delete()
            entry.notes_read = ""
        if changes.keys() - {"character_id"} or category == "person":  # the link alone changes no English, but a person row's holder decides "you"
            cause = "Glossary kind" if "kind" in body.model_fields_set else "glossary entry"
            recheck_terms(db, {old_source_term, entry.source_term}, cause)
        db.commit()
        return _populate(db, [entry])[0]


@router.post("/glossary/{entry_id}/character", status_code=201)
def create_entry_character(entry_id: int, body: CharacterBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    """A new character for this row: the character and the link are one commit."""
    with ctx.Session() as db:
        entry = _entry(db, entry_id)
        character = add_character(db, body)
        db.flush()
        if is_group(character, list(db.scalars(select(Character)))):
            raise HTTPException(status_code=422, detail="A group speaker cannot own a name.")  # the session closes unsaved
        entry.category, entry.character_id = "person", character.id
        recheck_terms(db, {entry.source_term}, "glossary entry")
        db.commit()
        return {"character": character_outs(db, [character])[0], "entry": _populate(db, [entry])[0]}


@router.delete("/glossary/{entry_id}", status_code=204)
def delete_entry(entry_id: int, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with ctx.Session() as db:
        entry = _entry(db, entry_id)
        source_term = entry.source_term
        delete_entry_children(db, entry.id)
        db.delete(entry)
        db.flush()
        recheck_terms(db, [source_term], "glossary entry")
        db.commit()


@router.post("/glossary/{entry_id}/forms", status_code=201)
def create_form(entry_id: int, body: FormBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        entry = _entry(db, entry_id)
        if entry.kind != "flexible":
            raise HTTPException(status_code=409, detail="entry is fixed")
        if form_count(db, entry) >= FORM_CAP:
            raise HTTPException(status_code=409, detail=f"entry already has {FORM_CAP} forms")
        forms = db.scalars(select(GlossaryForm.text).where(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))).all()
        if body.text.casefold() == entry.target_term.casefold() or body.text.casefold() in {text.casefold() for text in forms}:
            raise HTTPException(status_code=409, detail="form already exists")
        form = add_owner_form(db, entry, body.text, body.when_note)
        recheck_terms(db, [entry.source_term], "Glossary form")
        db.commit()
        return _form_out(form)


@router.get("/glossary/pending-forms")
def list_pending_forms(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        rows = db.execute(select(GlossaryForm, GlossaryEntry).join(GlossaryEntry).where(GlossaryForm.status == "pending").order_by(GlossaryForm.created_at, GlossaryForm.id)).all()
        result = []
        for form, entry in rows:
            result.append({**_form_out(form), "entry_id": entry.id, "source_term": entry.source_term, "main_form": entry.target_term})
        return result


@router.get("/glossary/flags")
def list_entry_flags(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        rows = db.execute(select(GlossaryForm, GlossaryEntry).join(GlossaryEntry).where(GlossaryForm.status == "flagged").order_by(GlossaryForm.created_at, GlossaryForm.id)).all()
        return [
            {"id": form.id, "entry_id": entry.id, "source_term": entry.source_term, "main_form": entry.target_term,
             "text": form.text, "reason": form.reason, "line_id": form.line_id, "created_at": form.created_at.isoformat()}
            for form, entry in rows
        ]


@router.post("/glossary/forms/{form_id}/keep")
def keep_glossary_form(form_id: int, body: WhenBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        form = _form(db, form_id)
        try:
            keep_form(form, body.when_note)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        entry = _entry(db, form.entry_id)
        recheck_terms(db, [entry.source_term], "Glossary form")
        db.commit()
        return _form_out(form)


@router.patch("/glossary/forms/{form_id}")
def edit_glossary_form(form_id: int, body: WhenBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        form = _form(db, form_id)
        form.when_note = body.when_note
        if form.origin == NOTE_ORIGIN:  # the owner's from here on: a later read of the note leaves it alone
            form.origin = "owner"
        entry = _entry(db, form.entry_id)
        recheck_terms(db, [entry.source_term], "Glossary form")
        db.commit()
        return _form_out(form)


@router.delete("/glossary/forms/{form_id}", status_code=204)
def delete_glossary_form(form_id: int, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with ctx.Session() as db:
        form = _form(db, form_id)
        entry = _entry(db, form.entry_id)
        remove_form(db, form)
        recheck_terms(db, [entry.source_term], "Glossary form")
        db.commit()


@router.get("/glossary/{entry_id}/notes")
def list_term_notes(entry_id: int, ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        _entry(db, entry_id)
        rows = db.execute(select(TermNote, Line).join(Line, Line.id == TermNote.line_id).where(TermNote.entry_id == entry_id).order_by(TermNote.created_at.desc(), TermNote.id.desc())).all()
        return [{"line_id": note.line_id, "note": note.note, "created_at": note.created_at} for note, _line in rows]
