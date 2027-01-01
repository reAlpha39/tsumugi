from dataclasses import replace

import pytest

from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.qc.rules import (
    Address,
    GlossaryTerm,
    Issue,
    QcEnv,
    apply_qc,
    qc_env,
    qc_label,
    qc_status,
    run_qc,
    with_form,
)
from app.wrap import map_visible
from tests.fixtures import SAMPLE_CONFIG

SRC = '@voice storage="s01"\r\n「シロウ」'


def test_tag_preserved_clean():
    assert run_qc(SRC, '[voice storage="s01"]"Shirou"', SAMPLE_CONFIG, []) == []


def test_missing_tag_is_error():
    (i,) = run_qc(SRC, '"Shirou"', SAMPLE_CONFIG, [])
    assert (i.rule, i.severity, i.message) == ("TAG_PRESERVATION", "error", 'Missing tag [voice storage="s01"]')


def test_extra_tag_is_error():
    (i,) = run_qc("「あ」", "[wait time=5]hi", SAMPLE_CONFIG, [])
    assert (i.rule, i.severity, i.message) == ("TAG_PRESERVATION", "error", "Extra tag [wait time=5]")


def test_duplicated_tag_counts_each_extra_occurrence():
    issues = run_qc("「あ」[l]", "hi[l][l]", SAMPLE_CONFIG, [])
    assert [i.message for i in issues] == ["Extra tag [l]"]


def test_stray_placeholder_is_error():
    (i,) = run_qc(SRC, '[voice storage="s01"]hi [[T3]]', SAMPLE_CONFIG, [])
    assert (i.rule, i.message) == ("TAG_PRESERVATION", "Unknown placeholder [[T3]]")


def test_empty_translation_error_and_ignored_rules_skipped():
    got = run_qc(SRC, " ", SAMPLE_CONFIG, ["TAG_PRESERVATION"])
    assert [(i.rule, i.message) for i in got] == [("EMPTY_TRANSLATION", "Translation is empty")]


def test_no_translation_is_not_checked():
    assert run_qc(SRC, None, SAMPLE_CONFIG, []) == []


def test_reflow_tags_not_checked():
    assert run_qc("あ[r]い", "A B", SAMPLE_CONFIG, []) == []


def test_translation_starting_with_at_is_text():
    assert run_qc("「あ」", "@home", SAMPLE_CONFIG, []) == []


def test_unparseable_translation_is_a_tag_issue_not_a_crash():
    (i,) = run_qc("「あ」", "hi [wait time=5", SAMPLE_CONFIG, [])
    assert (i.rule, i.severity) == ("TAG_PRESERVATION", "error")
    assert i.message == "Malformed tag: unclosed tag"


def test_source_that_no_longer_parses_is_an_error_not_a_crash():  # parser_config changed since the import
    config = ParserConfig.from_dict({"skip_blocks": [["voice", "endvoice"]]})
    (i,) = run_qc(SRC, '"Shirou"', config, [])
    assert (i.rule, i.severity) == ("TAG_PRESERVATION", "error")
    assert i.message == "Re-import needed: the source no longer parses with the parser settings (unclosed voice block)"


def test_qc_status():
    warn = Issue("X", "m", "warning")
    err = Issue("Y", "m", "error")
    assert qc_status([]) == "clean"
    assert qc_status([warn]) == "warning"
    assert qc_status([warn, err]) == "error"


def test_apply_qc_sets_status_and_issue_dicts():
    line = Line(source_raw=SRC, translation='"Shirou"', qc_ignored=[])
    apply_qc(line, SAMPLE_CONFIG)
    assert line.qc_status == "error"
    assert line.qc_issues == [
        {"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error", "key": ""}
    ]
    line.translation = '[voice storage="s01"]"Shirou"'
    apply_qc(line, SAMPLE_CONFIG)
    assert (line.qc_status, line.qc_issues) == ("clean", [])


def test_apply_qc_honours_qc_ignored():
    line = Line(source_raw=SRC, translation='"Shirou"', qc_ignored=["TAG_PRESERVATION"])
    apply_qc(line, SAMPLE_CONFIG)
    assert (line.qc_status, line.qc_issues) == ("clean", [])


def test_residual_japanese_is_a_warning():
    assert run_qc("「あ」", "Hi あ", SAMPLE_CONFIG, []) == [
        Issue("RESIDUAL_JAPANESE", "Japanese text left: あ", "warning")
    ]


