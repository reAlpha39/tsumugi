"""Reason groups and counts for the Triage queue and reason filter."""

from collections import Counter
from collections.abc import Iterable, Mapping
import re

SENT_BACK_STAGE = "spot-check"
GLOSSARY_GROUP = "glossary"

REASON_GROUPS: tuple[tuple[str, str], ...] = (
    ("flag", "Flag"),
    ("blocked", "Blocked by prompt filter"),
    ("sent-back", "Sent back"),
    ("invalid-reply", "Invalid reply"),
    ("review-failed", "Review failed"),
    ("fluency-failed", "Fluency failed"),
    ("runner-error", "Runner error"),
    ("not-copied", "Not copied"),
    ("tag-problem", "Tag problem"),
    ("japanese-left", "Japanese left"),
    ("punctuation", "Punctuation"),
    ("missing-symbol", "Missing symbol"),
    ("encoding", "Encoding"),
    ("too-long", "Too long for box"),
    (GLOSSARY_GROUP, "Glossary"),
    ("empty-translation", "Empty translation"),
    ("orphaned", "Orphaned"),
    ("reimport-needed", "Re-import needed"),
)
GROUP_LABELS: dict[str, str] = dict(REASON_GROUPS)
_LABEL_TO_GROUP: dict[str, str] = {label: key for key, label in REASON_GROUPS}
_TAG_LABEL = re.compile(r"^(Missing|Extra) \S+ tag$")
_TAG_PREFIXES = ("Unknown placeholder", "Malformed tag", "Untranslated game macro")
_ORDER_INDEX: dict[str, int] = {key: i for i, (key, _) in enumerate(REASON_GROUPS)}


def reason_group(label: str) -> str | None:
    """Map a reason label produced by _reasons to its reason group key, or None."""
    if label in _LABEL_TO_GROUP:
        return _LABEL_TO_GROUP[label]
    if label in _TAG_PREFIXES or bool(_TAG_LABEL.match(label)):
        return "tag-problem"
    return None


def line_groups(labels: Iterable[str]) -> set[str]:
    """Return all unique reason group keys corresponding to the given reason labels."""
    return {g for label in labels if (g := reason_group(label)) is not None}


def group_counts(labels_by_line: Mapping[int, Iterable[str]]) -> list[dict]:
    """Count reason groups across lines.

    Each line counts at most once per group. Only counts above 0 are included,
    sorted by count descending, with ties broken by the spec's REASON_GROUPS order.
    """
    counter: Counter[str] = Counter()
    for labels in labels_by_line.values():
        for group in line_groups(labels):
            counter[group] += 1

    ranked_keys = sorted(
        (k for k, count in counter.items() if count > 0),
        key=lambda k: (-counter[k], _ORDER_INDEX[k]),
    )
    return [{"key": k, "label": GROUP_LABELS[k], "count": counter[k]} for k in ranked_keys]
