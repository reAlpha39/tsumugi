from app.db.models import Character, GlossaryEntry, Project
from app.translation.audit import (
    AUDIT_BATCH,
    AUDIT_SYSTEM,
    AuditReply,
    AuditSample,
    AuditTerm,
    ContextLine,
    audit_batches,
    audit_request,
    parse_audit_reply,
)
from app.translation.runners import Reply


def project():
    return Project(id="p", title="t", game_path="g", source_lang="ja", target_lang="en")


def term(name="羽休山", n=4, samples=None):
    if samples is None:
        samples = (
            AuditSample(
                812, "羽休山へ行く", "Go to Haneyasumi.", ContextLine("朝だ", "Morning."), ContextLine("遠いな", "")
            ),
        )
    return AuditTerm(name, tuple(range(n)), samples)


def test_the_request_lists_each_term_with_its_lines_in_full_and_context():
    long_en = "Go to Haneyasumi. " * 20
    sample = AuditSample(812, "羽休山へ行く", long_en, ContextLine("朝だ", "Morning."), ContextLine("遠いな", ""))
    req = audit_request(project(), [], [], [term(samples=(sample,))], "")
    assert req.system == AUDIT_SYSTEM
    assert req.line_ids == (1,)
    assert "1. 羽休山 (in 4 lines)" in req.user
    assert "   #812: 羽休山へ行く | " + long_en in req.user
    assert "     context before: 朝だ | Morning." in req.user
    assert "     context after: 遠いな\n" in req.user + "\n"
    assert "遠いな |" not in req.user
    assert "Terms to audit, each with its lines:" in req.user


def test_a_missing_neighbour_and_an_untranslated_line_are_left_out():
    sample = AuditSample(5, "羽休山", "", None, None)
    user = audit_request(project(), [], [], [term(samples=(sample,))], "").user
    assert "   #5: 羽休山\n" in user + "\n"
    assert "context" not in user


def test_a_blocked_request_sends_three_lines_per_term():
    samples = tuple(AuditSample(i, "羽休山", "x", None, None) for i in range(10))
    term_ = term(samples=samples)
    assert audit_request(project(), [], [], [term_], "").user.count("#") == 10
    assert audit_request(project(), [], [], [term_], "", blocked=True).user.count("#") == 3


def test_the_request_names_existing_entries_and_characters():
    chars = [Character(name_jp="花", name_en="Hana")]
    entries = [GlossaryEntry(source_term="魔法", target_term="magic")]
    user = audit_request(project(), chars, entries, [term()], "Keep honorifics.").user
    assert "Style guide:\nKeep honorifics." in user
    assert "花 = Hana" in user
    assert "魔法 → magic" in user
    assert "Source language: Japanese" in user


def _sizes(terms):
    build = lambda items: audit_request(project(), [], [], items, "")  # noqa: E731
    batches, alone = audit_batches(build, terms)
    return [len(b) for b in batches], alone


def test_batches_hold_at_most_four_terms_and_halve_to_fit(monkeypatch):
    terms = [term(f"羽休山{i}") for i in range(9)]
    assert AUDIT_BATCH == 4
    assert _sizes(terms) == ([4, 4, 1], [])
    monkeypatch.setattr("app.translation.prepare_judge.over_budget", lambda req: len(req.line_ids) > 2)
    assert _sizes(terms) == ([2, 2, 2, 2, 1], [])


def test_a_term_over_budget_alone_comes_back_apart(monkeypatch):
    terms = [term("羽休山"), term("大きい山")]
    monkeypatch.setattr("app.translation.prepare_judge.over_budget", lambda req: "大きい山" in req.user)
    batches, alone = audit_batches(lambda items: audit_request(project(), [], [], items, ""), terms)
    assert [t.term for b in batches for t in b] == ["羽休山"]
    assert [t.term for t in alone] == ["大きい山"]


def test_parse_reads_is_term_text_category_note_and_renderings():
    reply = Reply(
        "Haneyasumi",
        "A mountain.",
        {"is_term": True, "category": "location", "renderings": {"812": "Haneyasumi", "903": ""}},
    )
    assert parse_audit_reply(reply, {812, 903}) == AuditReply(
        True, "Haneyasumi", "A mountain.", "location", {812: "Haneyasumi", 903: ""}
    )


def test_parse_drops_renderings_for_ids_it_was_not_sent():
    reply = Reply("A", "n", {"renderings": {"812": " A ", "999": "B", "x": "C", "813": 5}})
    assert parse_audit_reply(reply, {812}).renderings == {812: "A"}


def test_a_dash_or_false_is_term_is_not_a_term():
    dash = parse_audit_reply(Reply("-", "Ordinary.", {}), set())
    assert (dash.is_term, dash.english) == (False, "")
    false = parse_audit_reply(Reply("Foo", "n", {"is_term": False}), set())
    assert false.is_term is False
    assert parse_audit_reply(Reply("Foo", "n", {}), set()).is_term is True


def test_an_unknown_category_is_other_and_the_note_is_cut_to_300():
    reply = parse_audit_reply(Reply("Foo", "x" * 400, {"category": "weird"}), set())
    assert reply.category == "other"
    assert len(reply.note) == 300


def test_no_reply_is_none():
    assert parse_audit_reply(None, set()) is None


def test_the_audit_prompt_says_what_a_common_word_is():
    assert "casual way to refer to someone" in AUDIT_SYSTEM
    assert "holiday" in AUDIT_SYSTEM


def test_the_audit_prompt_lists_person():
    assert '"other", "person".' in AUDIT_SYSTEM
    assert '"person" is a person\'s name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.' in AUDIT_SYSTEM
