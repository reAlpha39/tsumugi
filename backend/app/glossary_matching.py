"""Occurrence matching for glossary terms: `source_mentioned` is shared by prompts and QC, `target_mentioned` is QC only."""

from collections.abc import Iterable
import re


def source_mentioned(
    text: str, source: str, exclusions: Iterable[str] = (), longer_terms: Iterable[str] = ()
) -> bool:
    if not source or source not in text:
        return False
    covered = []
    for phrase in {*exclusions, *longer_terms}:
        if len(phrase) <= len(source) or source not in phrase:
            continue
        # Lookahead includes overlapping phrases instead of losing the second occurrence.
        covered.extend((m.start(), m.start() + len(phrase)) for m in re.finditer(f"(?={re.escape(phrase)})", text))
    return any(
        not any(left <= m.start() and m.start() + len(source) <= right for left, right in covered)
        for m in re.finditer(f"(?={re.escape(source)})", text)
    )


# Shorter words match exactly: "Mr." must not match "Mrs.", "us" must not match "uses".
MIN_PLURAL_LETTERS = 3


def _word_pattern(word: str) -> str:
    if len(word) < MIN_PLURAL_LETTERS:
        return re.escape(word)
    # y -> ies only after a consonant ("family", not "day").
    if len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
        return re.escape(word[:-1]) + "(?:y|ies)"
    return re.escape(word) + "(?:s|es)?"


def target_mentioned(text: str, target: str) -> bool:
    """Whole-term match of an English target, each word allowed a regular plural."""
    if not target:
        return False
    parts = re.split(r"([^\W\d_]+)", target.casefold())
    # Odd indexes are the letter runs; the rest is punctuation and spaces, kept literally.
    pattern = "".join(_word_pattern(p) if i % 2 else re.escape(p) for i, p in enumerate(parts))
    return bool(re.search(rf"(?<!\w){pattern}(?!\w)", text.casefold()))