def test_rules_skip_tag_text():
    # Review Focus 1: source has @voice storage="あ。", translation has keep-tag with Japanese/punct in attributes
    src = '@voice storage="あ。"\r\n「あ」'
    tl = '[voice storage="あ。"]Hi'
    assert run_qc(src, tl, SAMPLE_CONFIG, []) == []
    assert map_visible("a。[x 。]b。", str.upper) == "A。[x 。]B。"


def test_punctuation_is_a_warning():
    assert run_qc("「あ」", "Hi。", SAMPLE_CONFIG, []) == [
        Issue("JP_PUNCTUATION", "Non-ASCII punctuation: 。", "warning")
    ]
    assert run_qc("「あ」", "Hi...", SAMPLE_CONFIG, []) == []
    assert run_qc("「あ」", "Hi…", SAMPLE_CONFIG, []) == [
        Issue("JP_PUNCTUATION", "Non-ASCII punctuation: …", "warning")
    ]
    assert run_qc("「あ」", "Hi〜", SAMPLE_CONFIG, []) == [
        Issue("JP_PUNCTUATION", "Non-ASCII punctuation: 〜", "warning")
    ]


def test_box_overflow():
    env = QcEnv(chars_per_line=10, lines_per_box=2)
    assert run_qc("「あ」", "aaaa bbbb cccc dddd eeee", SAMPLE_CONFIG, [], env=env) == [
        Issue("BOX_OVERFLOW", "Wraps to 3 lines, the box holds 2", "warning")
    ]
    assert run_qc("「あ」", "aaaa bbbb cccc", SAMPLE_CONFIG, [], env=env) == []


SIXTEEN = " ".join(["aaaa"] * 16)  # 79 characters
SIZED = replace(SAMPLE_CONFIG, bgi_default_font_size=36)


def test_box_overflow_uses_the_lines_box_at_its_font_size():
    env = QcEnv(chars_per_line=48, lines_per_box=3)
    assert run_qc("「あ」", SIXTEEN, SIZED, [], env=env, font_size=45) == [
        Issue("BOX_OVERFLOW", "Wraps to 3 rows of 38 characters, the box holds 2 at font size 45", "warning")
    ]
    assert run_qc("「あ」", SIXTEEN, SIZED, [], env=env, font_size=None) == []
    assert run_qc("「あ」", SIXTEEN, SIZED, [], env=env, font_size=36) == []
    assert run_qc("「あ」", SIXTEEN, SAMPLE_CONFIG, [], env=env, font_size=45) == []  # no default set


def test_box_overflow_counts_wrapped_lines_of_words_not_characters():
    sentence = "The old lighthouse keeper climbed the spiral stairs each evening to light the lamp before the storm."
    assert len(sentence) == 100
    assert run_qc("「あ」", sentence, SAMPLE_CONFIG, []) == []  # two lines of the default 60 x 3 box
    long_text = f"{sentence} {sentence}"  # 201 characters: four lines
    assert [i.rule for i in run_qc("「あ」", long_text, SAMPLE_CONFIG, [])] == ["BOX_OVERFLOW"]


def test_glossary_consistency():
    env = QcEnv(glossary=(GlossaryTerm("秤事", "Hakarigoto"),))
    assert run_qc("「秤事だ」", "A Hyouji.", SAMPLE_CONFIG, [], env=env) == [
        Issue("GLOSSARY_CONSISTENCY", "Glossary: 秤事 should be Hakarigoto", "warning", key="秤事")
    ]
    assert run_qc("「秤事だ」", "a HAKARIGOTO", SAMPLE_CONFIG, [], env=env) == []
    assert run_qc("「猫だ」", "A Hyouji.", SAMPLE_CONFIG, [], env=env) == []
    empty_target_env = QcEnv(glossary=(GlossaryTerm("秤事", ""),))
    assert run_qc("「秤事だ」", "A Hyouji.", SAMPLE_CONFIG, [], env=empty_target_env) == []


def test_a_flexible_term_is_satisfied_by_any_form():
    env = QcEnv(glossary=(GlossaryTerm("あたしちゃん様", "Atashi-chan-sama", ("the great me",)),))
    assert run_qc("「あたしちゃん様」", "That's why the great me got dragged into this.", SAMPLE_CONFIG, [], env=env) == []


