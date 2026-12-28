"""The characters and the glossary in the start of a Route review session."""
import pytest

from app.characters import resolve_speakers
from app.db.models import GlossaryEntry, GlossaryForm
from app.importer import ORPHANED
from app.translation.route_start import characters_text, glossary_text
from tests.prepare_helpers import add_character, add_speaker_lines


def add_entry(db, source, target, *, notes="", kind="fixed", forms=()):
    entry = GlossaryEntry(source_term=source, target_term=target, notes=notes, kind=kind)
    db.add(entry)
    db.flush()
    for text, when, status in forms:
        db.add(GlossaryForm(entry_id=entry.id, text=text, when_note=when, status=status, origin="owner"))
    db.flush()


def test_characters_have_a_line_in_the_route_or_twenty_in_the_game(db):
    add_character(db, "愛乃亜", name_en="Shirakawa Menoa", gender="female", notes="Club leader.")
    add_character(db, "蒼", name_en="Ao")
    add_character(db, "杉並")
    add_character(db, "音夢", name_en="Nemu")
    add_speaker_lines(db, "愛乃亜", 20)
    add_speaker_lines(db, "蒼", 19)
    add_speaker_lines(db, "杉並", 25)
    read = add_speaker_lines(db, "音夢", 2)
    add_speaker_lines(db, "通行人", 30)  # no character: nothing to say about it
    resolve_speakers(db)
    assert characters_text(db, frozenset({read[1].id}), guard=False) == (
        "- 杉並: ?\n- 愛乃亜: Shirakawa Menoa, female\n- 音夢: Nemu"
    )


def test_a_character_is_listed_by_the_tag_the_script_uses(db):
    add_character(db, "白河 愛乃亜", name_en="Shirakawa Menoa", aliases=["愛乃亜"])
    add_speaker_lines(db, "愛乃亜", 12)
    add_speaker_lines(db, "　愛乃亜 ", 8)
    resolve_speakers(db)
    assert characters_text(db, frozenset(), guard=False) == "- 愛乃亜 (白河 愛乃亜): Shirakawa Menoa"


def test_orphaned_lines_do_not_count(db):
    add_character(db, "蒼", name_en="Ao")
    lines = add_speaker_lines(db, "蒼", 20)
    lines[0].status = ORPHANED
    resolve_speakers(db)
    assert characters_text(db, frozenset({lines[0].id}), guard=False) == "(none)"
    assert characters_text(db, frozenset({lines[1].id}), guard=False) == "- 蒼: Ao"


def test_forty_thousand_line_ids_are_no_problem(db):
    add_character(db, "蒼", name_en="Ao")
    add_speaker_lines(db, "蒼", 1)
    resolve_speakers(db)
    assert characters_text(db, frozenset(range(1, 40_001)), guard=False) == "- 蒼: Ao"


@pytest.mark.parametrize(
    "names",
    [{"name_en": "Dick"}, {"aliases": ["淫魔"]}, {"speaker_en": "Dick"}, {"given_en": "Dick"}, {"family_en": "Cock"}],
)
def test_with_the_guard_a_character_with_a_sexual_name_is_left_out(db, names):
    add_character(db, "蒼", **{"name_en": "Ao", **names})
    add_character(db, "杉並", name_en="Suginami")
    ids = frozenset(line.id for tag in ("蒼", "杉並") for line in add_speaker_lines(db, tag, 1))
    resolve_speakers(db)
    assert characters_text(db, ids, guard=True) == "- 杉並: Suginami"
    assert "- 蒼: " in characters_text(db, ids, guard=False)


def test_glossary_entries_carry_note_forms_and_the_flexible_mark(db):
    add_entry(db, "桜公園", "Sakura Park")
    add_entry(db, "風見学園", "Kazami Academy", notes="the school")
    add_entry(
        db, "先輩", "senpai", notes="as an address", kind="flexible",
        forms=[("upperclassman", "said about someone", "listed"), ("senior", "", "listed"), ("elder", "", "pending")],
    )
    assert glossary_text(db, guard=False) == (
        "- 桜公園: Sakura Park\n- 風見学園: Kazami Academy (the school)\n"
        "- 先輩: senpai (when: as an address) | upperclassman (when: said about someone) | senior [flexible]"
    )


def test_a_fixed_entry_shows_no_form_left_from_when_it_was_flexible(db):
    add_entry(db, "先輩", "senpai", forms=[("senior", "", "listed")])
    assert glossary_text(db, guard=False) == "- 先輩: senpai"


def test_a_line_break_in_a_note_starts_no_second_entry(db):
    add_entry(db, "桜", "Sakura", notes="a tree\n- 梅: plum")
    assert glossary_text(db, guard=False) == "- 桜: Sakura (a tree - 梅: plum)"


def test_an_empty_glossary_says_so(db):
    assert glossary_text(db, guard=True) == "(none)"


@pytest.mark.parametrize(
    "entry",
    [
        dict(source="淫紋", target="crest"),
        dict(source="紋章", target="sex crest"),
        dict(source="紋章", target="crest", notes="seen when she is naked"),
        dict(source="紋章", target="crest", kind="flexible", forms=[("sex mark", "", "listed")]),
        dict(source="紋章", target="crest", kind="flexible", forms=[("mark", "when naked", "listed")]),
    ],
)
def test_with_the_guard_a_sexual_glossary_entry_is_left_out(db, entry):
    add_entry(db, **entry)
    add_entry(db, "桜公園", "Sakura Park")
    assert glossary_text(db, guard=True) == "- 桜公園: Sakura Park"
    assert glossary_text(db, guard=False).startswith(f"- {entry['source']}: ")
