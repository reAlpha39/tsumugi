"""Term audit: candidate terms and their evidence over already translated lines (spec 2026-11-14, Part 2)."""

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence, Set as AbstractSet
import re
import sys
from dataclasses import dataclass, replace

from app.db.models import Character, GlossaryEntry, Line, Project, Proposal
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.glossary_matching import target_mentioned
from app.importer import ORPHANED
from app.qc.rules import glossary_source
from app.engines.kirikiri.tags import effective_config
from app.translation.candidates import (
    MIN_LINES,
    SAMPLES_BLOCKED,
    Candidate,
    find_candidates,
    pick_lines,
    plain_text,
)
from app.proposals import CATEGORIES
from app.translation.names import _flat
from app.translation.note_forms import TITLE_WORDS
from app.translation.prepare import request_header
from app.translation.prepare_judge import split_to_fit
from app.translation.runners import ChunkRequest, Reply

AUDIT_MIN_LINES = 2
AUDIT_SAMPLES = 12
AUDIT_CAP: int | None = None
# A plain kanji run (no name suffix) shorter than this is an everyday word, not an audit candidate.
MIN_PLAIN_KANJI = 3
NEVER = sys.maxsize
AUDIT_BATCH = 4
NOTE_CUT = 300
NAME_SUFFIXES: tuple[str, ...] = (
    "山", "島", "家", "部", "会", "学園", "学院", "高校", "神社", "寺", "町", "村", "駅", "店",
    "屋", "湖", "川", "橋", "院", "堂", "館", "荘", "亭", "号", "団", "組", "祭",
)  # fmt: skip


@dataclass(frozen=True)
class ContextLine:
    source: str
    english: str


@dataclass(frozen=True)
class AuditSample:
    line_id: int
    source: str
    english: str
    before: ContextLine | None
    after: ContextLine | None


@dataclass(frozen=True)
class AuditTerm:
    term: str
    line_ids: tuple[int, ...]
    samples: tuple[AuditSample, ...]


def audit_min_lines(term: str, kinds: tuple[str, ...]) -> int:
    """2 lines for katakana runs and kanji runs ending in a name suffix (longer than it); MIN_LINES for other
    kanji runs of MIN_PLAIN_KANJI or more characters and for address forms; a shorter plain kanji run is never
    a candidate (measured on dc5fl 2026-11-14: 1,246 such runs, nearly all everyday words, 312 of 478 requests)."""
    if "katakana" in kinds:
        return AUDIT_MIN_LINES
    if "kanji" in kinds and any(term.endswith(s) and len(term) > len(s) for s in NAME_SUFFIXES):
        return AUDIT_MIN_LINES
    if kinds == ("kanji",) and len(term) < MIN_PLAIN_KANJI:
        return NEVER
    return MIN_LINES


def is_covered(term: str, entries: Sequence[GlossaryEntry]) -> bool:
    """True when an entry's source term equals, sits inside or contains the term, or an exclusion contains it."""
    return any(
        e.source_term in term
        or term in e.source_term
        or any(term in x for x in (e.source_exclusions or ()))
        for e in entries
    )


def _translated(line: Line) -> bool:
    return line.status != ORPHANED and bool((line.translation or "").strip())


def audit_candidates(
    lines: Sequence[Line],
    config: ParserConfig,
    is_name: Callable[[str], bool],
    entries: Sequence[GlossaryEntry],
    skip: set[str],
    settled: AbstractSet[str] = frozenset(),
) -> tuple[list[Candidate], int]:
    """Candidates over translated, non-orphaned lines that no glossary entry already covers."""
    return find_candidates(
        [line for line in lines if _translated(line)],
        config,
        is_name,
        skip,
        cap=AUDIT_CAP,
        min_lines_for=audit_min_lines,
        skip_if=lambda term: is_covered(term, entries),
        settled=settled,
    )


def _context(line: Line | None, config: ParserConfig) -> ContextLine | None:
    if line is None or line.status == ORPHANED:
        return None
    try:
        return ContextLine(plain_text(line, config), _flat(line.translation) if line.translation else "")
    except ParseError:
        return None