def test_a_flexible_term_matches_forms_without_case():
    env = QcEnv(glossary=(GlossaryTerm("あたしちゃん様", "Atashi-chan-sama", ("the great me",)),))
    assert run_qc("「あたしちゃん様」", "The great me did it.", SAMPLE_CONFIG, [], env=env) == []


def test_a_flexible_term_with_no_form_names_every_form():
    env = QcEnv(glossary=(GlossaryTerm("あたしちゃん様", "Atashi-chan-sama", ("the great me",)),))
    assert run_qc("「あたしちゃん様」", "I did it.", SAMPLE_CONFIG, [], env=env) == [
        Issue(
            "GLOSSARY_CONSISTENCY",
            "Glossary: あたしちゃん様 should be one of Atashi-chan-sama, the great me",
            "warning",
            key="あたしちゃん様",
        )
    ]


def test_a_fixed_term_message_is_unchanged():
    env = QcEnv(glossary=(GlossaryTerm("秤事", "Hakarigoto"),))
    (issue,) = run_qc("「秤事」", "Wrong.", SAMPLE_CONFIG, [], env=env)
    assert issue.message == "Glossary: 秤事 should be Hakarigoto"


def test_qc_env_fills_forms_only_for_flexible_entries(db):
    fixed = GlossaryEntry(source_term="固定語", target_term="Fixed")
    flexible = GlossaryEntry(source_term="柔軟語", target_term="Main", kind="flexible")
    db.add_all((fixed, flexible))
    db.flush()
    db.add_all(
        (
            GlossaryForm(entry_id=fixed.id, text="Ignored", status="listed", origin="owner"),
            GlossaryForm(entry_id=flexible.id, text="Other", status="listed", origin="owner"),
            GlossaryForm(entry_id=flexible.id, text="Pending", status="pending", origin="fluency"),
        )
    )
    db.commit()

    terms = {term.source: term for term in qc_env(db).glossary}
    assert terms["固定語"].forms == ()
    assert terms["柔軟語"].forms == ("Other", "Pending")


def test_with_form_adds_a_form_without_changing_the_env():
    term = GlossaryTerm("あたしちゃん様", "Atashi-chan-sama")
    env = QcEnv(glossary=(term,))

    updated = with_form(env, "あたしちゃん様", "the great me")

    assert updated is not env
    assert updated.glossary == (GlossaryTerm("あたしちゃん様", "Atashi-chan-sama", ("the great me",)),)
    assert env.glossary == (term,)


def test_with_form_leaves_unmatched_source_unchanged():
    env = QcEnv(glossary=(GlossaryTerm("猫", "cat", ("kitty",)),))

    assert with_form(env, "犬", "dog") == env


def test_with_form_does_not_append_existing_target_or_form():
    env = QcEnv(glossary=(GlossaryTerm("猫", "cat", ("kitty",)),))

    assert with_form(env, "猫", "cat") == env
    assert with_form(env, "猫", "kitty") == env


def test_glossary_term_inside_a_longer_word_does_not_fire():
    # 魔法 sits inside 魔法使 (which has its own entry): only the longer match counts
    env = QcEnv(glossary=(GlossaryTerm("魔法", "magic"), GlossaryTerm("魔法使", "mage")))
    src = "「やっぱり優秀な魔法使いだったとか？」"
    assert run_qc(src, "She was a great mage, right?", SAMPLE_CONFIG, [], env=env) == []
    assert run_qc(src, "She was a great mage of magic.", SAMPLE_CONFIG, [], env=env) == []
    assert [i.key for i in run_qc(src, "She was a great witch, right?", SAMPLE_CONFIG, [], env=env)] == [
        "魔法使"
    ]


def test_glossary_shorter_term_still_fires_when_the_longer_one_is_absent():
    # 魔法 is shadowed only where 魔法使 is: alone in a line it is a real mention
    env = QcEnv(glossary=(GlossaryTerm("魔法", "magic"), GlossaryTerm("魔法使", "mage")))
    src = "「魔法を唱えた」"
    assert [i.key for i in run_qc(src, "She cast a spell.", SAMPLE_CONFIG, [], env=env)] == ["魔法"]
    assert run_qc(src, "She cast magic.", SAMPLE_CONFIG, [], env=env) == []


