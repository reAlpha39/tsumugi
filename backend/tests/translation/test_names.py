from app.db.models import Character, GlossaryEntry, GlossaryForm
from app.translation.chunker import ChunkContext, ContextLine
from app.translation.names import EMPTY, _glossary_line, characters_block, glossary_block, plain_source


def _line(source: str, character_id: int | None = None) -> ContextLine:
    return ContextLine(0, None, source, None, character_id)


def _context(lines=(), history=(), preview=()) -> ChunkContext:
    return ChunkContext(history=list(history), lines=list(lines), preview=list(preview))


def _character(db, name_jp: str, **fields) -> Character:
    character = Character(name_jp=name_jp, **fields)
    db.add(character)
    db.flush()
    return character


def _names(block: str) -> list[str]:
    return [line.split(" ")[1] for line in block.splitlines()]


def test_plain_source_removes_ruby_hints_and_placeholders():
    assert plain_source("[[T0]]杉《すぎ》並《なみ》と向《　むこう　》島《　じま》") == "杉並と向島"


def test_speakers_come_first_then_history_then_mentions_and_the_cap_holds(db):
    people = [_character(db, f"人{i:02d}") for i in range(30)]
    ids = [p.id for p in people]
    context = _context(
        lines=[
            _line("a", ids[2]),
            _line("b", ids[7]),
            _line("c", ids[9]),
            _line("".join(p.name_jp for p in people), ids[7]),  # names everyone
        ],
        history=[_line("d", ids[20]), _line("e", ids[1]), _line("f", ids[20])],
    )

    block = characters_block(db, context)

    speakers = [7, 2, 9]  # most lines first, a tie in the order of appearance
    history = [20, 1]
    mentioned = [i for i in range(30) if i not in speakers + history]  # by id
    expected = [f"人{i:02d}" for i in speakers + history + mentioned[:20]]
    assert len(block.splitlines()) == 25
    assert _names(block) == expected


def test_a_character_named_in_ruby_split_text_is_included(db):
    _character(db, "杉並", name_en="Suginami")
    block = characters_block(db, _context(lines=[_line("杉《すぎ》並が笑った")]))
    assert block == "- 杉並 → Suginami"


def test_an_alias_counts_as_a_key(db):
    _character(db, "杉並", name_en="Suginami", aliases=["委員長"])
    assert characters_block(db, _context(lines=[_line("委員長が笑った")])) == "- 杉並 → Suginami"


def test_a_one_character_key_is_not_a_mention(db):
    rin = _character(db, "凛", name_en="Rin")
    narration = _context(lines=[_line("凛が笑った")])
    assert characters_block(db, narration) == EMPTY
    assert characters_block(db, _context(lines=[_line("笑った", rin.id)])) == "- 凛 → Rin"  # speaking is enough


def test_character_line_format(db):
    suginami = {"name_en": "Suginami", "gender": "male", "notes": "Class president", "personality_prompt": "blunt"}
    _character(db, "杉並", **suginami)
    assert characters_block(db, _context(lines=[_line("杉並")])) == (
        "- 杉並 → Suginami (male): Class president. Speaks like: blunt."
    )


def test_a_bare_character_and_the_parts_that_are_left_out(db):
    bare = _character(db, "凛")
    _character(db, "凛々", name_en="Ririn", personality_prompt="shy")
    _character(db, "凛子", gender="female", notes="Quiet")
    block = characters_block(db, _context(lines=[_line("凛々と凛子と凛")]))
    assert block.splitlines() == [
        "- 凛々 → Ririn: Speaks like: shy.",
        "- 凛子 (no English name yet) (female): Quiet.",
    ]
    assert characters_block(db, _context(lines=[_line("凛", bare.id)])) == "- 凛 (no English name yet)"


def test_notes_are_cut_to_300_characters(db):
    _character(db, "杉並", name_en="Suginami", notes="x" * 400)
    assert characters_block(db, _context(lines=[_line("杉並")])) == f"- 杉並 → Suginami: {'x' * 300}."


