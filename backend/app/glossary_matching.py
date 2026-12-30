"""Occurrence matching for glossary terms: `source_mentioned` is shared by prompts and QC, `target_mentioned` is QC only."""

from collections.abc import Iterable
from functools import lru_cache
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


# Derived forms only on longer words: "use" must not match "used", "art" must not match "artist".
MIN_DERIVED_LETTERS = 4
SUFFIXES = ("ed", "ing", "er", "ers", "al", "ial", "able", "ible", "ly")
# er, al and ly on a four-letter word mostly make another word ("wander", "signal", "later"), so they wait for five.
MIN_LONG_SUFFIX_LETTERS = 5
_SHORT_WORD_SUFFIXES = ("ed", "ing", "able", "ible")
_DOUBLING_SUFFIXES = ("ed", "ing", "er")
_VOWELS = "aeiou"


def _plural_pattern(word: str) -> str:
    # y -> ies only after a consonant ("family", not "day").
    if len(word) > 1 and word.endswith("y") and word[-2] not in _VOWELS:
        return re.escape(word[:-1]) + "(?:y|ies)"
    return re.escape(word) + "(?:s|es)?"


def _derived_forms(word: str) -> list[str]:
    """Regular derived forms: a suffix, a silent e dropped before a vowel suffix, a final consonant doubled."""
    suffixes = SUFFIXES if len(word) >= MIN_LONG_SUFFIX_LETTERS else _SHORT_WORD_SUFFIXES
    forms = [word + s for s in suffixes]
    if word.endswith("e"):
        forms += [word + "d", *(word[:-1] + s for s in suffixes if s[0] in _VOWELS)]
    a, b, c = word[-3:]
    if a not in _VOWELS and b in _VOWELS and c not in _VOWELS + "wxy":
        forms += [word + c + s for s in _DOUBLING_SUFFIXES if s in suffixes]
    return forms


def _word_pattern(word: str) -> str:
    if len(word) < MIN_PLURAL_LETTERS:
        return re.escape(word)
    plural = _plural_pattern(word)
    if len(word) < MIN_DERIVED_LETTERS:
        return plural
    derived = "|".join(re.escape(f) for f in sorted(set(_derived_forms(word)), key=len, reverse=True))
    return f"(?:{derived}|{plural})"


# "a sports or culture festival" holds "sports festival": "and"/"or" and one or two other words before the last word.
_COORDINATION = r"\s+(?:and|or)(?:\s+[^\W\d_]+){1,2}\s+"


def target_mentioned(text: str, target: str, *, hyphen_optional: bool = False) -> bool:
    """Whole-term match of an English target, each word allowed a regular plural or a derived form; a target of
    two or more space-separated words also matches across a coordination before its last word. With
    `hyphen_optional`, a hyphenated target also matches its exact hyphen-free spelling ("Onee-san", "oneesan")."""
    if not target:
        return False
    return bool(_target_regex(target, hyphen_optional).search(text.casefold()))


# QC checks every glossary form against every translated line; building the pattern each time took most of a
# 30,000-line re-check (re's own cache only saves the compile, not the escaping).
@lru_cache(maxsize=4096)
def _target_regex(target: str, hyphen_optional: bool = False) -> re.Pattern[str]:
    parts = re.split(r"([^\W\d_]+)", target.casefold())
    # Odd indexes are the letter runs; the rest is punctuation and spaces, kept literally.
    pattern = [_word_pattern(p) if i % 2 else re.escape(p) for i, p in enumerate(parts)]
    if len(parts) >= 5 and parts[-3].isspace():
        pattern[-3] = f"(?:{pattern[-3]}|{_COORDINATION})"
    whole = r"(?<!\w)"
    # A suffix ("-nee-san") hangs on the name before it, so only a target that opens with a letter needs a word start.
    body = (whole if re.match(r"\w", target) else "") + "".join(pattern)
    if hyphen_optional and "-" in target and target.replace("-", "").strip():  # not an empty joined spelling
        body = f"(?:{body}|{whole}{re.escape(target.casefold().replace('-', ''))})"
    return re.compile(rf"{body}(?!\w)")