def test_new_rules_honour_ignored():
    env = QcEnv(
        chars_per_line=10,
        lines_per_box=2,
        glossary=(GlossaryTerm("秤事", "Hakarigoto"), GlossaryTerm("猫", "Cat")),
    )
    src = "「秤事と猫」"
    tl = "Hi あ。 aaaa bbbb cccc dddd eeee"
    issues = run_qc(src, tl, SAMPLE_CONFIG, ["RESIDUAL_JAPANESE"], env=env)
    assert not any(i.rule == "RESIDUAL_JAPANESE" for i in issues)

    issues = run_qc(src, "Neither.", SAMPLE_CONFIG, ["GLOSSARY_CONSISTENCY:秤事"], env=env)
    assert [i.key for i in issues if i.rule == "GLOSSARY_CONSISTENCY"] == ["猫"]

    issues = run_qc(src, "Neither.", SAMPLE_CONFIG, ["GLOSSARY_CONSISTENCY"], env=env)
    assert not any(i.rule == "GLOSSARY_CONSISTENCY" for i in issues)

    # every rule is dropped by its own name, and only by its own
    every_rule = {"RESIDUAL_JAPANESE", "JP_PUNCTUATION", "BOX_OVERFLOW", "GLOSSARY_CONSISTENCY"}
    assert {i.rule for i in run_qc(src, tl, SAMPLE_CONFIG, [], env=env)} == every_rule
    for rule in sorted(every_rule):
        issues = run_qc(src, tl, SAMPLE_CONFIG, [rule], env=env)
        assert {i.rule for i in issues} == every_rule - {rule}, rule


def test_unparseable_source_skips_the_glossary_rule():
    config = ParserConfig.from_dict({"skip_blocks": [["voice", "endvoice"]]})
    env = QcEnv(glossary=(GlossaryTerm("シロウ", "Shirou"),))
    issues = run_qc(SRC, '"Other"', config, [], env=env)
    assert len(issues) == 1
    assert issues[0].rule == "TAG_PRESERVATION"
    assert "Re-import needed" in issues[0].message


def test_apply_qc_sends_an_accepted_line_back(imported_lines, db):
    line = imported_lines[1]
    line.status = "accepted"
    line.translation = "Hi。"
    db.commit()
    apply_qc(line, SAMPLE_CONFIG)
    assert line.status == "drafted"
    assert line.qc_status == "warning"


@pytest.mark.parametrize("status", ["reviewed", "approved", "untranslated", "orphaned", "drafted"])
def test_apply_qc_never_moves_other_statuses(imported_lines, db, status):
    line = imported_lines[1]
    line.status = status
    line.translation = "Hi。"
    db.commit()
    apply_qc(line, SAMPLE_CONFIG)
    assert line.status == status
    assert line.qc_status == "warning"


def test_clean_accepted_line_stays_accepted(imported_lines, db):
    line = imported_lines[1]
    line.status = "accepted"
    line.translation = "Hi."
    db.commit()
    apply_qc(line, SAMPLE_CONFIG)
    assert line.status == "accepted"
    assert line.qc_status == "clean"


