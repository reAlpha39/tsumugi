import pytest

from app.db.models import Line
from app.translation.audit import (
    AuditReply,
    AuditSample,
    AuditTerm,
    collect_audit,
    decide,
    group_renderings,
    audit_proposal,
)
from app.translation.runners import Reply


@pytest.mark.parametrize(
    "is_term,sizes,found,term_lines,expected",
    [
        (False, [3], 3, 3, "not_term"),
        (True, [], 0, 3, "not_found"),
        (True, [3], 3, 3, "consistent"),
        (True, [1], 1, 2, "not_found"),
        (True, [3], 3, 4, "consistent"),
        (True, [3], 3, 5, "not_found"),
        (True, [3, 1], 4, 4, "majority"),
        (True, [4, 2], 6, 6, "majority"),
        (True, [3, 2], 5, 5, "no_majority"),
        (True, [2, 2], 4, 4, "no_majority"),
        (True, [6, 4], 9, 9, "no_majority"),
        (True, [3, 1], 4, 6, "majority"),
        (True, [3, 1], 4, 7, "not_found"),
        (True, [2, 2], 4, 7, "no_majority"),
    ],
)
def test_decide(is_term, sizes, found, term_lines, expected):
    assert decide(is_term, sizes, found, term_lines) == expected


def shape(groups):
    return [(g.spelling, g.line_ids) for g in groups]


def test_three_lines_against_one_is_a_majority_for_the_three():
    english = {1: "Go to Haneyasumi.", 2: "Haneyasumi is far.", 3: "At Haneyasumi.", 4: "Hayasume again."}
    groups = group_renderings({1: "Haneyasumi", 2: "Haneyasumi", 3: "Haneyasumi", 4: "Hayasume"}, english)
    assert shape(groups) == [("Haneyasumi", (1, 2, 3)), ("Hayasume", (4,))]


def test_case_differences_are_one_group_spelled_as_most_lines_spell_it():
    english = {1: "to haneyasumi", 2: "Haneyasumi is far.", 3: "At Haneyasumi."}
    groups = group_renderings({1: "haneyasumi", 2: "Haneyasumi", 3: "Haneyasumi"}, english)
    assert shape(groups) == [("Haneyasumi", (1, 2, 3))]
    assert groups[0].spellings == ("Haneyasumi", "haneyasumi")


def test_a_rendering_is_read_in_the_lines_own_case():
    groups = group_renderings({1: "haneyasumi"}, {1: "At HANEYASUMI."})
    assert shape(groups) == [("HANEYASUMI", (1,))]


def test_a_plural_joins_its_singular_and_the_singular_is_the_head():
    english = {1: "A magic tool.", 2: "Two magic tools.", 3: "The magic tools work."}
    groups = group_renderings({1: "magic tool", 2: "magic tools", 3: "magic tools"}, english)
    assert shape(groups) == [("magic tool", (1, 2, 3))]
    assert groups[0].spellings == ("magic tools", "magic tool")


def test_a_line_holding_a_longer_phrase_belongs_to_that_group_only():
    english = {1: "Mt. Haneyasumi rises.", 2: "Up Mt. Haneyasumi.", 3: "Haneyasumi."}
    groups = group_renderings({1: "Mt. Haneyasumi", 2: "Mt. Haneyasumi", 3: "Haneyasumi"}, english)
    assert shape(groups) == [("Mt. Haneyasumi", (1, 2)), ("Haneyasumi", (3,))]


def sports_day():
    """体育祭 on dc5fl: "sports" sat inside both longer renderings, so it covered all 16 lines."""
    english = {i: "The sports festival is near." for i in range(1, 12)}
    english |= {i: "It is Sports Day." for i in range(12, 16)}
    english[16] = "We do sports."
    renderings = {1: "sports festival", 2: "sports festival", 12: "Sports Day", 13: "Sports Day", 16: "sports"}
    return renderings, english


def test_a_shorter_rendering_inside_longer_ones_keeps_only_the_lines_that_hold_it_alone():
    groups = group_renderings(*sports_day())
    assert shape(groups) == [
        ("sports festival", tuple(range(1, 12))), ("Sports Day", (12, 13, 14, 15)), ("sports", (16,)),
    ]


