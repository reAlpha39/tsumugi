"""Glossary routes (spec 2.1, 2.7). The session requirement is added where main_app includes the router.
Text is trimmed; source_term is unique, and the database's constraint is what reports a duplicate."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.characters import Required, Trimmed
from app.api.projects import project_ctx
from app.db.models import GlossaryEntry
from app.glossary_forms import delete_entry_children
from app.projects import ProjectContext
from app.qc.recheck import recheck_terms

router = APIRouter(prefix="/api/projects/{slug}")

Category = Literal["location", "item", "concept", "other"]


class GlossaryBody(BaseModel):
    source_term: Required
    target_term: Required
    category: Category = "other"
    notes: Trimmed = ""


class GlossaryPatch(BaseModel):
    """Any of the fields; the ones left out stay as they are."""

    source_term: Required | None = None
    target_term: Required | None = None
    category: Category | None = None
    notes: Trimmed | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_nulls(cls, data):
        if isinstance(data, dict) and None in data.values():
            raise ValueError("a field cannot be null")
        return data


def _out(entry: GlossaryEntry) -> dict:
    return {
        "id": entry.id,
        "source_term": entry.source_term,
        "target_term": entry.target_term,
        "category": entry.category,
        "notes": entry.notes,
    }


def _entry(db: Session, entry_id: int) -> GlossaryEntry:
    if (entry := db.get(GlossaryEntry, entry_id)) is None:
        raise HTTPException(status_code=404, detail="glossary entry not found")
    return entry


def _flush_unique(db: Session, source_term: str) -> None:
    try:
        db.flush()
    except IntegrityError:  # the session closes unsaved, so nothing changed
        raise HTTPException(status_code=409, detail=f'"{source_term}" is already in the glossary') from None


@router.get("/glossary")
def list_glossary(ctx: ProjectContext = Depends(project_ctx)) -> list[dict]:
    with ctx.Session() as db:
        return [_out(e) for e in db.query(GlossaryEntry).order_by(GlossaryEntry.id)]


@router.post("/glossary", status_code=201)
def create_entry(body: GlossaryBody, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        entry = GlossaryEntry(**body.model_dump())
        db.add(entry)
        _flush_unique(db, entry.source_term)
        recheck_terms(db, [entry.source_term], "glossary entry")
        db.commit()
        return _out(entry)


@router.patch("/glossary/{entry_id}")
def edit_entry(entry_id: int, body: GlossaryPatch, ctx: ProjectContext = Depends(project_ctx)) -> dict:
    with ctx.Session() as db:
        entry = _entry(db, entry_id)
        old_source_term = entry.source_term
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(entry, field, value)
        _flush_unique(db, entry.source_term)
        recheck_terms(db, {old_source_term, entry.source_term}, "glossary entry")
        db.commit()
        return _out(entry)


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
