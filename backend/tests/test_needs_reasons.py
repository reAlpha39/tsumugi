import pytest

from app.needs_reasons import (
    GROUP_LABELS,
    REASON_GROUPS,
    group_counts,
    line_groups,
    reason_group,
)


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Flag", "flag"),
        ("Blocked by prompt filter", "blocked"),
        ("Sent back", "sent-back"),
        ("Invalid reply", "invalid-reply"),
        ("Review failed", "review-failed"),
        ("Fluency failed", "fluency-failed"),
        ("Runner error", "runner-error"),
        ("Missing voice tag", "tag-problem"),
        ("Extra l tag", "tag-problem"),
        ("Unknown placeholder", "tag-problem"),
        ("Malformed tag", "tag-problem"),
        ("Encoding", "encoding"),
        ("Japanese left", "japanese-left"),
        ("Punctuation", "punctuation"),
        ("Missing symbol", "missing-symbol"),
        ("Too long for box", "too-long"),
        ("Glossary", "glossary"),
        ("Empty translation", "empty-translation"),
        ("Orphaned", "orphaned"),
        ("Re-import needed", "reimport-needed"),
        ("Translation is empty", None),
        ("Missing tag", None),
        ("", None),
    ],
)
def test_reason_group(label, expected):
    assert reason_group(label) == expected


def test_line_groups():
    assert line_groups(["Missing voice tag", "Extra l tag", "Flag"]) == {"tag-problem", "flag"}
    assert line_groups(["???"]) == set()


def test_group_counts():
    labels_by_line = {
        1: ["Flag"],
        2: ["Flag", "Orphaned"],
        3: ["Orphaned"],
        4: ["Missing a tag", "Extra b tag"],
    }
    assert group_counts(labels_by_line) == [
        {"key": "flag", "label": "Flag", "count": 2},
        {"key": "orphaned", "label": "Orphaned", "count": 2},
        {"key": "tag-problem", "label": "Tag problem", "count": 1},
    ]
    assert group_counts({}) == []


def test_reason_groups_order_and_labels():
    expected_keys = [
        "flag",
        "blocked",
        "sent-back",
        "invalid-reply",
        "review-failed",
        "fluency-failed",
        "runner-error",
        "not-copied",
        "tag-problem",
        "japanese-left",
        "punctuation",
        "missing-symbol",
        "encoding",
        "too-long",
        "glossary",
        "empty-translation",
        "orphaned",
        "reimport-needed",
    ]
    assert [k for k, _ in REASON_GROUPS] == expected_keys
    assert GROUP_LABELS == dict(REASON_GROUPS)