def audit_terms(candidates: Sequence[Candidate], lines: Sequence[Line], config: ParserConfig, *, engine: str = 'kirikiri') -> list[AuditTerm]:
    """Every translated line holding each term (what recheck_terms matches), and up to AUDIT_SAMPLES of them with neighbours."""
    by_id = {line.id: line for line in lines}
    by_place = {(line.file_id, line.ordinal): line for line in lines}
    ordered = sorted((line for line in lines if _translated(line)), key=lambda l: (l.file_id, l.ordinal))
    holders = [(line, glossary_source(line.source_raw, effective_config(config, engine=engine, line_type=line.line_type))) for line in ordered]
    result: list[AuditTerm] = []
    for candidate in candidates:
        term_ids = tuple(line.id for line, text in holders if text is not None and candidate.term in text)
        picked = pick_lines(replace(candidate, line_ids=term_ids), by_id, AUDIT_SAMPLES)
        samples = tuple(
            AuditSample(
                line_id=line.id,
                source=plain_text(line, config),
                english=_flat(line.translation) if line.translation else "",
                before=_context(by_place.get((line.file_id, line.ordinal - 1)), config),
                after=_context(by_place.get((line.file_id, line.ordinal + 1)), config),
            )
            for line in picked
        )
        result.append(AuditTerm(candidate.term, term_ids, samples))
    return result


AUDIT_SYSTEM = """You audit how a visual novel translation renders its recurring terms.
Each numbered term below comes with lines that hold it: the Japanese, then the current English, each with the line before and after it as context. Context lines only show what the term means; never give a rendering for them.
For each term, decide whether it is a name or a setting term that needs one fixed English rendering (a title, place, organisation, item, event or invented concept), not a common word, and find how each line renders it.
A common word is not such a term even when its lines word it differently: an ordinary noun with a usual English word (a school gate, a contest), a casual way to refer to someone (old lady, kid), or a holiday with its usual English name (Christmas).
Reply with only one JSON object from each term number to:
- "is_term": true or false.
- "text": the English you would make the glossary entry, or "-" when it is not such a term.
- "renderings": an object from each line id (the number after #) to the exact English words in that line that render the term, copied as they appear, or "" when the line leaves the term out.
- "category": one of "location", "item", "concept", "other", "person".
"person" is a person's name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.
- "note": one sentence: what the term is, and how the lines differ if they do.
Write no other text.
Example reply: {"1": {"is_term": true, "text": "Haneyasumi", "renderings": {"812": "Haneyasumi", "903": "Hayasume", "977": ""}, "category": "location", "note": "A mountain; one line spells it Hayasume."}, "2": {"is_term": false, "text": "-", "renderings": {}, "category": "other", "note": "An ordinary word."}}"""


def _context_line(label: str, context: ContextLine | None) -> list[str]:
    if context is None:
        return []
    text = f"{context.source} | {context.english}" if context.english else context.source
    return [f"     context {label}: {text}"]


def _term_section(number: int, term: AuditTerm, limit: int | None) -> str:
    count = len(term.line_ids)
    rows = [f"{number}. {term.term} (in {count} line{'' if count == 1 else 's'})"]
    for sample in term.samples[:limit]:
        text = f"{sample.source} | {sample.english}" if sample.english else sample.source
        rows += [f"   #{sample.line_id}: {text}", *_context_line("before", sample.before), *_context_line("after", sample.after)]
    return "\n".join(rows)


def audit_request(
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    terms: Sequence[AuditTerm],
    guide: str,
    *,
    blocked: bool = False,
) -> ChunkRequest:
    """One request for a batch of terms; `blocked` (a prompt-filter retry) sends fewer lines per term."""
    limit = SAMPLES_BLOCKED if blocked else None
    sections = "\n".join(_term_section(n, term, limit) for n, term in enumerate(terms, start=1))
    parts = [*request_header(project, characters, entries, guide), f"Terms to audit, each with its lines:\n{sections}"]
    return ChunkRequest(system=AUDIT_SYSTEM, user="\n\n".join(parts), line_ids=tuple(range(1, len(terms) + 1)))


def audit_batches(
    build: Callable[[Sequence[AuditTerm]], ChunkRequest], terms: Sequence[AuditTerm]
) -> tuple[list[tuple[AuditTerm, ...]], list[AuditTerm]]:
    """Batches of at most AUDIT_BATCH terms that fit the prompt budget, and single terms too big even alone."""
    fits: list[tuple[AuditTerm, ...]] = []
    alone: list[AuditTerm] = []
    for start in range(0, len(terms), AUDIT_BATCH):
        for part, request in split_to_fit(build, tuple(terms[start : start + AUDIT_BATCH])):
            if request is None:
                alone.extend(part)
            else:
                fits.append(tuple(part))
    return fits, alone


@dataclass(frozen=True)
class AuditReply:
    is_term: bool
    english: str
    note: str
    category: str
    renderings: Mapping[int, str]


