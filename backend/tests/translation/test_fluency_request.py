import json
import re
from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, Project, PromptTemplate, TermNote
from app.translation.fluency import build_fluency_request
from app.translation.names import NOTES_CUT
from tests.fixtures import SAMPLE_CONFIG


def test_fluency_preserves_glossary_usage_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="叔母さん", target_term="Auntie", kind="flexible", notes="Direct address only")
        db.add(entry)
        db.flush()
        db.add_all([
            GlossaryForm(entry_id=entry.id, text="aunt", when_note="Descriptive noun only", status="listed", origin="owner"),
            GlossaryForm(entry_id=entry.id, text="my aunt", when_note="Possessive reference", status="pending", origin="fluency"),
            GlossaryForm(entry_id=entry.id, text="unapproved choice", status="suggested", origin="judge"),
        ])
        line = db.get(Line, lines[1].id)
        line.source_raw = "私の叔母さんです。"
        line.translation, line.status = "She's my aunt.", "drafted"
        db.flush()
        request = build_fluency_request(db, db.query(Project).one(), [line], SAMPLE_CONFIG)
        block = request.user.split("Glossary (keep these terms):\n")[1].split("\n\nPrevious lines")[0]
        assert "叔母さん → Auntie (when: Direct address only)" in block
        assert "aunt (when: Descriptive noun only)" in block
        assert "my aunt (when: Possessive reference) (pending)" in block
        assert "[entry " in block and ", flexible]" in block


def test_fixed_entries_sharing_english_keep_their_own_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.add_all([
            GlossaryEntry(source_term="先生", target_term="Sensei", notes="Teacher's address"),
            GlossaryEntry(source_term="師匠", target_term="Sensei", notes="Mentor's address"),
        ])
        line = db.get(Line, lines[1].id)
        line.translation = "Sensei!"
        db.flush()
        request = build_fluency_request(db, db.query(Project).one(), [line], SAMPLE_CONFIG)
        assert "先生 → Sensei (Teacher's address)" in request.user
        assert "師匠 → Sensei (Mentor's address)" in request.user


