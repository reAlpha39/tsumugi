"""Occurrence matching shared by glossary prompts and deterministic QC."""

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


def target_mentioned(text: str, target: str) -> bool:
    return bool(target and re.search(rf"(?<!\w){re.escape(target.casefold())}(?!\w)", text.casefold()))