def test_apply_qc_reads_box_and_glossary_from_the_project(imported_lines, db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.add(GlossaryEntry(source_term="聖杯", target_term="Holy Grail"))
    db.commit()
    line = imported_lines[1]
    assert "聖杯" in line.source_raw
    line.translation = "This is a sentence that will wrap to multiple lines."
    apply_qc(line, SAMPLE_CONFIG)
    rules = [i["rule"] for i in line.qc_issues]
    assert "BOX_OVERFLOW" in rules
    assert [i["key"] for i in line.qc_issues if i["rule"] == "GLOSSARY_CONSISTENCY"] == ["聖杯"]

    line.translation = "The Holy Grail war."
    apply_qc(line, SAMPLE_CONFIG)
    assert [i["rule"] for i in line.qc_issues] == ["BOX_OVERFLOW"]  # the glossary entry is met now


def test_qc_label_mapping():
    assert qc_label({"rule": "RESIDUAL_JAPANESE", "message": "Japanese text left: あ"}) == "Japanese left"
    assert qc_label({"rule": "JP_PUNCTUATION", "message": "Non-ASCII punctuation: 。"}) == "Punctuation"
    assert qc_label({"rule": "BOX_OVERFLOW", "message": "Wraps to 4 lines, the box holds 3"}) == "Too long for box"
    assert qc_label({"rule": "MISSING_SYMBOL", "message": "Missing ❤: 2 in the Japanese, 1 in the English"}) == "Missing symbol"
    assert qc_label({"rule": "GLOSSARY_CONSISTENCY", "message": "Glossary: 秤事 should be Hakarigoto"}) == "Glossary"
    assert qc_label({"rule": "EMPTY_TRANSLATION", "message": "Translation is empty"}) == "Empty translation"
    assert qc_label({"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]'}) == "Missing voice tag"
    assert qc_label({"rule": "TAG_PRESERVATION", "message": "Unknown placeholder [[T3]]"}) == "Unknown placeholder"
    assert qc_label({"rule": "TAG_PRESERVATION", "message": "Malformed tag: unclosed tag"}) == "Malformed tag"




def test_a_cp932_game_flags_characters_shift_jis_cannot_store():
    env = QcEnv(cp932=True)
    assert run_qc("「カフェ」", '"Café, Bjørn—"', SAMPLE_CONFIG, ["JP_PUNCTUATION"], env=env) == [
        Issue("ENCODING", "The game's text encoding cannot store: ø", "error")
    ]


def test_cp932_accepted_accent_has_no_encoding_issue():
    env = QcEnv(cp932=True)
    assert run_qc("\u300c\u3042\u300d", '"Caf\u00e9 time"', SAMPLE_CONFIG, ["JP_PUNCTUATION"], env=env) == []
    issues = run_qc("\u300c\u3042\u300d", '"Bj\u00f8rn"', SAMPLE_CONFIG, ["JP_PUNCTUATION"], env=env)
    assert [i.rule for i in issues] == ["ENCODING"]


def test_a_cp932_game_takes_what_the_export_stores():
    env = QcEnv(cp932=True)
    # `—` is exported as `―`; `…`, `“ ”`, `♪` and `☆` are Shift-JIS
    assert run_qc("「あ」", '"Wait—… “so”♪☆"', SAMPLE_CONFIG, ["JP_PUNCTUATION"], env=env) == []


def test_a_cp932_game_flags_a_character_cp932_takes_but_the_tool_returns_as_a_question_mark():
    env = QcEnv(cp932=True)
    assert [i.message for i in run_qc("「あ」", '"Wait〜"', SAMPLE_CONFIG, ["JP_PUNCTUATION"], env=env)] == [
        "The game's text encoding cannot store: 〜"
    ]


def test_an_encoding_issue_is_labelled_encoding():
    assert qc_label({"rule": "ENCODING", "message": "The game's text encoding cannot store: é"}) == "Encoding"


def test_an_encoding_issue_can_be_ignored_and_a_unicode_game_has_none():
    assert run_qc("「あ」", '"Café"', SAMPLE_CONFIG, ["ENCODING"], env=QcEnv(cp932=True)) == []
    assert run_qc("「あ」", '"Café"', SAMPLE_CONFIG, []) == []


def test_a_symbol_of_the_games_own_text_has_no_encoding_issue():
    env = QcEnv(cp932=True, symbols="❤")
    assert run_qc("「あ❤」", '"Ah♥"', SAMPLE_CONFIG, [], env=env) == []
    assert [i.message for i in run_qc("「あ❤」", '"Ah❤☃"', SAMPLE_CONFIG, [], env=env)] == [
        "The game's text encoding cannot store: ☃"]


@pytest.mark.parametrize(("source", "text", "message"), [
    ("「あ……❤」", '"Ah..."', "Missing ❤: 1 in the Japanese, 0 in the English"),
    ("「あ❤　あぁ❤❤」", '"Ah! Aah❤"', "Missing ❤: 3 in the Japanese, 1 in the English"),
    ("「あ♥」", '"Ah"', "Missing ♥: 1 in the Japanese, 0 in the English"),  # names the heart the game writes
])
def test_a_line_with_fewer_hearts_than_its_japanese_is_a_warning(source, text, message):
    assert run_qc(source, text, SAMPLE_CONFIG, []) == [Issue("MISSING_SYMBOL", message, "warning")]
    assert run_qc(source, text, SAMPLE_CONFIG, ["MISSING_SYMBOL"]) == []


@pytest.mark.parametrize(("source", "text"), [
    ("「あ❤」", '"Ah♥"'),  # any heart counts
    ("「あ❤」", '"Ah❤❤"'),
    ("「あ❤\ufe0f」", '"Ah❤"'),  # the same heart with and without its variation selector
    ("「あ」", '"Ah"'),
])
def test_a_line_that_keeps_its_hearts_has_no_issue(source, text):
    assert run_qc(source, text, SAMPLE_CONFIG, []) == []


@pytest.mark.parametrize("source", [
    "あっ\n;だめ♥\nいや",  # a comment inside the message
    '@voice storage="♥"\nあっ',
    "心《♥》だ",  # a reading, which the prompt says to leave out
])
def test_a_heart_the_player_does_not_read_in_the_text_is_not_asked_for(source):
    assert "MISSING_SYMBOL" not in [i.rule for i in run_qc(source, "Ah, no", SAMPLE_CONFIG, [])]
    assert "MISSING_SYMBOL" in [i.rule for i in run_qc(f"{source}♥", "Ah, no", SAMPLE_CONFIG, [])]


def test_an_unparseable_source_has_only_its_own_issue():
    assert [i.rule for i in run_qc("あっ♥[broken", "Ah", SAMPLE_CONFIG, [])] == ["TAG_PRESERVATION"]


def test_a_heart_the_game_cannot_store_is_not_asked_for():
    """Adding it would only trade this issue for an Encoding error."""
    assert run_qc("「あ❤」", '"Ah"', SAMPLE_CONFIG, [], env=QcEnv(cp932=True)) == []
    assert [i.rule for i in run_qc("「あ❤」", '"Ah"', SAMPLE_CONFIG, [], env=QcEnv(cp932=True, symbols="❤"))] == ["MISSING_SYMBOL"]


def test_nscripter2_shows_hearts_in_messages_but_not_in_answers():
    env = QcEnv(engine="nscripter2", cp932=True, overflow_stops_game=True)
    assert [i.rule for i in run_qc("あ♥", "Ah", SAMPLE_CONFIG, [], env=env)] == ["MISSING_SYMBOL"]
    assert run_qc("あ♥", "Ah", SAMPLE_CONFIG, [], env=env, line_type="choice") == []


@pytest.mark.parametrize(("engine", "symbols"), [("advhd", "❤"), ("bgi", "")])
def test_qc_env_takes_the_symbols_from_the_engine(db, engine, symbols):
    """A project pointed at another engine's game keeps its parser_config."""
    project = db.query(Project).one()
    project.engine, project.parser_config = engine, {"game_symbols": "❤"}
    db.commit()
    assert qc_env(db).symbols == symbols


@pytest.mark.parametrize(("engine", "cp932"), [("bgi", True), ("siglus", True), ("kirikiri", False), ("artemis", False)])
def test_qc_env_knows_whether_the_engine_writes_cp932(db, engine, cp932):
    db.query(Project).one().engine = engine
    db.commit()
    assert qc_env(db).cp932 is cp932


def test_a_blank_translation_of_a_blank_source_is_not_empty():
    # A BGI message holding only an ideographic space is a blank box in game; keeping it is the right translation.
    assert run_qc("　", "　", SAMPLE_CONFIG, []) == []


def test_a_blank_translation_of_a_source_with_text_is_still_empty():
    got = run_qc("「あ」", "　", SAMPLE_CONFIG, [])
    assert [i.rule for i in got] == ["EMPTY_TRANSLATION"]


def test_glossary_qc_accepts_a_target_without_its_hyphen():
    env = QcEnv(glossary=(GlossaryTerm("おねえさん", "Onee-san"),))
    assert run_qc("「月子おねえさん」", '"Tsukiko-oneesan"', SAMPLE_CONFIG, [], env=env, font_size=None) == []


def _character(db, name_jp, aliases=()):
    c = Character(name_jp=name_jp, name_en="", aliases=list(aliases)); db.add(c); db.flush(); return c


def test_a_linked_person_row_has_its_character_as_holder(db):
    hero = _character(db, "主人公（名）")
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id)); db.flush()
    (term,) = qc_env(db).glossary
    assert term.holder == hero.id


def test_a_nickname_owner_is_a_holder(db):
    tsukiko = _character(db, "久保寺 月子")
    db.add(GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person")); db.flush()
    assert qc_env(db).glossary[0].holder == tsukiko.id


def test_no_holder_for_an_other_row_or_a_shared_term(db):
    _character(db, "常坂 一登"); _character(db, "常坂 二乃")
    db.add_all([GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="other"),
                GlossaryEntry(source_term="常坂", target_term="Tokisaka", category="person")]); db.flush()
    assert [t.holder for t in qc_env(db).glossary] == [None, None]


def test_a_group_speaker_maps_to_the_holder_it_includes(db):
    hero = _character(db, "主人公（名）"); nana = _character(db, "深山 ナナ", aliases=["ナナ"])
    group = _character(db, "主人公（名）・ナナ")
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id)); db.flush()
    env = qc_env(db)
    assert dict(env.holder_groups) == {group.id: frozenset({hero.id})} and env.holders == {hero.id}


