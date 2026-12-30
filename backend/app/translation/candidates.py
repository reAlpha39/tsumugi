"""Candidate finder, samples and evidence for glossary preparation (spec 2.2)."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence, Set as AbstractSet
from dataclasses import dataclass
import re

from app.characters import character_keys
from app.db.models import Character, Line
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import mask
from app.importer import ORPHANED
from app.translation.names import MIN_MENTION_KEY, _flat, plain_source

MIN_LINES = 5
CAP = 200
HONORIFICS = ("様", "ちゃん", "さん", "くん", "君", "先輩", "先生")
KINSHIP = (
    "ねえちゃん", "ねぇちゃん", "ねーちゃん", "ねえさん", "ねぇさん", "ねーさん", "ねえさま", "ねぇさま",
    "にいちゃん", "にぃちゃん", "にーちゃん", "にいさん", "にぃさん", "にーさん", "にいさま", "にぃさま",
    "ねえ", "ねぇ", "ねー",
)  # fmt: skip
SAMPLES = 5
SAMPLES_TRANSLATED = 8
SAMPLES_BLOCKED = 3
SAMPLE_CUT = 70
MIN_ADDRESS_PREFIX = 2

_KATAKANA = re.compile(r"[ァ-ヴー]{3,}")
_JOINED_KATAKANA = re.compile(r"(?:[ァ-ヴー]{2,}・)+[ァ-ヴー]{2,}")
# A sound or mimetic word: a two- or three-character unit said twice (ドキドキ, ズンズン). On one-night-after the term
# audit found all of its 78 such candidates not a term; a real name of this shape can still be added by hand.
_DOUBLED = re.compile(r"([ァ-ヴー]{2,3})\1")
_KANJI = re.compile(r"[一-鿿々]{2,}")
_HONORIFICS_REGEX = "|".join(re.escape(h) for h in HONORIFICS)
_ADDRESS = re.compile(rf"([ぁ-ゖー]{{2,5}}|[ァ-ヴー]{{2,6}}|[おご]?[一-鿿々]{{1,4}})((?:{_HONORIFICS_REGEX})+)")
_KINSHIP_ADDRESS = re.compile(rf"(?:[ァ-ヴー]{{2,6}}|[一-鿿々]{{1,4}})(?:{'|'.join(map(re.escape, sorted(KINSHIP, key=len, reverse=True)))})")
_KINDS = ("katakana", "kanji", "address")
_KANJI_CHAR = re.compile(r"[一-鿿々]")
_POLITE_PREFIXES = "おご"
_LED_BY = re.compile(r"([一-鿿々]{1,4})の$")  # what stands right before a term: 星の in 星の大塔
MIN_PHRASE_LINES = 20
MIN_PHRASE_SHARE = 0.75  # of the term's lines


def _polite_form_of(term: str, known: Callable[[str], bool]) -> bool:
    """True for a term of お or ご, a kanji and more, when `known` says the term without the prefix is."""
    return len(term) > 1 and term[0] in _POLITE_PREFIXES and bool(_KANJI_CHAR.match(term[1])) and known(term[1:])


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


_HIRAGANA = re.compile("[ぁ-ゖー]")
_TRUE_HIRAGANA = re.compile("[ぁ-ゖ]")


def _address_variants(match: re.Match[str]) -> set[str]:
    """Every tail of the match's prefix of MIN_ADDRESS_PREFIX or more characters, with its honorifics.

    The regex takes up to 5 hiragana, so a left particle can sit inside the prefix; counting each tail lets
    the true term be told from the particle (see `_unshadowed`). A shorter prefix, as in 兄さん, stays whole.
    """
    prefix, suffix = match.group(1), match.group(2)
    return {prefix[i:] + suffix for i in range(max(len(prefix) - MIN_ADDRESS_PREFIX + 1, 1))}


def _unshadowed(lines_by_variant: Mapping[str, list[int]]) -> dict[str, list[int]]:
    """Drops a variant when a longer one that ends with it holds exactly the same lines: it is only that tail."""
    shadowed = {
        variant[i:]
        for variant, ids in lines_by_variant.items()
        for i in range(1, len(variant))
        if lines_by_variant.get(variant[i:]) == ids
    }
    return {variant: ids for variant, ids in lines_by_variant.items() if variant not in shadowed}


def _without_word_heads(
    lines_by_variant: Mapping[str, list[int]], word_starts: Mapping[str, set[int]]
) -> dict[str, list[int]]:
    """Drops an address term that is a frequent term with the end of the word before it as its head (でもおにいさん).

    The 5-hiragana prefix takes that end along; the term goes when its tail starts a word in enough lines.
    """

    def led_by_a_word(term: str) -> bool:
        if not _TRUE_HIRAGANA.match(term[0]):  # a katakana stem ending in ー is no word end
            return False
        need = max(MIN_LINES, len(lines_by_variant[term]))
        return any(
            _HIRAGANA.match(term[j - 1])
            and _HIRAGANA.match(term[j])
            and term[j - 1] not in _POLITE_PREFIXES
            and term[j:] in lines_by_variant
            and len(word_starts.get(term[j:], ())) >= need
            for j in range(1, len(term))
        )

    return {term: ids for term, ids in lines_by_variant.items() if not led_by_a_word(term)}


def _only_marks(term: str) -> bool:
    return all(ch in "ー・" for ch in term)


def _is_polite_address_body(text: str, run: re.Match[str]) -> bool:
    """True for a kanji run that is the body of a お/ご address (主人様 in ご主人様): the address kind has the whole form."""
    start = run.start()
    return start > 0 and text[start - 1] in _POLITE_PREFIXES and bool(_ADDRESS.fullmatch(text[start - 1 : run.end()]))


def _collect_terms(lines: Sequence[Line], config: ParserConfig) -> dict[str, dict[str, list[int]]]:
    """For each kind, every term with the distinct line ids that hold it, in line order."""
    by_kind: dict[str, dict[str, list[int]]] = {kind: defaultdict(list) for kind in _KINDS}
    word_starts: dict[str, set[int]] = defaultdict(set)
    for line in lines:
        if line.status == ORPHANED or line.line_type == "choice":
            continue
        try:
            text = plain_text(line, config)
        except ParseError:
            continue
        in_line = {
            "katakana": set(_KATAKANA.findall(text))
            | {t for t in _JOINED_KATAKANA.findall(text) if not _only_marks(t)},
            "kanji": {m[0] for m in _KANJI.finditer(text) if not _is_polite_address_body(text, m)},
            "address": {v for m in _ADDRESS.finditer(text) for v in _address_variants(m)}
            | {m[0] for m in _KINSHIP_ADDRESS.finditer(text)},
        }
        for kind, terms in in_line.items():
            for term in terms:
                by_kind[kind][term].append(line.id)
        for m in _ADDRESS.finditer(text):
            if m.start(1) == 0 or not _HIRAGANA.match(text[m.start(1) - 1]):
                word_starts[m[0]].add(line.id)
    by_kind["address"] = _without_word_heads(_unshadowed(by_kind["address"]), word_starts)
    return by_kind


def long_phrases(
    lines: Sequence[Line], config: ParserConfig, is_name: Callable[[str], bool], terms: AbstractSet[str] | None = None
) -> dict[str, tuple[str, list[int]]]:
    """Each kanji term that nearly always stands inside one longer phrase (大塔 in 星の大塔), with the phrase and the
    lines that hold it. An entry for the short term would also be asked of the lines that mean something else by it.
    A person's name before the term (桜井の両親) makes no phrase. `terms` limits the answer to those terms."""
    held: dict[str, set[int]] = defaultdict(set)
    led: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for line in lines:
        if line.status == ORPHANED or line.line_type == "choice":
            continue
        if terms is not None and not any(term in (line.source_raw or "") for term in terms):
            continue
        try:
            text = plain_text(line, config)
        except ParseError:
            continue
        for m in _KANJI.finditer(text):
            if terms is not None and m[0] not in terms:
                continue
            held[m[0]].add(line.id)
            if (lead := _LED_BY.search(text, 0, m.start())) and led[m[0]][lead[1]][-1:] != [line.id]:
                led[m[0]][lead[1]].append(line.id)
    found = {}
    for term, by_lead in led.items():
        lead, ids = max(by_lead.items(), key=lambda item: len(item[1]))
        if len(ids) >= max(MIN_PHRASE_LINES, MIN_PHRASE_SHARE * len(held[term])) and not is_name(lead):
            found[term] = (f"{lead}の{term}", ids)
    return found


