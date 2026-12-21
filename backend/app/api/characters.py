"""Characters and speakers routes (spec 2.1, 2.2, 2.7). The session requirement is added where main_app
includes the router.

Every write trims text, drops empty and repeated aliases, checks the character's keys against the others
before it touches anything (so a 409 or 422 changes nothing), and runs the speaker resolve pass in the same
transaction."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.projects import project_ctx
from app.characters import (
    EDITABLE_FIELDS,
    FORBIDDEN_IN_NAME,
    KeyConflict,
    apply_english_name,
    check_keys,
    mark_edited,
    resolve_speakers,
    unassigned_speakers,
)
from app.db.models import Character, GlossaryEntry, Line
from app.importer import ORPHANED
from app.person_names import apply_rename_updates, rename_updates
from app.projects import ProjectContext
from app.qc.address import recheck_address_terms
from app.qc.recheck import recheck_terms
from app.qc.rules import qc_env
from app.translation.speaker_merge import merge_held_speakers

router = APIRouter(prefix="/api/projects/{slug}")

Trimmed = Annotated[str, StringConstraints(strip_whitespace=True)]
Required = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _english_name(value: str) -> str:
    if any(c in FORBIDDEN_IN_NAME for c in value):
        raise ValueError("may not contain [, ], 【, 】 or a line break")  # both names are written into scripts
    return value


def _aliases(values: list[str]) -> list[str]:
    return list(dict.fromkeys(a for a in (v.strip() for v in values) if a))


# One type for the four English name fields: same trim, same forbidden characters.
EnglishName = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_english_name)]
Aliases = Annotated[list[str], AfterValidator(_aliases)]
ENGLISH_NAME_FIELDS = ("name_en", "family_en", "given_en")
NAME_FIELDS = frozenset({"name_jp", "speaker_en", *ENGLISH_NAME_FIELDS})  # changing one ends a draft's naming


class CharacterBody(BaseModel):
    name_jp: Required
    name_en: EnglishName = ""
    family_en: EnglishName = ""
    given_en: EnglishName = ""
    speaker_en: EnglishName = ""
    aliases: Aliases = []
    gender: Trimmed = ""
    notes: Trimmed = ""
    personality_prompt: Trimmed = ""


class CharacterPatch(BaseModel):
    """Any of the editable fields; the ones left out stay as they are."""

    name_jp: Required | None = None
    name_en: EnglishName | None = None
    family_en: EnglishName | None = None
    given_en: EnglishName | None = None
    speaker_en: EnglishName | None = None
    aliases: Aliases | None = None
    gender: Trimmed | None = None
    notes: Trimmed | None = None
    personality_prompt: Trimmed | None = None
    update_rows: list[int] | None = None  # glossary rows to rename with it; never stored on the character

    @model_validator(mode="before")
    @classmethod
    def _no_nulls(cls, data):
        if isinstance(data, dict) and None in data.values():
            raise ValueError("a field cannot be null")
        return data


def _line_counts(db: Session, ids: list[int]) -> dict[int, int]:
    rows = (db.query(Line.character_id, func.count())
            .filter(Line.character_id.in_(ids), Line.status != ORPHANED).group_by(Line.character_id))
    return dict(rows.all())


def _outs(db: Session, characters: list[Character]) -> list[dict]:
    counts = _line_counts(db, [c.id for c in characters])
    return [
        {
            "id": c.id,
            "name_jp": c.name_jp,
            "name_en": c.name_en,
            "family_en": c.family_en,
            "given_en": c.given_en,
            "speaker_en": c.speaker_en,
            "aliases": list(c.aliases),
            "gender": c.gender,
            "notes": c.notes,
            "personality_prompt": c.personality_prompt,
            "vndb_char_id": c.vndb_char_id,
            "user_edited_fields": list(c.user_edited_fields),
            "auto_named": c.auto_named,
            "lines": counts.get(c.id, 0),
        }
        for c in characters
    ]


def _character(db: Session, character_id: int) -> Character:
    if (character := db.get(Character, character_id)) is None:
        raise HTTPException(status_code=404, detail="character not found")
    return character


def _check_keys(db: Session, name_jp: str, aliases: list[str], exclude_id: int | None = None) -> None:
    try:
        check_keys(db, [name_jp, *aliases], exclude_id)
    except KeyConflict as e:
        raise HTTPException(status_code=409, detail=f'"{e.key}" is already held by {e.owner}') from None


@router.get("/characters")
def list_characters(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        return _outs(db, db.query(Character).order_by(Character.id).all())


def add_character(db: Session, body: CharacterBody) -> Character:
    """Add the character in the caller's transaction (a 409 before anything is touched); the caller commits."""
    values = body.model_dump()
    edited = [f for f in EDITABLE_FIELDS if values[f]]  # what the request supplied, not what the server derives
    # An empty name on create is one not given, so a blank part cannot shadow a name_en.
    names = {f: values.pop(f) or None for f in ENGLISH_NAME_FIELDS}
    _check_keys(db, values["name_jp"], values["aliases"])
    character = Character(**values, user_edited_fields=edited)
    apply_english_name(character, **names)
    db.add(character)
    resolve_speakers(db)
    merge_held_speakers(db)  # a Scan's open "new speaker" proposal for a tag this character now holds
    return character