def test_the_sports_day_term_is_a_majority_for_sports_festival_not_consistent():
    renderings, english = sports_day()
    t = AuditTerm("体育祭", tuple(english), (AuditSample(1, "体育祭", english[1], None, None),))
    p = audit_proposal(7, t, AuditReply(True, "sports festival", "", "concept", renderings), english)
    assert p.payload["decision"] == "majority"
    assert p.payload["english"] == "sports festival"
    assert [(g["spelling"], g["count"]) for g in p.payload["groups"]] == [
        ("sports festival", 11), ("Sports Day", 4), ("sports", 1),
    ]
    assert p.payload["not_found"] == []


def test_a_shared_word_in_two_renderings_is_not_one_consistent_group():
    """美人喫茶 on dc5fl: "cafe" alone, "bijin cafe" and "beauty cafe"."""
    english = {1: "A cafe.", 2: "The bijin cafe.", 3: "The bijin cafe again.", 4: "A beauty cafe."}
    renderings = {1: "cafe", 2: "bijin cafe", 3: "bijin cafe", 4: "beauty cafe"}
    groups = group_renderings(renderings, english)
    assert shape(groups) == [("bijin cafe", (2, 3)), ("beauty cafe", (4,)), ("cafe", (1,))]
    t = AuditTerm("美人喫茶", (1, 2, 3, 4), (AuditSample(1, "美人喫茶", english[1], None, None),))
    p = audit_proposal(7, t, AuditReply(True, "bijin cafe", "", "location", renderings), english)
    assert p.payload["decision"] == "no_majority"


def test_a_lone_spelling_is_still_consistent():
    english = {1: "Go to Haneyasumi.", 2: "Haneyasumi is far.", 3: "At haneyasumi."}
    t = AuditTerm("羽休山", (1, 2, 3), (AuditSample(1, "羽休山", english[1], None, None),))
    p = audit_proposal(7, t, AuditReply(True, "Haneyasumi", "", "location", {1: "Haneyasumi"}), english)
    assert p.payload["decision"] == "consistent"
    assert p.payload["groups"] == [{"spelling": "Haneyasumi", "spellings": ["Haneyasumi"], "count": 3, "line_ids": [1, 2, 3]}]


def test_a_rendering_not_in_the_english_is_dropped():
    english = {1: "Go to Haneyasumi.", 2: "Haneyasumi is far."}
    groups = group_renderings({1: "Hayasume", 2: "Haneyasumi"}, english)
    assert shape(groups) == [("Haneyasumi", (1, 2))]


def test_a_rendering_found_only_inside_a_longer_word_does_not_cover_its_line():
    english = {1: "Haneyasumi.", 2: "Haneyasumi.", 3: "Haneyasumiyama."}
    groups = group_renderings({1: "Haneyasumi", 2: "Haneyasumi", 3: "Haneyasumi"}, english)
    assert shape(groups) == [("Haneyasumi", (1, 2))]


def test_a_group_no_line_passes_is_dropped():
    assert group_renderings({3: "Haneyasumi"}, {3: "Haneyasumiyama."}) == []


def test_lines_outside_the_sample_are_checked_too():
    english = {i: "Haneyasumi is here." for i in range(1, 15)}
    groups = group_renderings({i: "Haneyasumi" for i in range(1, 13)}, english)
    assert shape(groups) == [("Haneyasumi", tuple(range(1, 15)))]


def test_an_empty_rendering_is_skipped():
    assert group_renderings({1: ""}, {1: "Haneyasumi."}) == []


SOURCES = {1: "羽休山へ", 2: "羽休山は", 3: "羽休山に", 4: "羽休山で"}
ENGLISH = {1: "Go to Haneyasumi.", 2: "Haneyasumi is far.", 3: "At Haneyasumi.", 4: "Hayasume again."}
RENDERINGS = {1: "Haneyasumi", 2: "Haneyasumi", 3: "Haneyasumi", 4: "Hayasume"}


def term():
    samples = tuple(AuditSample(i, SOURCES[i], ENGLISH[i], None, None) for i in (1, 2, 3, 4))
    return AuditTerm("羽休山", (1, 2, 3, 4), samples)