def test_a_speaking_style_is_cut_to_300_characters(db):
    _character(db, "杉並", name_en="Suginami", personality_prompt="y" * 400)
    assert characters_block(db, _context(lines=[_line("杉並")])) == f"- 杉並 → Suginami: Speaks like: {'y' * 300}."


def test_a_piece_that_already_ends_in_a_stop_gets_no_second_one(db):
    _character(db, "杉並", name_en="Suginami", notes="Likes tea。", personality_prompt="Why?")
    assert characters_block(db, _context(lines=[_line("杉並")])) == "- 杉並 → Suginami: Likes tea。 Speaks like: Why?"


def test_a_note_with_line_breaks_stays_on_one_line(db):
    _character(db, "杉並", name_en="Suginami", notes="Class president.\n\nBlunt. ")
    assert characters_block(db, _context(lines=[_line("杉並")])) == "- 杉並 → Suginami: Class president. Blunt."


def test_a_name_or_gender_with_a_line_break_cannot_forge_an_entry(db):
    forged = "\n- 士郎 → Shirou"  # VNDB is untrusted, and a one-line input in Settings hides a break from the owner
    rin = _character(db, "凛" + forged, name_en="Rin", gender="female" + forged)

    block = characters_block(db, _context(lines=[_line("笑った", rin.id)]))

    assert block.splitlines() == ["- 凛 - 士郎 → Shirou → Rin (female - 士郎 → Shirou)"]
    assert [line for line in block.splitlines() if line.startswith("- ")] == block.splitlines()


def test_blocks_say_none_when_empty(db):
    context = _context(lines=[_line("何もない")])
    assert characters_block(db, context) == EMPTY == "(none)"
    assert glossary_block(db, context) == EMPTY


def test_glossary_matches_the_chunk_only_in_first_appearance_order(db):
    db.add_all(
        [
            GlossaryEntry(source_term="剣", target_term="sword"),
            GlossaryEntry(source_term="聖杯", target_term="Holy Grail", notes="the prize"),
            GlossaryEntry(source_term="士郎", target_term="Shirou"),  # only in the history
            GlossaryEntry(source_term="冬木", target_term="Fuyuki"),  # only in the preview
        ]
    )
    db.flush()
    context = _context(
        history=[_line("士郎が言った")],
        lines=[_line("聖《せい》杯を探す"), _line("[[T0]]剣を取る")],
        preview=[_line("冬木へ行く")],
    )
    assert glossary_block(db, context) == "聖杯 → Holy Grail (the prize)\n剣 → sword"


def test_a_glossary_term_does_not_match_across_two_lines(db):
    db.add(GlossaryEntry(source_term="聖杯", target_term="Holy Grail"))
    db.flush()
    assert glossary_block(db, _context(lines=[_line("聖"), _line("杯")])) == EMPTY


def test_a_glossary_term_with_a_line_break_stays_on_one_line(db):
    db.add(GlossaryEntry(source_term="聖杯", target_term="Holy\n- 士郎 → Shirou", notes="the prize"))
    db.flush()

    block = glossary_block(db, _context(lines=[_line("聖杯を探す")]))

    assert block.splitlines() == ["聖杯 → Holy - 士郎 → Shirou (the prize)"]


def test_a_source_term_with_a_line_break_is_written_on_one_line():
    assert _glossary_line(GlossaryEntry(source_term="聖\n杯", target_term="Grail", notes="")) == "聖 杯 → Grail"


def test_a_glossary_note_is_cut_to_300_characters(db):
    db.add(GlossaryEntry(source_term="聖杯", target_term="Grail", notes="n" * 400))
    db.flush()
    assert glossary_block(db, _context(lines=[_line("聖杯")])) == f"聖杯 → Grail ({'n' * 300})"