def test_rendered_fluency_request_has_bilingual_glossary_and_english_context(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.style_guide = "Preserve honorifics and 日本語 guidelines."

        # Characters: one with English name, one without
        char_chunk = Character(
            name_jp="セイバー",
            name_en="Saber",
            gender="Female",
            personality_prompt="Dignified and formal.",
        )
        char_hist = Character(
            name_jp="ヒストリーキャラ",
            name_en="Shirou",
            personality_prompt="Earnest.",
        )
        char_no_en = Character(
            name_jp="名無しのキャラ",
            name_en=None,
        )
        db.add_all([char_chunk, char_hist, char_no_en])
        db.flush()

        # Glossary entries: matching and non-matching, with Japanese source_term and notes
        g1 = GlossaryEntry(source_term="宝具", target_term="Noble Phantasm", notes="Special attack")
        g2 = GlossaryEntry(source_term="聖杯", target_term="Holy Grail", notes="The cup")
        g3 = GlossaryEntry(source_term="戦う", target_term="fights", notes="Secret action")
        db.add_all([g1, g2, g3])

        # Line 0: History line (translated, with character)
        l0 = db.get(Line, lines[0].id)
        l0.source_raw = "前の日本語テキスト"
        l0.speaker_raw = "ヒストリーキャラ"
        l0.character_id = char_hist.id
        l0.status, l0.translation = "drafted", "Previous line translation."

        # Line 1: Chunk line 1 (translated, with character)
        l1 = db.get(Line, lines[1].id)
        l1.source_raw = "セイバーは戦う。"
        l1.speaker_raw = "セイバー"
        l1.character_id = char_chunk.id
        l1.status, l1.translation = "drafted", "Saber fights."

        # Line 2: Chunk line 2 (translated, with tags, character has no English name)
        l2 = db.get(Line, lines[2].id)
        l2.source_raw = "[link target=*a]宝具を使う[endlink]"
        l2.speaker_raw = "名無しのキャラ"
        l2.character_id = char_no_en.id
        l2.status, l2.translation = "drafted", "[link target=*a]Use Noble Phantasm[endlink]"

        # Line 3: Preview line (untranslated neighbour -> should be omitted)
        l3 = db.get(Line, lines[3].id)
        l3.source_raw = "未翻訳のプレビュー行"
        l3.speaker_raw = "セイバー"
        l3.character_id = char_chunk.id
        l3.status, l3.translation = "untranslated", None

        # Line 4: Preview line (translated neighbour -> should be included)
        l4 = db.get(Line, lines[4].id)
        l4.source_raw = "翻訳済みのプレビュー行"
        l4.speaker_raw = "セイバー"
        l4.character_id = char_chunk.id
        l4.status, l4.translation = "drafted", "Upcoming line translated."

        db.commit()

        chunk = [l1, l2]
        req = build_fluency_request(db, project, chunk, config)

        # 1. line_ids and review flag
        assert req.line_ids == (l1.id, l2.id)
        assert req.review is True

        # 2. Template content
        assert "Lines to edit:" in req.user

        # 3. Style guide is present as written, even with Japanese in it
        assert "Preserve honorifics and 日本語 guidelines." in req.user

        # 4. No Japanese source text appears in system or user prompt
        assert "前の日本語テキスト" not in req.system and "前の日本語テキスト" not in req.user
        assert '"source": "セイバーは戦う。"' in req.user
        assert '"source": "[[T0]]宝具を使う[[T1]]"' in req.user
        assert "[link target=*a]" not in req.user
        assert "未翻訳のプレビュー行" not in req.system and "未翻訳のプレビュー行" not in req.user
        assert "翻訳済みのプレビュー行" not in req.system and "翻訳済みのプレビュー行" not in req.user

        # Character context stays English; relevant glossary entries retain source and notes.
        blocks = req.user.split("Lines to edit:")[0]
        for value in ("セイバー", "ヒストリーキャラ", "名無しのキャラ", "聖杯", "The cup"):
            assert value not in req.system and value not in blocks
        assert "宝具 → Noble Phantasm (Special attack)" in blocks
        assert "戦う → fights (Secret action)" in blocks



def test_lines_json_items_carry_source_and_masked_text(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        char_chunk = Character(name_jp="セイバー", name_en="Saber")
        char_no_en = Character(name_jp="名無し", name_en=None)
        db.add_all([char_chunk, char_no_en])
        db.flush()

        l1 = db.get(Line, lines[1].id)
        l1.speaker_raw = "セイバー"
        l1.character_id = char_chunk.id
        l1.status, l1.translation = "drafted", "Saber fights."

        l2 = db.get(Line, lines[2].id)
        l2.source_raw = "[link target=*a]宝具を使う[endlink]"
        l2.speaker_raw = "名無し"
        l2.character_id = char_no_en.id
        l2.status, l2.translation = "drafted", "[link target=*a]Use Noble Phantasm[endlink]"

        db.commit()

        chunk = [l1, l2]
        req = build_fluency_request(db, project, chunk, config)

        lines_marker = "Lines to edit:\n"
        after_lines = req.user.split(lines_marker)[1]
        lines_json_str = after_lines.split("\n\nUpcoming lines")[0].strip()
        data = json.loads(lines_json_str)

        assert len(data) == 2
        assert list(data[0])[:3] == ["id", "source", "text"]
        assert data[1]["source"] == "[[T0]]宝具を使う[[T1]]"

        # Line 1: has character with name_en -> id, speaker, text
        assert set(data[0].keys()) == {"id", "source", "speaker", "text"}
        assert str(data[0]["id"]) == str(l1.id)
        assert data[0]["speaker"] == "Saber"
        assert data[0]["text"] == "Saber fights."

        # Line 2: character has no name_en -> id, text (speaker omitted!)
        assert set(data[1].keys()) == {"id", "source", "text"}
        assert str(data[1]["id"]) == str(l2.id)
        assert "[[T0]]" in data[1]["text"]
        assert "Noble Phantasm" in data[1]["text"]


def test_history_and_preview_hold_english_only_and_omit_untranslated(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        char = Character(name_jp="セイバー", name_en="Saber")
        db.add(char)
        db.flush()

        # Line 0: History (translated, with character)
        l0 = db.get(Line, lines[0].id)
        l0.character_id = char.id
        l0.status, l0.translation = "drafted", "First historical sentence."

        # Line 1: Chunk line
        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Current line."

        # Line 2: Preview line (untranslated neighbour -> omitted)
        l2 = db.get(Line, lines[2].id)
        l2.source_raw = "未翻訳の次行"
        l2.status, l2.translation = "untranslated", None

        # Line 3: Preview line (translated neighbour -> included)
        l3 = db.get(Line, lines[3].id)
        l3.character_id = char.id
        l3.status, l3.translation = "drafted", "Upcoming sentence."

        db.commit()

        chunk = [l1]
        req = build_fluency_request(db, project, chunk, config)

        # History check
        assert "Saber: First historical sentence." in req.user

        # Preview check: l3 is present, l2 is omitted, no Japanese source
        assert "Saber: Upcoming sentence." in req.user
        assert "未翻訳の次行" not in req.user


def test_characters_block_english_only_and_toggle(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        c1 = Character(
            name_jp="セイバー",
            name_en="Saber",
            gender="Female",
            personality_prompt="Dignified and formal.",
        )
        c2 = Character(
            name_jp="士郎",
            name_en="Shirou",
            gender="Male",
            personality_prompt="Earnest.",
        )
        c3 = Character(
            name_jp="名無し",
            name_en=None,
            personality_prompt="Mysterious.",
        )
        db.add_all([c1, c2, c3])
        db.flush()

        l0 = db.get(Line, lines[0].id)
        l0.character_id = c2.id
        l0.status, l0.translation = "drafted", "Shirou line."

        l1 = db.get(Line, lines[1].id)
        l1.character_id = c1.id
        l1.status, l1.translation = "drafted", "Saber line."

        l2 = db.get(Line, lines[2].id)
        l2.character_id = c3.id
        l2.status, l2.translation = "drafted", "Unnamed character line."

        db.commit()

        chunk = [l1, l2]
        req = build_fluency_request(db, project, chunk, config)

        chars_marker = "Characters:\n"
        chars_section = req.user.split(chars_marker)[1].split("\n\nGlossary")[0].strip()

        # c1 and c2 are in characters block with Speaks like:
        assert "- Saber (Female): Speaks like: Dignified and formal." in chars_section
        assert "- Shirou (Male): Speaks like: Earnest." in chars_section
        # c3 (no English name) is not present
        assert "Mysterious" not in chars_section
        assert "名無し" not in chars_section

        # characters=False shortens it to (none)
        req_no_chars = build_fluency_request(db, project, chunk, config, characters=False)
        no_chars_section = req_no_chars.user.split(chars_marker)[1].split("\n\nGlossary")[0].strip()
        assert no_chars_section == "(none)"


def test_characters_block_sends_a_long_speaking_style_in_full_on_one_line(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        # The owner's own text goes as written: longer than the draft prompt's 300-character cut,
        # and with a line break that is shown flattened to one line
        words = [f"word{i}" for i in range(80)]
        style = " ".join(words)
        assert len(style) > NOTES_CUT
        char = Character(
            name_jp="セイバー",
            name_en="Saber",
            personality_prompt=" ".join(words[:40]) + "\n" + " ".join(words[40:]),
        )
        db.add(char)
        db.flush()

        l1 = db.get(Line, lines[1].id)
        l1.character_id = char.id
        l1.status, l1.translation = "drafted", "Saber line."
        db.commit()

        req = build_fluency_request(db, project, [l1], config)

        assert f"- Saber: Speaks like: {style}." in req.user


def test_glossary_block_lists_matching_target_terms_and_none_when_empty(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        g_match = GlossaryEntry(source_term="聖杯", target_term="Holy Grail", notes="The wish granter")
        g_no_match = GlossaryEntry(source_term="剣", target_term="Excalibur", notes="The sword")
        db.add_all([g_match, g_no_match])

        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Seek the Holy Grail in this town."

        db.commit()

        chunk = [l1]
        req = build_fluency_request(db, project, chunk, config)

        glossary_marker = "Glossary (keep these terms):\n"
        glossary_section = req.user.split(glossary_marker)[1].split("\n\nPrevious lines")[0].strip()

        assert "- 聖杯 → Holy Grail (The wish granter)" in glossary_section
        assert "Excalibur" not in glossary_section  # non-matching target omitted!

        # When no terms match
        l1.translation = "Seek nothing."
        db.commit()

        req_empty_glossary = build_fluency_request(db, project, chunk, config)
        empty_glossary_section = req_empty_glossary.user.split(glossary_marker)[1].split("\n\nPrevious lines")[0].strip()
        assert empty_glossary_section == "(none)"


def test_a_flexible_entry_shows_its_forms_notes_source_and_id(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        entry = GlossaryEntry(id=12, source_term="秘密日本語", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry)
        db.flush()
        db.add(GlossaryForm(entry_id=entry.id, text="the great me", when_note="boasting", status="listed", origin="owner"))
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "The great me arrives."
        db.commit()
        request = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        assert "- 秘密日本語 → Atashi-chan-sama | the great me (when: boasting) [entry 12, flexible]" in request.user


def test_a_line_with_term_notes_carries_them(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        entry = GlossaryEntry(id=12, source_term="秘密", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry)
        db.flush()
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Atashi-chan-sama arrives."
        db.add(TermNote(entry_id=entry.id, line_id=line.id, note="a boast here"))
        db.commit()
        other = db.get(Line, lines[2].id)
        other.status, other.translation = "drafted", "Another line."
        db.commit()
        request = build_fluency_request(db, project, [line, other], SAMPLE_CONFIG)
        data = json.loads(re.search(r"^\[.*\]$", request.user, re.M).group(0))
        assert data[0]["term_notes"] == [{"entry": 12, "note": "a boast here"}]
        assert "term_notes" not in data[1]


def test_history_lines_zero_empties_history(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        l0 = db.get(Line, lines[0].id)
        l0.status, l0.translation = "drafted", "Unique historical line."

        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Current line."

        db.commit()

        chunk = [l1]
        req_normal = build_fluency_request(db, project, chunk, config)
        assert "Unique historical line." in req_normal.user

        req_no_hist = build_fluency_request(db, project, chunk, config, history_lines=0)
        assert "Unique historical line." not in req_no_hist.user


def test_custom_template_without_preview_still_renders(ctx_with_lines):
    ctx, lines = ctx_with_lines
    config = SAMPLE_CONFIG
    with ctx.Session() as db:
        project = db.query(Project).one()

        # Deactivate existing fluency templates and add a custom one without {{preview}}
        for t in db.query(PromptTemplate).filter_by(stage="fluency").all():
            t.is_active = False

        custom = PromptTemplate(
            stage="fluency",
            name="Custom Fluency",
            is_active=True,
            system_prompt="Custom system prompt.",
            user_prompt_template="Style:\n{{style_guide}}\n\nLines:\n{{lines}}",
        )
        db.add(custom)

        l1 = db.get(Line, lines[1].id)
        l1.status, l1.translation = "drafted", "Line without preview."

        db.commit()

        chunk = [l1]
        req = build_fluency_request(db, project, chunk, config)

        assert req.system == "Custom system prompt."
        assert "Lines:" in req.user
        assert "Line without preview." in req.user
        assert req.line_ids == (l1.id,)


def test_a_flexible_form_is_found_in_any_case(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        entry = GlossaryEntry(id=12, source_term="秘密日本語", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry)
        db.flush()
        db.add(GlossaryForm(entry_id=entry.id, text="The great me", status="pending", origin="fluency"))
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "So the great me arrives."
        db.commit()
        request = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        assert "- 秘密日本語 → Atashi-chan-sama | The great me (pending) [entry 12, flexible]" in request.user


def test_a_flexible_entrys_hints_show_with_its_source(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        entry = GlossaryEntry(id=12, source_term="秘密日本語", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry)
        db.flush()
        db.add(GlossaryForm(entry_id=entry.id, text="yours truly", status="suggested", origin="judge"))
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Atashi-chan-sama arrives."
        db.commit()
        request = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        assert "- 秘密日本語 → Atashi-chan-sama (hint: yours truly) [entry 12, flexible]" in request.user


def test_the_judge_slot_swaps_new_form_for_ask(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Saber fights."
        off = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        on = build_fluency_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
    assert 'Include optional "new_form"' in off.user and '"ask"' not in off.user
    assert '"ask": {"entry": <id>' in on.user and 'Include optional "new_form"' not in on.user
    assert "{{" not in on.user


def test_the_fluency_glossary_shows_a_fixed_entrys_id_only_with_the_judge_on(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="宝具", target_term="Noble Phantasm")
        db.add(entry)
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Use the Noble Phantasm."
        db.flush()
        project = db.query(Project).one()
        off = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        on = build_fluency_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
        assert "- 宝具 → Noble Phantasm\n" in off.user and "entry" not in off.user.split("Glossary")[1].split("Previous lines")[0]
        assert f"- 宝具 → Noble Phantasm [entry {entry.id}, fixed]" in on.user


def test_a_ruby_hint_stays_in_the_source(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        line = db.get(Line, lines[1].id)
        line.source_raw = "莉愛《りあ》だよ"
        line.status, line.translation = "drafted", "It's Ria."
        db.commit()
        req = build_fluency_request(db, project, [line], SAMPLE_CONFIG)
        data = json.loads(re.search(r"^\[.*\]$", req.user, re.M).group(0))
        assert "《りあ》" in data[0]["source"]