_H = GlossaryTerm("おにいさん", "Onii-san", holder=1)
_YOU_ENV = QcEnv(glossary=(_H,))
_OK = Address(speaker=frozenset({2}), present=frozenset({1, 2}))
_YOU_SRC = "「おにいさんの部屋で」"


def _q(src=_YOU_SRC, en='"In your room."', addr=_OK, lt="dialogue", env=_YOU_ENV):
    return run_qc(src, en, SAMPLE_CONFIG, [], env=env, line_type=lt, font_size=None, address=addr)


def test_held_term_as_you_in_speech_is_clean():
    assert _q() == []


@pytest.mark.parametrize("kw", [
    dict(addr=None),
    dict(lt="narration"),
    dict(src="（おにいさんの匂い）", en="(His smell.)"),
    dict(src="（おにいさんの匂い）", en="(Your smell.)"),
    dict(addr=Address(speaker=frozenset(), present=frozenset({1}))),
    dict(addr=Address(speaker=frozenset({1}), present=frozenset({1}))),
    dict(addr=Address(speaker=frozenset({2}), present=frozenset({2}))),
    dict(en='"In his room."'),
    dict(en='"In the young man\'s room."'),
])
def test_each_condition_failing_keeps_the_warning(kw):
    assert [i.rule for i in _q(**kw)] == ["GLOSSARY_CONSISTENCY"]