def find_candidates(
    lines: Sequence[Line],
    config: ParserConfig,
    is_name: Callable[[str], bool],
    skip: set[str],
    *,
    cap: int | None = CAP,
    min_lines_for: Callable[[str, tuple[str, ...]], int] | None = None,
    skip_if: Callable[[str], bool] | None = None,
    settled: AbstractSet[str] = frozenset(),
    lengthen: bool = False,
) -> tuple[list[Candidate], int]:
    """Finds glossary candidates appearing in at least MIN_LINES lines, capped at cap (None keeps every one).

    `is_name(term)` drops a term a character's name covers (`person_names.name_term_filter`).
    `min_lines_for(term, kinds)` replaces MIN_LINES per term; `skip_if(term)` drops terms beside `skip`.
    `settled` holds the keys the project already decided: a お/ご + kanji address whose bare form is there is dropped.
    `lengthen` asks about the phrase in place of a term that nearly always stands inside it (`long_phrases`).
    Returns (capped_candidates, total_before_cap).
    """
    position = {line.id: i for i, line in enumerate(lines)}
    ids_by_term: dict[str, list[int]] = {}
    kinds_by_term: dict[str, set[str]] = defaultdict(set)
    by_kind = _collect_terms(lines, config)
    if lengthen:
        phrases = long_phrases(lines, config, is_name)
        kept = {term: ids for term, ids in by_kind["kanji"].items() if term not in phrases}
        by_kind = {**by_kind, "kanji": {**kept, **dict(phrases.values())}}
    for kind, by_term in by_kind.items():
        for term, ids in by_term.items():
            kinds_by_term[term].add(kind)
            union = set(ids_by_term.get(term, ())) | set(ids)
            ids_by_term[term] = sorted(union, key=position.__getitem__)

    candidates: list[Candidate] = []
    for term, line_ids in ids_by_term.items():
        kinds = tuple(k for k in _KINDS if k in kinds_by_term[term])
        if len(line_ids) < (min_lines_for(term, kinds) if min_lines_for else MIN_LINES):
            continue
        if term in skip or (skip_if and skip_if(term)):
            continue
        if _only_marks(term) or ("katakana" in kinds and _DOUBLED.fullmatch(term)):
            continue
        if is_name(term):
            continue
        if "address" in kinds and (_polite_form_of(term, is_name) or _polite_form_of(term, settled.__contains__)):
            continue

        candidates.append(Candidate(term=term, kinds=kinds, line_ids=tuple(line_ids)))

    candidates.sort(key=lambda c: (-c.count, c.term))
    return (candidates if cap is None else candidates[:cap]), len(candidates)


