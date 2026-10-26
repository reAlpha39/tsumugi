"""Candidate finder, samples and evidence for glossary preparation (spec 2.2)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import re

from app.characters import character_keys
from app.db.models import Character, Line
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import mask
from app.importer import ORPHANED
from app.translation.names import MIN_MENTION_KEY, plain_source

MIN_LINES = 5
CAP = 200
HONORIFICS = ("様", "ちゃん", "さん", "くん", "君", "先輩", "先生")
SAMPLES = 5
SAMPLES_TRANSLATED = 8
SAMPLES_BLOCKED = 3
SAMPLE_CUT = 70

_KATAKANA = re.compile(r"[ァ-ヴー]{3,}")
_KANJI = re.compile(r"[一-鿿々]{2,}")
_HONORIFICS_REGEX = "|".join(re.escape(h) for h in ("ちゃん", "さん", "くん", "君", "様", "先輩", "先生"))
_ADDRESS = re.compile(rf"([ぁ-ゖー]{{2,5}}|[ァ-ヴー]{{2,6}}|[一-鿿々]{{1,4}})((?:{_HONORIFICS_REGEX})+)")

_PATTERNS = (
    ("katakana", _KATAKANA),
    ("kanji", _KANJI),
    ("address", _ADDRESS),
)


@dataclass(frozen=True)
class Candidate:
    term: str
    kinds: tuple[str, ...]
    line_ids: tuple[int, ...]

    @property
    def count(self) -> int:
        return len(self.line_ids)


@dataclass(frozen=True)
class Sample:
    line_id: int
    source: str
    translation: str | None


def plain_text(line: Line, config: ParserConfig) -> str:
    """The plain source text with tags, ruby hints, U+3000 and newlines removed."""
    raw = line.source_raw or ""
    view = mask(raw, config).view
    plain = plain_source(view)
    return plain.replace("\u3000", "").replace("\r", "").replace("\n", "")


def name_keys(characters: Iterable[Character]) -> set[str]:
    """Character name parts of MIN_MENTION_KEY or more characters plus their joined forms."""
    keys: set[str] = set()
    for character in characters:
        for raw_key in character_keys(character):
            if not raw_key:
                continue
            parts = raw_key.split()
            for part in parts:
                if len(part) >= MIN_MENTION_KEY:
                    keys.add(part)
            joined = "".join(parts)
            if len(joined) >= MIN_MENTION_KEY:
                keys.add(joined)
    return keys


def find_candidates(
    lines: Sequence[Line],
    config: ParserConfig,
    names: set[str],
    skip: set[str],
    *,
    cap: int = CAP,
) -> tuple[list[Candidate], int]:
    """Finds glossary candidates appearing in at least MIN_LINES lines, capped at cap.

    Returns (capped_candidates, total_before_cap).
    """
    clean_names = {name for name in names if len(name) >= MIN_MENTION_KEY}
    lines_by_term: dict[str, list[int]] = defaultdict(list)
    kinds_by_term: dict[str, set[str]] = defaultdict(set)

    for line in lines:
        if line.status == ORPHANED or line.line_type == "choice":
            continue
        try:
            text = plain_text(line, config)
        except ParseError:
            continue

        seen_in_line: set[str] = set()
        for kind, pattern in _PATTERNS:
            for match in pattern.finditer(text):
                term = match.group(0)
                kinds_by_term[term].add(kind)
                if term not in seen_in_line:
                    seen_in_line.add(term)
                    lines_by_term[term].append(line.id)

    candidates: list[Candidate] = []
    for term, line_ids in lines_by_term.items():
        if len(line_ids) < MIN_LINES:
            continue
        if term in skip:
            continue
        if all(ch == "ー" for ch in term):
            continue
        if any(name in term for name in clean_names):
            continue

        kinds = tuple(k for k in ("katakana", "kanji", "address") if k in kinds_by_term[term])
        candidates.append(Candidate(term=term, kinds=kinds, line_ids=tuple(line_ids)))

    candidates.sort(key=lambda c: (-c.count, c.term))
    return candidates[:cap], len(candidates)


def sample_limit(candidate: Candidate, by_id: Mapping[int, Line], *, blocked: bool = False) -> int:
    """Number of samples to provide: 3 if blocked, 8 if any line is translated, else 5."""
    if blocked:
        return SAMPLES_BLOCKED
    for lid in candidate.line_ids:
        line = by_id.get(lid)
        if line and line.translation and line.translation.strip():
            return SAMPLES_TRANSLATED
    return SAMPLES


def pick_samples(
    candidate: Candidate,
    by_id: Mapping[int, Line],
    config: ParserConfig,
    limit: int,
) -> list[Sample]:
    """Picks up to limit samples round-robin across files in file-id order."""
    candidate_lines = [by_id[lid] for lid in candidate.line_ids if lid in by_id]
    lines_by_file: dict[int, list[Line]] = defaultdict(list)
    for line in candidate_lines:
        lines_by_file[line.file_id].append(line)

    sorted_file_ids = sorted(lines_by_file.keys())
    picked_lines: list[Line] = []
    idx = 0
    while len(picked_lines) < limit:
        added = False
        for fid in sorted_file_ids:
            file_lines = lines_by_file[fid]
            if idx < len(file_lines):
                picked_lines.append(file_lines[idx])
                added = True
                if len(picked_lines) == limit:
                    break
        if not added:
            break
        idx += 1

    return [
        Sample(
            line_id=line.id,
            source=plain_text(line, config)[:SAMPLE_CUT],
            translation=(line.translation[:SAMPLE_CUT] if line.translation else None),
        )
        for line in picked_lines
    ]


def _word_pattern(term: str) -> re.Pattern[str]:
    prefix = r"\b" if term and term[0].isalnum() else ""
    suffix = r"\b" if term and term[-1].isalnum() else ""
    return re.compile(rf"(?i){prefix}{re.escape(term)}{suffix}")


def form_evidence(candidate: Candidate, english: str, by_id: Mapping[int, Line]) -> dict[str, int]:
    """Counts how many of the candidate's lines contain the proposed English form."""
    if not english.strip():
        return {"form_lines": 0, "term_lines": candidate.count}
    pattern = _word_pattern(english.strip())
    matched = sum(
        1
        for lid in candidate.line_ids
        if (line := by_id.get(lid))
        and line.translation
        and pattern.search(line.translation)
    )
    return {"form_lines": matched, "term_lines": candidate.count}
