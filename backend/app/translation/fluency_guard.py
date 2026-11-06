"""Cultural guard for the fluency stage (M3b).

Pure function module that verifies a fluency rewrite does not drop:
- [[Tn]] placeholders present in the draft
- glossary target terms present in the draft
- honorific suffix pairs present in the draft
- standalone honorific bare words present in the draft (when enabled)
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import re

HONORIFIC_SUFFIXES: tuple[str, ...] = (
    "san",
    "kun",
    "chan",
    "sama",
    "senpai",
    "sensei",
    "dono",
    "nee",
    "nii",
)

STANDALONE_HONORIFICS: tuple[str, ...] = (
    "senpai",
    "sensei",
    "sama",
    "dono",
)

_PLACEHOLDER_RE = re.compile(r"\[\[T\d+\]\]")
_TOKEN_RE = re.compile(r"\w+(?:-\w+)*")  # a word or a hyphenated chain; an apostrophe ends a token


@dataclass(frozen=True)
class GuardResult:
    dropped: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.dropped


def _normalize_hyphens(text: str) -> str:
    return text.replace("\u2010", "-").replace("\u2011", "-")


def _normalize(text: str) -> str:
    """Hyphen variants read as `-` and curly apostrophes as `'`, so one spelling matches another."""
    return _normalize_hyphens(text).replace("\u2018", "'").replace("\u2019", "'")


def _extract_honorifics(
    text: str, *, standalone_honorifics: bool, exempt_spans: Sequence[tuple[int, int]] = ()
) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Extract honorific pairs and standalone honorific words from text.

    Returns:
        pairs: dict mapping (host_lower, suffix_lower) -> display_string (e.g. "Mika-san")
        standalone: dict mapping word_lower -> display_string (e.g. "Senpai")
    """
    pairs: dict[tuple[str, str], str] = {}
    standalone: dict[str, str] = {}

    def exempt(start: int, end: int) -> bool:
        return any(left <= start and end <= right for left, right in exempt_spans)

    for match in _TOKEN_RE.finditer(text):
        parts = match.group().split("-")
        offsets = []
        offset = match.start()
        for part in parts:
            offsets.append(offset)
            offset += len(part) + 1
        suffix_indexes: set[int] = set()  # parts consumed as the suffix of a recognised pair
        for i in range(1, len(parts)):
            host = parts[i - 1]
            suffix = parts[i]
            suffix_lower = suffix.lower()
            if suffix_lower in HONORIFIC_SUFFIXES and sum(c.isalpha() for c in host) >= 2:
                suffix_indexes.add(i)
                key = (host.lower(), suffix_lower)
                if key not in pairs and not exempt(offsets[i - 1], offsets[i] + len(suffix)):
                    pairs[key] = f"{host}-{suffix}"
        if standalone_honorifics:
            for i, part in enumerate(parts):
                word_lower = part.lower()
                if (i not in suffix_indexes and word_lower in STANDALONE_HONORIFICS
                        and not exempt(offsets[i], offsets[i] + len(part))):
                    standalone.setdefault(word_lower, part)

    return pairs, standalone


def check_rewrite(
    draft: str,
    rewrite: str,
    glossary_targets: Iterable[str],
    *,
    standalone_honorifics: bool,
    form_groups: Sequence[tuple[str, ...]] = (),
) -> GuardResult:
    """Check whether a fluency rewrite drops placeholders, glossary terms, or honorifics.

    Args:
        draft: Masked view of the draft translation.
        rewrite: Masked view of the candidate fluency rewrite.
        glossary_targets: Iterable of glossary target terms to protect.
        standalone_honorifics: If True, bare standalone honorifics are also protected.

    Returns:
        GuardResult with tuple of readable dropped descriptions, and .ok property.
    """
    norm_draft = _normalize(draft)
    norm_rewrite = _normalize(rewrite)

    dropped: list[str] = []

    # 1. Placeholders ([[T\d+]])
    draft_placeholders = Counter(_PLACEHOLDER_RE.findall(norm_draft))
    rewrite_placeholders = Counter(_PLACEHOLDER_RE.findall(norm_rewrite))
    dropped_placeholders = draft_placeholders - rewrite_placeholders
    for ph in sorted(dropped_placeholders.elements()):
        dropped.append(f"placeholder {ph}")

    # 2. Fixed glossary targets and flexible groups
    exempt_spans: list[tuple[int, int]] = []
    seen_terms: set[str] = set()
    for raw_term in glossary_targets:
        norm_term = _normalize(raw_term).strip()
        if not norm_term or norm_term in seen_terms:
            continue
        seen_terms.add(norm_term)

        flags = 0 if norm_term[0].isupper() else re.IGNORECASE
        pattern = rf"(?<!\w){re.escape(norm_term)}(?!\w)"
        regex = re.compile(pattern, flags)

        if regex.search(norm_draft) and not regex.search(norm_rewrite):
            dropped.append(f"glossary term {norm_term}")

    for group in form_groups:
        found = tuple(
            term for term in group
            if (regex := _term_pattern(term)) and regex.search(norm_draft)
        )
        if not found:
            continue
        rewrite_forms = tuple(
            term for term in group
            if (regex := _term_pattern(term)) and regex.search(norm_rewrite)
        )
        if not rewrite_forms:
            dropped.append(f"glossary term {_normalize(found[0]).strip()}")
        else:
            for form in found:
                regex = _term_pattern(form)
                if regex and not regex.search(norm_rewrite):
                    exempt_spans.extend(match.span() for match in regex.finditer(norm_draft))

    # 3. Honorific pairs and standalone words
    # Exempt only honorific occurrences wholly inside a replaced form.
    draft_pairs, draft_standalone = _extract_honorifics(
        norm_draft, standalone_honorifics=standalone_honorifics, exempt_spans=exempt_spans
    )
    rewrite_pairs, rewrite_standalone = _extract_honorifics(
        norm_rewrite, standalone_honorifics=standalone_honorifics
    )

    # Pairs must be subset
    dropped_pair_keys = set(draft_pairs.keys()) - set(rewrite_pairs.keys())
    for pair_key in sorted(dropped_pair_keys):
        dropped.append(f"honorific {draft_pairs[pair_key]}")

    # Standalone bare words (compared by presence)
    if standalone_honorifics:
        dropped_standalone_keys = set(draft_standalone.keys()) - set(rewrite_standalone.keys())
        for word_key in sorted(dropped_standalone_keys):
            dropped.append(f"standalone honorific {draft_standalone[word_key]}")

    return GuardResult(dropped=tuple(dropped))


def _term_pattern(raw_term: str) -> re.Pattern[str] | None:
    """A flexible form in any case: its capital may only mark the sentence start it was recorded from."""
    term = _normalize(raw_term).strip()
    if not term:
        return None
    flags = re.IGNORECASE
    return re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", flags)