def _renderings(raw: object, sample_ids: Collection[int]) -> dict[int, str]:
    if not isinstance(raw, dict):
        return {}
    found: dict[int, str] = {}
    for key, value in raw.items():
        try:
            line_id = int(key)
        except (TypeError, ValueError):
            continue
        if line_id in sample_ids and isinstance(value, str):
            found[line_id] = value.strip()
    return found


def parse_audit_reply(reply: Reply | None, sample_ids: Collection[int]) -> AuditReply | None:
    if reply is None:
        return None
    text = (reply.text or "").strip()
    extra = reply.extra if isinstance(reply.extra, dict) else {}
    flag = extra.get("is_term")
    is_term = flag if isinstance(flag, bool) else text != "-"
    category = extra.get("category")
    return AuditReply(
        is_term=is_term,
        english="" if text == "-" else text,
        note=_flat(reply.note)[:NOTE_CUT] if isinstance(reply.note, str) else "",
        category=category if category in CATEGORIES else "other",
        renderings=_renderings(extra.get("renderings"), sample_ids),
    )


DECISIONS = ("consistent", "majority", "no_majority", "not_found", "not_term")
_LETTER_RUN = re.compile(r"[^\W\d_]+")


@dataclass(frozen=True)
class Group:
    spelling: str
    spellings: tuple[str, ...]
    line_ids: tuple[int, ...]


# A leading article, or a possessive pronoun before a lowercase word ("your little brother"); a possessive
# before a capital is a title ("Your Highness") and stays, as does one in a form of address ("my lady").
_LEADING_ARTICLE = re.compile(
    r"^(?:(?i:the|an?) |(?i:my|your|our|his|her|their|its) (?=[a-z])(?!(?:" + TITLE_WORDS + r")\b))"
)
_POSSESSIVE = re.compile(r"['’]s?$")
_PRONOUNS = frozenset(
    "i me my mine myself you your yours yourself yourselves he him his himself she her hers herself "
    "it its itself we us our ours ourselves they them their theirs themselves".split()
)
# Phrases that stand for a pronoun ("This one" for a speaker's self-reference); whole phrases only, so "One" or
# "Guy" as a name still groups.
_PRONOUN_PHRASES = frozenset(("this one", "that one", "you guys", "you all", "y all", "yours truly"))


def _only_pronouns(rendering: str) -> bool:
    """A rendering that is only a pronoun ("your" for いっくん in "your grandma") names no spelling of the term: its
    line counts as leaving the term out, so the proposal waits for the owner instead of sending that line back."""
    words = _LETTER_RUN.findall(_POSSESSIVE.sub("", rendering).casefold())
    return bool(words) and (all(w in _PRONOUNS for w in words) or " ".join(words) in _PRONOUN_PHRASES)


def _exact_spellings(renderings: Mapping[int, str], english: Mapping[int, str]) -> Counter[str]:
    """Each rendering as its line spells it (the line's own case), without a leading article ("the mainland" is
    the entry "mainland", which still covers the lines saying "the mainland"); one the line does not hold is dropped."""
    counts: Counter[str] = Counter()
    for line_id, rendering in renderings.items():
        text = english.get(line_id, "")
        at = text.casefold().find(rendering.casefold()) if rendering and not _only_pronouns(rendering) else -1
        if at >= 0:
            counts[_LEADING_ARTICLE.sub("", text[at : at + len(rendering)])] += 1
    return counts


def _word_count(spelling: str) -> int:
    """A trailing possessive is not a word: "Kougen-san's" has as many as "Kougen-san"."""
    return len(_LETTER_RUN.findall(_POSSESSIVE.sub("", spelling)))


def _related(a: str, b: str) -> bool:
    same_words = _word_count(a) == _word_count(b)
    return same_words and (target_mentioned(a, b) or target_mentioned(b, a))