def test_a_proposal_stores_its_evidence():
    reply = AuditReply(True, "Haneyasumi", "A mountain.", "location", RENDERINGS)
    p = audit_proposal(7, term(), reply, ENGLISH)
    assert (p.kind, p.key, p.status, p.job_id, p.note) == ("audit", "羽休山", "pending", 7, "A mountain.")
    assert p.payload == {
        "english": "Haneyasumi",
        "category": "location",
        "entry_note": "",
        "kind": "fixed",
        "suggested": "Haneyasumi",
        "decision": "majority",
        "groups": [
            {"spelling": "Haneyasumi", "spellings": ["Haneyasumi"], "count": 3, "line_ids": [1, 2, 3]},
            {"spelling": "Hayasume", "spellings": ["Hayasume"], "count": 1, "line_ids": [4]},
        ],
        "not_found": [],
        "short_forms": [],
        "term_lines": 4,
        "sample_line_ids": [1, 2, 3, 4],
    }


def test_not_a_term_is_declined_with_its_groups_kept():
    reply = AuditReply(False, "", "An ordinary word.", "other", RENDERINGS)
    p = audit_proposal(7, term(), reply, ENGLISH)
    assert p.status == "declined"
    assert p.payload["decision"] == "not_term"
    assert p.payload["suggested"] == ""
    assert [g["spelling"] for g in p.payload["groups"]] == ["Haneyasumi", "Hayasume"]


def test_the_model_english_is_only_a_suggestion():
    reply = AuditReply(True, "Haneyasumi Mountain", "", "location", RENDERINGS)
    p = audit_proposal(7, term(), reply, ENGLISH)
    assert p.payload["suggested"] == "Haneyasumi Mountain"
    assert p.payload["english"] == "Haneyasumi"


def test_an_empty_suggestion_leaves_the_english_from_the_groups():
    p = audit_proposal(7, term(), AuditReply(True, "", "", "location", RENDERINGS), ENGLISH)
    assert (p.payload["suggested"], p.payload["english"]) == ("", "Haneyasumi")


def test_uncovered_lines_are_listed_and_no_group_means_empty_english():
    english = {1: "Somewhere.", 2: "Elsewhere."}
    t = AuditTerm("羽休山", (1, 2), (AuditSample(1, "羽休山", "Somewhere.", None, None),))
    p = audit_proposal(7, t, AuditReply(True, "X", "", "other", {1: "Somewhere"}), english)
    assert p.payload["english"] == "Somewhere"
    assert p.payload["not_found"] == [2]
    p = audit_proposal(7, t, AuditReply(True, "X", "", "other", {}), english)
    assert (p.payload["english"], p.payload["groups"], p.payload["decision"]) == ("", [], "not_found")
    assert p.payload["not_found"] == [1, 2]


def test_collect_skips_a_term_with_no_usable_reply():
    first, second = term(), AuditTerm("秋祭", (5, 6), (AuditSample(5, "秋祭", "Autumn festival.", None, None),))
    by_id = {i: Line(id=i, translation=ENGLISH[i]) for i in ENGLISH}
    by_id[5] = Line(id=5, translation="The Autumn festival.")
    by_id[6] = Line(id=6, translation="An autumn festival.")
    reply = Reply(
        text="Haneyasumi",
        extra={"is_term": True, "renderings": {str(k): v for k, v in RENDERINGS.items()}, "category": "location"},
        note="A mountain.",
    )
    proposals = collect_audit(3, [first, second], {1: reply}, by_id)
    assert [p.key for p in proposals] == ["羽休山"]
    assert proposals[0].payload["decision"] == "majority"
    assert proposals[0].job_id == 3
    assert proposals[0].payload["category"] == "location"


@pytest.mark.parametrize("possessive", ["Kougen-san's", "Kougen-san’s", "Kougen-san'"])
def test_a_possessive_joins_its_name(possessive):
    """恒玄さん on dc5fl: the possessive was its own group."""
    english = {1: "Kougen-san said so.", 2: "Ask Kougen-san.", 3: f"It is {possessive} room."}
    groups = group_renderings({1: "Kougen-san", 2: "Kougen-san", 3: possessive}, english)
    assert shape(groups) == [("Kougen-san", (1, 2, 3))]


def test_a_possessive_on_the_last_word_joins_the_phrase():
    """分家 on dc5fl: "branch family's" was its own group."""
    english = {1: "The branch family came.", 2: "A branch family.", 3: "The branch family's head."}
    groups = group_renderings({1: "branch family", 2: "branch family", 3: "branch family's"}, english)
    assert shape(groups) == [("branch family", (1, 2, 3))]