@router.post("/characters", status_code=201)
def create_character(body: CharacterBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        character = add_character(db, body)
        db.commit()
        return _outs(db, [character])[0]


@router.patch("/characters/{character_id}")
def edit_character(character_id: int, body: CharacterPatch, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        character = _character(db, character_id)
        new = body.model_dump(exclude_unset=True)
        update_rows = new.pop("update_rows", None)
        held_before = {t.source for t in qc_env(db).glossary if t.holder == character.id}  # may lose it in this edit
        changed = {f for f, value in new.items() if value != getattr(character, f)}
        if changed & {"name_jp", "aliases"}:
            _check_keys(
                db, new.get("name_jp", character.name_jp), new.get("aliases", character.aliases), character.id
            )
        renamed_terms = apply_rename_updates(  # while the character still carries the names the rows are compared with
            db, character, new.get("family_en", character.family_en), new.get("given_en", character.given_en), update_rows
        ) if update_rows else []
        for field in changed - set(ENGLISH_NAME_FIELDS):
            setattr(character, field, new[field])  # name_jp lands before the name rule reads it
        apply_english_name(character, **{f: new[f] for f in ENGLISH_NAME_FIELDS if f in new})
        if changed & NAME_FIELDS:
            character.auto_named = False  # a name the owner changed is no longer a draft's
        mark_edited(character, changed)
        resolve_speakers(db)
        merge_held_speakers(db)
        db.flush()
        recheck_terms(db, {*renamed_terms, *held_before}, "glossary entry")
        db.commit()
        return _outs(db, [character])[0]


class RenameBody(BaseModel):
    family_en: EnglishName = ""
    given_en: EnglishName = ""


@router.post("/characters/{character_id}/rename-preview")
def rename_preview(character_id: int, body: RenameBody, ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        character = _character(db, character_id)
        return [asdict(u) for u in rename_updates(db, character, body.family_en, body.given_en)]


@router.delete("/characters/{character_id}", status_code=204)
def delete_character(character_id: int, ctx: ProjectContext = Depends(project_ctx)) -> None:
    with ctx.Session() as db:
        character = _character(db, character_id)
        linked = db.scalars(select(GlossaryEntry.source_term).where(GlossaryEntry.character_id == character.id)).all()
        unlinked = {*linked, *(t.source for t in qc_env(db).glossary if t.holder == character.id)}  # by link or by name
        db.execute(update(GlossaryEntry).where(GlossaryEntry.character_id == character.id).values(character_id=None))
        db.delete(character)
        resolve_speakers(db)  # its lines go back to null, and the terms still held are re-checked
        recheck_address_terms(db, "Character deleted", unlinked)  # the terms no longer held
        db.commit()


@router.get("/speakers")
def speakers(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        return [{"speaker": speaker, "lines": n} for speaker, n in unassigned_speakers(db, skip_orphans=True)]