def sample_limit(candidate: Candidate, by_id: Mapping[int, Line], *, blocked: bool = False) -> int:
    """Number of samples to provide: 3 if blocked, 8 if any line is translated, else 5."""
    if blocked:
        return SAMPLES_BLOCKED
    for lid in candidate.line_ids:
        line = by_id.get(lid)
        if line and line.translation and line.translation.strip():
            return SAMPLES_TRANSLATED
    return SAMPLES


def pick_lines(candidate: Candidate, by_id: Mapping[int, Line], limit: int) -> list[Line]:
    """Picks up to limit of the candidate's lines round-robin across files in file-id order."""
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
    return picked_lines


def pick_samples(
    candidate: Candidate,
    by_id: Mapping[int, Line],
    config: ParserConfig,
    limit: int,
) -> list[Sample]:
    """Picks up to limit samples round-robin across files in file-id order."""
    return [
        Sample(
            line_id=line.id,
            source=plain_text(line, config)[:SAMPLE_CUT],
            translation=(_flat(line.translation)[:SAMPLE_CUT] if line.translation else None),
        )
        for line in pick_lines(candidate, by_id, limit)
    ]


def _word_pattern(term: str) -> re.Pattern[str]:
    prefix = r"\b" if term and term[0].isalnum() else ""
    suffix = r"\b" if term and term[-1].isalnum() else ""
    return re.compile(rf"{prefix}{re.escape(term)}{suffix}")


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
        and pattern.search(_flat(line.translation))
    )
    return {"form_lines": matched, "term_lines": candidate.count}