def mainland():
    """本島 on dc5fl: the entry kept "the mainland" and QC refused "mainlanders" (#9355)."""
    english = {1: "Off to the mainland.", 2: "The mainland is far.", 3: "Back on mainland soil.", 4: "Some mainlanders came."}
    english[5] = "Leaving the mainland."
    renderings = {1: "the mainland", 2: "The mainland", 3: "mainland", 4: "mainlanders", 5: "the mainland"}
    term = AuditTerm("本島", tuple(english), (AuditSample(1, "本島", english[1], None, None),))
    return term, renderings, english


def test_the_entry_drops_a_leading_article_and_keeps_every_line():
    term, renderings, english = mainland()
    p = audit_proposal(7, term, AuditReply(True, "the mainland", "", "location", renderings), english)
    assert p.payload["english"] == "mainland"
    assert [(g["spelling"], g["line_ids"]) for g in p.payload["groups"]] == [("mainland", [1, 2, 3, 4, 5])]
    assert p.payload["decision"] == "consistent"


def test_a_line_saying_mainlanders_passes_qc_against_the_entry():
    from app.qc.rules import GLOSSARY_CONSISTENCY, GlossaryTerm, QcEnv, run_qc
    from tests.fixtures import SAMPLE_CONFIG
    term, renderings, english = mainland()
    p = audit_proposal(7, term, AuditReply(True, "the mainland", "", "location", renderings), english)
    issues = run_qc("本島の人", english[4], SAMPLE_CONFIG, [], QcEnv(glossary=(GlossaryTerm("本島", p.payload["english"]),)))
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)


@pytest.mark.parametrize("rendering,expected", [
    ("An Otohime shrine", "Otohime shrine"),
    ("a branch family", "branch family"),
    ("Lord of the Isles", "Lord of the Isles"),
    ("Theodore", "Theodore"),
    ("Another Day", "Another Day"),
])
def test_only_a_leading_article_word_is_dropped(rendering, expected):
    groups = group_renderings({1: rendering}, {1: f"See {rendering} now."})
    assert shape(groups) == [(expected, (1,))]


def ikkun():
    """いっくん on dc5fl (third check, #5): the model gave "your" as a line's rendering, so "your grandma" counted
    as a minority spelling, "Ikkun" was accepted and the line was sent back."""
    english = {i: f"Ikkun, line {i}." for i in range(1, 5)}
    english[5] = "Even your grandma is involved."
    renderings = {1: "Ikkun", 2: "Ikkun", 3: "Ikkun", 4: "Ikkun", 5: "your"}
    term = AuditTerm("いっくん", tuple(english), (AuditSample(1, "いっくん", english[1], None, None),))
    return term, renderings, english


def test_a_pronoun_rendering_leaves_its_line_not_found():
    term, renderings, english = ikkun()
    p = audit_proposal(7, term, AuditReply(True, "Ikkun", "", "person", renderings), english)
    assert [(g["spelling"], g["line_ids"]) for g in p.payload["groups"]] == [("Ikkun", [1, 2, 3, 4])]
    assert p.payload["not_found"] == [5]


@pytest.mark.parametrize("pronoun", ["your", "You", "her", "him", "his", "them", "their", "yourself", "my", "it's"])
def test_a_rendering_that_is_only_a_pronoun_makes_no_group(pronoun):
    assert group_renderings({1: pronoun}, {1: f"Ask {pronoun} now."}) == []


@pytest.mark.parametrize("phrase", ["This one", "this one's", "that one", "you guys", "You all", "y'all", "yours truly"])
def test_a_self_reference_outside_the_pronouns_makes_no_group(phrase):
    """Seventh check's deferred minor: "This one" and "you guys" grouped as if they spelled the term."""
    assert group_renderings({1: phrase}, {1: f"Ask {phrase} now."}) == []


@pytest.mark.parametrize("rendering", ["Your Highness", "Hermione", "Itsuki", "Her Majesty", "Guy", "One"])
def test_a_rendering_with_more_than_a_pronoun_still_groups(rendering):
    assert shape(group_renderings({1: rendering}, {1: f"Ask {rendering} now."})) == [(rendering, (1,))]