def _components(spellings: Sequence[str]) -> list[list[str]]:
    parent = list(range(len(spellings)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(spellings):
        for j in range(i + 1, len(spellings)):
            if _related(a, spellings[j]):
                parent[root(j)] = root(i)
    parts: dict[int, list[str]] = {}
    for i, spelling in enumerate(spellings):
        parts.setdefault(root(i), []).append(spelling)
    return list(parts.values())


def group_renderings(renderings: Mapping[int, str], english: Mapping[int, str]) -> list[Group]:
    """Group the sampled renderings into spellings, then give each of the term's lines to the one group whose
    spelling it holds is longest (ties to the group whose head covers more lines), so a shorter rendering inside a
    longer one ("sports" in "sports festival") keeps only the lines that hold it alone."""
    counts = _exact_spellings(renderings, english)
    term_ids = sorted(english)
    covers = {s: {i for i in term_ids if target_mentioned(english[i], s)} for s in counts}
    parts: list[tuple[str, tuple[str, ...]]] = []
    for part in _components(sorted(counts)):
        head = min(part, key=lambda s: (-len(covers[s]), -counts[s], len(s), s))
        parts.append((head, tuple(sorted(part, key=lambda s: (-counts[s], s)))))
    parts.sort(key=lambda p: (-len(covers[p[0]]), p[0]))
    owned: list[list[int]] = [[] for _ in parts]
    for i in term_ids:
        held = [max((len(s) for s in spellings if i in covers[s]), default=0) for _, spellings in parts]
        if held and max(held):
            owned[held.index(max(held))].append(i)  # index() takes the first: ties go by the order above
    groups = [Group(head, spellings, tuple(ids)) for (head, spellings), ids in zip(parts, owned) if ids]
    return sorted(groups, key=lambda g: (-len(g.line_ids), g.spelling))


def decide(is_term: bool, sizes: Sequence[int], found: int, term_lines: int) -> str:
    """The audit outcome from the group sizes (largest first), the lines they cover and the term's lines."""
    if not is_term:
        return "not_term"
    if not sizes:
        return "not_found"
    if sizes[0] == found and found >= 2:
        shape = "consistent"
    elif 3 * sizes[0] >= 2 * found and sizes[0] >= 2 * (sizes[1] if len(sizes) > 1 else 0):
        shape = "majority"
    else:
        shape = "no_majority"
    if shape != "no_majority" and 3 * (term_lines - found) > term_lines:
        return "not_found"
    return shape


def _words(spelling: str) -> list[str]:
    return [_POSSESSIVE.sub("", word).casefold() for word in spelling.split()]


def _short_form(short: str, full: str) -> bool:
    """`short` is the leading words of `full` ("Dashimaki" of "dashimaki tamago", "Valentine's" of "Valentine's Day")."""
    s, f = _words(short), _words(full)
    return 0 < len(s) < len(f) and f[: len(s)] == s


def audit_proposal(job_id: int, term: AuditTerm, parsed: AuditReply, english: Mapping[int, str]) -> Proposal:
    groups = group_renderings(parsed.renderings, english)
    covered = {i for g in groups for i in g.line_ids}
    decision = decide(parsed.is_term, [len(g.line_ids) for g in groups], len(covered), len(term.line_ids))
    # Every other rendering only clips the main one ("Dashimaki" of "dashimaki tamago", dc5fl #2514): a fixed entry
    # would send those lines back, but a clip can also drop meaning ("student council" of "student council
    # president"), so the job leaves the term to the owner, who can make it flexible.
    clipped = len(groups) > 1 and all(_short_form(s, groups[0].spelling) for g in groups[1:] for s in g.spellings)
    payload = {
        "english": groups[0].spelling if groups else "",
        "category": parsed.category,
        "entry_note": "",
        "kind": "fixed",
        "suggested": parsed.english if parsed.is_term else "",
        "decision": decision,
        "groups": [
            {"spelling": g.spelling, "spellings": list(g.spellings), "count": len(g.line_ids), "line_ids": list(g.line_ids)}
            for g in groups
        ],
        "not_found": [i for i in term.line_ids if i not in covered],
        "short_forms": [s for g in groups[1:] for s in g.spellings] if clipped else [],
        "term_lines": len(term.line_ids),
        "sample_line_ids": [s.line_id for s in term.samples],
    }
    status = "declined" if decision == "not_term" else "pending"
    return Proposal(kind="audit", key=term.term, payload=payload, status=status, note=parsed.note, job_id=job_id)


def collect_audit(
    job_id: int, terms: Sequence[AuditTerm], replies: Mapping[int, Reply], by_id: Mapping[int, Line]
) -> list[Proposal]:
    """One proposal per term the model answered; the replies are numbered 1..n as the request numbers its terms."""
    proposals: list[Proposal] = []
    for number, term in enumerate(terms, start=1):
        parsed = parse_audit_reply(replies.get(number), {s.line_id for s in term.samples})
        if parsed is None:
            continue
        english = {i: _flat(by_id[i].translation) if i in by_id and by_id[i].translation else "" for i in term.line_ids}
        proposals.append(audit_proposal(job_id, term, parsed, english))
    return proposals