def test_you_re_counts():
    assert _q(en='"You\'re in your room."') == []


def test_a_term_with_no_holder_is_never_cleared():
    assert [i.rule for i in _q(env=QcEnv(glossary=(GlossaryTerm("おにいさん", "Onii-san"),)))] == ["GLOSSARY_CONSISTENCY"]


def test_other_terms_on_the_line_still_warn():
    two = QcEnv(glossary=(_H, GlossaryTerm("部屋", "chamber")))
    assert [i.key for i in _q(env=two)] == ["部屋"]


def _box_issues(text, *, width=9, rows=1, strict=True, line_type="narration"):
    env = QcEnv(chars_per_line=width, lines_per_box=rows, cp932=True, overflow_stops_game=strict)
    return [(i.rule, i.severity, i.message) for i in run_qc("あ", text, SAMPLE_CONFIG, [], env, line_type=line_type)]


@pytest.mark.parametrize(("text", "message"), [
    ("aaaa bbbb_", "Wraps to 2 lines, the box holds 1"),
    ("[[note] abcd", "Wraps to 2 lines, the box holds 1"),
    ("extraordinarily", "A word is 15 wide, a row holds 9"),
])
def test_text_that_would_stop_the_game_is_an_error(text, message):
    assert _box_issues(text) == [("BOX_OVERFLOW", "error", message)]


def test_text_that_fits_the_games_box_has_no_issue():
    assert _box_issues("aaaa bbbb") == _box_issues("Yes♥\ufe0f") == []


def test_the_width_of_an_answer_is_not_checked():
    assert _box_issues("aaaa bbbb cccc♥", line_type="choice") == []


def test_other_engines_keep_their_count_and_their_warning():
    assert _box_issues("aaaa bbbb_", width=10, strict=False) == []
    assert _box_issues("aaaa bbbb cccc", strict=False) == [("BOX_OVERFLOW", "warning", "Wraps to 2 lines, the box holds 1")]
    assert _box_issues("extraordinarily", strict=False) == []
    assert [rule for rule, *_ in _box_issues("Yes♥", strict=False)] == ["ENCODING"]


def test_the_environment_takes_the_switch_from_the_engine(db, project):
    assert qc_env(db).overflow_stops_game is False
    project.engine = "nscripter2"
    assert qc_env(db).overflow_stops_game is True