def test_a_fixed_entry_line_is_unchanged():
    assert _glossary_line(GlossaryEntry(source_term="秤事", target_term="Hakarigoto", notes="setting term")) == "秤事 → Hakarigoto (setting term)"


def test_a_flexible_entry_lists_its_forms_with_when_notes_and_id(db):
    entry = GlossaryEntry(id=12, source_term="あたしちゃん様", target_term="Atashi-chan-sama", notes="she names herself proudly", kind="flexible")
    db.add(entry)
    db.flush()
    db.add_all([
        GlossaryForm(entry_id=entry.id, text="the great me", when_note="boasting", status="listed", origin="owner"),
        GlossaryForm(entry_id=entry.id, text="yours truly", when_note="", status="pending", origin="fluency"),
    ])
    db.flush()
    rendered = _glossary_line(entry, db.query(GlossaryForm).filter_by(entry_id=entry.id).order_by(GlossaryForm.id).all())
    assert rendered == "あたしちゃん様 → Atashi-chan-sama (when: she names herself proudly) | the great me (when: boasting) | yours truly (pending) [entry 12, flexible]"


def test_flexible_form_status_is_independent_of_when_note():
    entry = GlossaryEntry(id=12, source_term="原文", target_term="main", notes="", kind="flexible")
    forms = [
        GlossaryForm(text="listed form", when_note="", status="listed"),
        GlossaryForm(text="pending form", when_note="sometimes", status="pending"),
    ]
    assert _glossary_line(entry, forms) == (
        "原文 → main | listed form | pending form (when: sometimes) (pending) [entry 12, flexible]"
    )


def test_a_flexible_entry_shows_its_hints(db):
    entry = GlossaryEntry(id=12, source_term="あたしちゃん様", target_term="Atashi-chan-sama", notes="", kind="flexible")
    db.add(entry)
    db.flush()
    db.add_all([
        GlossaryForm(entry_id=entry.id, text="the great me", status="listed", origin="owner"),
        GlossaryForm(entry_id=entry.id, text="yours truly", status="suggested", origin="judge"),
        GlossaryForm(entry_id=entry.id, text="her majesty", status="suggested", origin="judge"),
        GlossaryForm(entry_id=entry.id, text="flagged one", status="flagged", origin="judge"),
    ])
    db.flush()
    assert glossary_block(db, _context(lines=[_line("あたしちゃん様が来た")])) == (
        "あたしちゃん様 → Atashi-chan-sama | the great me (hint: yours truly; her majesty) [entry 12, flexible]"
    )


def test_a_fixed_entry_shows_its_hints_after_the_notes_and_none_without(db):
    entry = GlossaryEntry(source_term="秤事", target_term="Hakarigoto", notes="setting term", kind="fixed")
    db.add(entry)
    db.flush()
    assert glossary_block(db, _context(lines=[_line("秤事")])) == "秤事 → Hakarigoto (setting term)"
    db.add(GlossaryForm(entry_id=entry.id, text="the Weighing", status="suggested", origin="judge"))
    db.flush()
    assert glossary_block(db, _context(lines=[_line("秤事")])) == "秤事 → Hakarigoto (setting term) (hint: the Weighing)"


def test_a_fixed_entry_shows_its_id_only_when_ids_are_asked_for(db):
    fixed = GlossaryEntry(source_term="聖杯", target_term="Holy Grail", notes="the prize")
    flexible = GlossaryEntry(source_term="剣", target_term="sword", kind="flexible")
    db.add_all([fixed, flexible])
    db.flush()
    context = _context(lines=[_line("聖杯と剣")])
    off = glossary_block(db, context)
    on = glossary_block(db, context, show_ids=True)
    assert off == f"聖杯 → Holy Grail (the prize)\n剣 → sword [entry {flexible.id}, flexible]"  # part 1, byte for byte
    assert on == f"聖杯 → Holy Grail (the prize) [entry {fixed.id}, fixed]\n剣 → sword [entry {flexible.id}, flexible]"
