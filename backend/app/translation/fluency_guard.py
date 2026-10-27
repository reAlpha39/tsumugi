"""Cultural guard for the fluency stage (M3b).

Pure function module that verifies a fluency rewrite does not drop:
- [[Tn]] placeholders present in the draft
- glossary target terms present in the draft
- honorific suffix pairs present in the draft
- standalone honorific bare words present in the draft (when enabled)
"""

from collections import Counter
from collections.abc import Iterable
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
_TOKEN_RE = re.compile(r"[\w'-]+")


@dataclass(frozen=True)
class GuardResult:
    dropped: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.dropped


def _normalize_hyphens(text: str) -> str:
    return text.replace("\u2010", "-").replace("\u2011", "-")


def _extract_honorifics(
    text: str, *, standalone_honorifics: bool
) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Extract honorific pairs and standalone honorific words from text.

    Returns:
        pairs: dict mapping (host_lower, suffix_lower) -> display_string (e.g. "Mika-san")
        standalone: dict mapping word_lower -> display_string (e.g. "Senpai")
    """
    pairs: dict[tuple[str, str], str] = {}
    standalone: dict[str, str] = {}

    for raw_token in _TOKEN_RE.findall(text):
        token = raw_token.strip("'")
        if not token:
            continue
        if "-" in token:
            parts = token.split("-")
            for i in range(1, len(parts)):
                host = parts[i - 1].strip("'")
                suffix = parts[i].strip("'")
                suffix_lower = suffix.lower()
                if suffix_lower in HONORIFIC_SUFFIXES and sum(c.isalpha() for c in host) >= 2:
                    key = (host.lower(), suffix_lower)
                    if key not in pairs:
                        pairs[key] = f"{host}-{suffix}"
        elif standalone_honorifics:
            word_lower = token.lower()
            if word_lower in STANDALONE_HONORIFICS:
                if word_lower not in standalone:
                    standalone[word_lower] = token

    return pairs, standalone


def check_rewrite(
    draft: str,
    rewrite: str,
    glossary_targets: Iterable[str],
    *,
    standalone_honorifics: bool,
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
    norm_draft = _normalize_hyphens(draft)
    norm_rewrite = _normalize_hyphens(rewrite)

    dropped: list[str] = []

    # 1. Placeholders ([[T\d+]])
    draft_placeholders = Counter(_PLACEHOLDER_RE.findall(norm_draft))
    rewrite_placeholders = Counter(_PLACEHOLDER_RE.findall(norm_rewrite))
    dropped_placeholders = draft_placeholders - rewrite_placeholders
    for ph in sorted(dropped_placeholders.elements()):
        dropped.append(f"placeholder {ph}")

    # 2. Glossary target terms
    seen_terms: set[str] = set()
    for raw_term in glossary_targets:
        norm_term = _normalize_hyphens(raw_term).strip()
        if not norm_term or norm_term in seen_terms:
            continue
        seen_terms.add(norm_term)

        flags = 0 if norm_term[0].isupper() else re.IGNORECASE
        pattern = rf"(?<!\w){re.escape(norm_term)}(?!\w)"
        regex = re.compile(pattern, flags)

        if regex.search(norm_draft) and not regex.search(norm_rewrite):
            dropped.append(f"glossary term {norm_term}")

    # 3. Honorific pairs and standalone words
    draft_pairs, draft_standalone = _extract_honorifics(
        norm_draft, standalone_honorifics=standalone_honorifics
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