def test_a_leading_possessive_before_a_common_word_is_dropped_like_an_article():
    """弟くん on dc5fl (fifth check): "Your little brother" and "our little brother" were their own groups."""
    english = {1: "My little brother is here.", 2: "Your little brother came.", 3: "Our little brother left."}
    english[4] = "The little brother sleeps."
    renderings = {1: "little brother", 2: "Your little brother", 3: "our little brother", 4: "little brother"}
    assert shape(group_renderings(renderings, english)) == [("little brother", (1, 2, 3, 4))]


@pytest.mark.parametrize("title", ["Your Highness", "His Majesty", "Her Grace"])
def test_a_possessive_title_keeps_its_pronoun(title):
    assert shape(group_renderings({1: title}, {1: f"Yes, {title}."})) == [(title, (1,))]


def dashimaki(short: str = "Dashimaki"):
    """出汁巻 on dc5fl (sixth check, #2514): one excited line clips "dashimaki tamago" to "Dashimaki"; the Judge
    accepted the majority and the line was sent back, though both assessors call it correct."""
    english = {i: f"The dashimaki tamago is ready, line {i}." for i in range(1, 5)}
    english[5] = f"{short}! Look at it!"
    renderings = {1: "dashimaki tamago", 2: "dashimaki tamago", 3: "dashimaki tamago", 4: "dashimaki tamago", 5: short}
    term = AuditTerm("出汁巻", tuple(english), (AuditSample(1, "出汁巻", english[1], None, None),))
    return term, renderings, english


def test_a_short_form_of_the_main_rendering_is_named_and_keeps_its_decision():
    """A clip can drop meaning ("student council" of "student council president"), so the proposal keeps its own
    decision and names its short forms; the job leaves it for the owner (review of e18f36a)."""
    term, renderings, english = dashimaki()
    p = audit_proposal(7, term, AuditReply(True, "dashimaki tamago", "", "item", renderings), english)
    assert [(g["spelling"], g["line_ids"]) for g in p.payload["groups"]] == [
        ("dashimaki tamago", [1, 2, 3, 4]), ("Dashimaki", [5]),
    ]
    assert (p.payload["decision"], p.payload["kind"], p.payload["short_forms"]) == ("majority", "fixed", ["Dashimaki"])


def test_a_possessive_short_form_counts_too():
    """バレンタイン (third check): "Valentine's" against "Valentine's Day"."""
    english = {i: f"Valentine's Day is close, line {i}." for i in range(1, 5)}
    english[5] = "Chocolate for Valentine's."
    renderings = {1: "Valentine's Day", 2: "Valentine's Day", 3: "Valentine's Day", 4: "Valentine's Day", 5: "Valentine's"}
    term = AuditTerm("バレンタイン", tuple(english), (AuditSample(1, "バレンタイン", english[1], None, None),))
    p = audit_proposal(7, term, AuditReply(True, "Valentine's Day", "", "event", renderings), english)
    assert p.payload["short_forms"] == ["Valentine's"]


@pytest.mark.parametrize("other", ["rolled omelet", "Tamago", "dashimaki tamago roll"])
def test_a_rendering_that_is_not_a_leading_short_form_names_none(other):
    term, renderings, english = dashimaki(other)
    p = audit_proposal(7, term, AuditReply(True, "dashimaki tamago", "", "item", renderings), english)
    assert (p.payload["decision"], p.payload["short_forms"]) == ("majority", [])


def test_a_short_form_beside_another_rendering_names_none():
    term, renderings, english = dashimaki()
    english[6], renderings[6] = "A rolled omelet.", "rolled omelet"
    term = AuditTerm("出汁巻", tuple(english), term.samples)
    assert audit_proposal(7, term, AuditReply(True, "x", "", "item", renderings), english).payload["short_forms"] == []


@pytest.mark.parametrize("phrase", ["my lady", "my lord", "your highness", "your majesty", "your grace", "my liege"])
def test_a_lowercase_possessive_address_keeps_its_pronoun(phrase):
    """お嬢様 as "Yes, my lady.": dropping "my" would make the entry "lady" (review of 6a091b7)."""
    assert shape(group_renderings({1: phrase}, {1: f"Yes, {phrase}."})) == [(phrase, (1,))]
