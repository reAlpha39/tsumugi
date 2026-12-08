"""The Fluency guard protects an entry's English only on lines whose Japanese mentions the entry (names excepted)."""
from types import SimpleNamespace

from app.db.models import Character, GlossaryEntry, GlossaryForm, Job, Line, TermNote
from app.glossary_forms import guard_terms
from app.qc.rules import apply_qc
from app.translation import pipeline
from app.translation.fluency import apply_fluency
from app.translation.runners import Reply, RunnerResult
from tests.fixtures import SAMPLE_CONFIG


def _entries(db, *entries):
    db.add_all(entries)
    db.flush()
    return entries


def test_an_entry_the_japanese_does_not_mention_is_not_protected(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="縁", target_term="bond"))
        assert guard_terms(db, "二人の絆") == ([], [])


def test_an_entry_the_japanese_mentions_is_protected(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="縁", target_term="bond"))
        assert guard_terms(db, "人の縁を辿る") == (["bond"], [])


def test_an_occurrence_inside_an_exclusion_does_not_count(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="縁", target_term="bond", source_exclusions=["縁側"]))
        assert guard_terms(db, "縁側に座る") == ([], [])


def test_an_occurrence_inside_a_longer_entry_does_not_count(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="円", target_term="circle"),
                 GlossaryEntry(source_term="５円玉", target_term="5-yen coin"))
        assert guard_terms(db, "５円玉を投げる") == (["5-yen coin"], [])


def test_a_character_name_stays_protected_without_its_japanese(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.add(Character(name_jp="常坂 一登", aliases=["いっくん"]))
        _entries(db, GlossaryEntry(source_term="一登", target_term="Ichito"),
                 GlossaryEntry(source_term="いっくん", target_term="Ikkun"),
                 GlossaryEntry(source_term="縁", target_term="bond"))
        assert guard_terms(db, "行こう") == (["Ichito", "Ikkun"], [])


def test_flexible_groups_follow_the_japanese_too(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        jiji, en = _entries(db, GlossaryEntry(source_term="ジジイ", target_term="Gramps", kind="flexible"),
                            GlossaryEntry(source_term="エン", target_term="En", kind="flexible"))
        db.add_all([GlossaryForm(entry_id=jiji.id, text="old man", status="listed", origin="owner"),
                    GlossaryForm(entry_id=en.id, text="circle", status="listed", origin="owner")])
        db.flush()
        assert guard_terms(db, "ジジイめ") == ([], [("Gramps", "old man")])


def test_a_shared_form_stays_protected_when_one_owner_entry_is_mentioned(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="カガミ", target_term="Kagami"),
                 GlossaryEntry(source_term="香々見", target_term="Kagami"))
        assert guard_terms(db, "香々見さん") == (["Kagami"], [])


def test_without_a_source_every_entry_is_protected(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        _entries(db, GlossaryEntry(source_term="縁", target_term="bond"))
        assert guard_terms(db) == (["bond"], [])
        assert guard_terms(db, None) == (["bond"], [])


def _run(db):
    job = Job(stage="fluency")
    db.add(job)
    db.flush()
    return job, SimpleNamespace(job_id=job.id, runner=SimpleNamespace(author="polisher"), standalone_honorifics=True)


def test_save_fluency_lets_a_rewrite_drop_english_the_japanese_does_not_back(ctx_with_lines, monkeypatch):
    ctx, rows = ctx_with_lines
    monkeypatch.setattr(pipeline, "_record_outcome", lambda *args: None)
    with ctx.Session() as db:
        db.add(GlossaryEntry(source_term="縁", target_term="bond"))
        job, run = _run(db)
        free, held = (db.get(Line, rows[i].id) for i in (1, 2))
        free.source_raw, held.source_raw = "二人の絆", "二人の縁"
        for line in (free, held):
            line.status, line.translation = "drafted", "the bond between them"
            apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        replies = {line.id: Reply("the ties between them", "Edit", {"action": "rewrite"}) for line in (free, held)}
        pipeline._save_fluency(db, run, job, [free, held], SAMPLE_CONFIG, [RunnerResult(replies, None, None, None, "t")])
        assert free.translation == "the ties between them"
        assert held.translation == "the bond between them"
        assert "bond" in held.flags[-1]["note"]


def test_a_proposed_form_rebuild_only_holds_entries_the_japanese_mentions(ctx_with_lines):
    ctx, rows = ctx_with_lines
    with ctx.Session() as db:
        en, jiji = _entries(db, GlossaryEntry(source_term="エン", target_term="En", kind="flexible"),
                            GlossaryEntry(source_term="ジジイ", target_term="Gramps", kind="flexible"))
        line = db.get(Line, rows[1].id)
        line.source_raw = "エンを繋ぐ"
        line.status, line.translation = "drafted", "Gramps said En"
        db.add(TermNote(entry_id=en.id, line_id=line.id, note="backed"))
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        targets, groups = guard_terms(db, "エンを繋ぐ")
        reply = Reply("He said Bond", "Edit",
                      {"action": "rewrite", "new_form": {"entry": en.id, "form": "Bond", "reason": "backed"}})
        result = apply_fluency(db, line, reply, selected=line.translation, author="polisher", job_id=None,
                               config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=targets,
                               form_groups=groups, standalone_honorifics=True)
        assert result.action == "rewrote", result.note
        assert line.translation == "He said Bond"


def test_the_guard_reads_the_source_as_qc_does_with_macros_off_outside_hibiki(ctx_with_lines):
    from app.engines.kirikiri.ks_parser import ParserConfig
    from app.engines.kirikiri.tags import effective_config
    from app.qc.rules import glossary_source
    from app.translation.fluency import guard_source
    ctx, rows = ctx_with_lines
    config = ParserConfig(semantic_macros={"一人称": "first_person"})
    with ctx.Session() as db:
        line = db.get(Line, rows[1].id)
        line.source_raw = "[一人称]との縁"
        expected = glossary_source(line.source_raw, effective_config(config, engine="kirikiri", line_type=line.line_type))
        assert expected is not None and "縁" in expected
        assert guard_source(db, line, config) == expected


def test_a_proposed_form_keeps_its_entry_when_only_a_neighbour_holds_the_japanese(ctx_with_lines):
    ctx, rows = ctx_with_lines
    with ctx.Session() as db:
        (entry,) = _entries(db, GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible"))
        line = db.get(Line, rows[1].id)
        line.source_raw = "ここにいる"
        line.status, line.translation = "drafted", "Atashi-chan-sama is here"
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note="boasting"))
        apply_qc(line, SAMPLE_CONFIG)
        db.commit()
        targets, groups = guard_terms(db, "ここにいる")
        reply = Reply("the great me is here", "Boast",
                      {"action": "rewrite", "new_form": {"entry": entry.id, "form": "the great me", "reason": "a boast"}})
        result = apply_fluency(db, line, reply, selected=line.translation, author="polisher", job_id=None,
                               config=SAMPLE_CONFIG, include_accepted=False, glossary_targets=targets,
                               form_groups=groups, standalone_honorifics=True)
        assert result.action == "rewrote", result.note
