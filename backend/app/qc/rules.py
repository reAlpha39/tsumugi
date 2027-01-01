"""QC rules: tag preservation, empty translation, residual Japanese, punctuation, lost hearts, encoding, box overflow,
glossary."""

from dataclasses import asdict, dataclass, replace
import re
from typing import Literal

from sqlalchemy.orm import Session, object_session

from app.db.models import Character, GlossaryEntry, Line, Project
from app.engines.bgi.encoding import HEART, unstorable
from app.engines.nscripter2 import english
from app.glossary_forms import KIND_FLEXIBLE, forms_of
from app.glossary_matching import source_mentioned, target_mentioned
from app.person_names import group_holders, name_key_map, owners_of
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import effective_config, keep_tags, macro_problems, mask, stray_placeholders
from app.qc.punctuation import punctuation_chars
from app.translation.names import plain_source
from app.wrap import box_for, visible_text, wrap_lines

Severity = Literal["error", "warning"]

UNRESOLVED_MACRO = "UNRESOLVED_MACRO"
TAG_PRESERVATION = "TAG_PRESERVATION"
EMPTY_TRANSLATION = "EMPTY_TRANSLATION"
RESIDUAL_JAPANESE = "RESIDUAL_JAPANESE"
JP_PUNCTUATION = "JP_PUNCTUATION"
MISSING_SYMBOL = "MISSING_SYMBOL"
BOX_OVERFLOW = "BOX_OVERFLOW"
GLOSSARY_CONSISTENCY = "GLOSSARY_CONSISTENCY"
ENCODING = "ENCODING"
REIMPORT_NEEDED = "Re-import needed"

_RESIDUAL_JP = re.compile(r"[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ]")


def blank_source(source_raw: str) -> bool:
    """A message with no text at all (a BGI message holding only an ideographic space is a blank box in game): its
    only right translation is itself, so it is never sent to a runner and keeping it is not an empty translation."""
    return not source_raw.strip()


def reimport_message(reason: str) -> str:
    """QC issue and pipeline failure for a source that no longer parses (parser_config changed since the import)."""
    return f"{REIMPORT_NEEDED}: the source no longer parses with the parser settings ({reason})"


@dataclass(frozen=True)
class GlossaryTerm:
    source: str
    target: str
    forms: tuple[str, ...] = ()
    source_exclusions: tuple[str, ...] = ()
    holder: int | None = None  # the one character a person entry belongs to (person_names.owners_of), else None


ADDRESS_WINDOW = 6  # lines either side of a line whose speakers count as present


@dataclass(frozen=True)
class Address:
    """Who speaks on a line (speaker) and on the lines around it in its file (present), as character ids."""

    speaker: frozenset[int]
    present: frozenset[int]


SECOND_PERSON = re.compile(r"(?<!\w)you(?:r|rs|rself|rselves)?(?!\w)")


def _addressed(term: GlossaryTerm, address: Address | None, line_type: str, source_plain: str, vis_lower: str) -> bool:
    """True when a held term is spoken to its holder as "you": speech by someone else, the holder nearby."""
    return (
        term.holder is not None
        and address is not None
        and line_type == "dialogue"
        and not source_plain.lstrip().startswith(("（", "("))
        and bool(address.speaker)
        and term.holder not in address.speaker
        and term.holder in address.present
        and SECOND_PERSON.search(vis_lower) is not None
    )


@dataclass(frozen=True)
class QcEnv:
    chars_per_line: int = 60
    lines_per_box: int = 3
    glossary: tuple[GlossaryTerm, ...] = ()
    engine: str = "kirikiri"
    cp932: bool = False  # the engine's scripts are cp932 (EngineAdapter.writes_cp932), so a build refuses what it cannot store
    symbols: str = ""  # apart from these, which the game's own text uses (EngineAdapter.game_symbols)
    overflow_stops_game: bool = False  # EngineAdapter.overflow_stops_game
    holder_groups: tuple[tuple[int, frozenset[int]], ...] = ()  # (group speaker's character id, the holder ids it includes)

    @property
    def holders(self) -> frozenset[int]:
        return frozenset(t.holder for t in self.glossary if t.holder is not None)


def with_form(env: QcEnv, source: str, form: str) -> QcEnv:
    """Return an environment whose matching glossary term also accepts form."""
    terms = tuple(
        replace(term, forms=(*term.forms, form))
        if term.source == source and form not in (term.target, *term.forms)
        else term
        for term in env.glossary
    )
    return replace(env, glossary=terms) if terms != env.glossary else env


@dataclass(frozen=True)
class Issue:
    rule: str
    message: str
    severity: Severity
    key: str = ""


def _tag_issues(source_raw: str, translation: str, config: ParserConfig) -> list[Issue]:
    def error(message: str) -> Issue:
        return Issue(TAG_PRESERVATION, message, "error")

    try:
        want = keep_tags(source_raw, config)
    except ParseError as e:  # e.g. a skip block added to parser_config since the import
        return [error(reimport_message(e.reason))]
    try:
        got = keep_tags(translation, config, at_line_start=False)
    except ParseError as e:  # e.g. an unclosed `[` the translator typed
        return [error(f"Malformed tag: {e.reason}")]
    return [
        *(error(f"Missing tag {tag}") for tag in (want - got).elements()),
        *(error(f"Extra tag {tag}") for tag in (got - want).elements()),
        *(error(f"Unknown placeholder {p}") for p in stray_placeholders(translation)),
    ]


def _heart_issues(source_raw: str, translation: str, config: ParserConfig, env: QcEnv, line_type: str) -> list[Issue]:
    """Fewer hearts in the English than in the Japanese, any heart counting as one. Not where the build would refuse a
    heart or leave it out: no translation could clear the issue. The Japanese is read as the prompts show it, so a heart
    in a comment, a command or a reading is not asked for."""
    if not HEART.search(source_raw):
        return []
    want = HEART.findall(glossary_source(source_raw, config) or "")
    got = HEART.findall(visible_text(translation))
    if len(got) >= len(want):
        return []
    if env.overflow_stops_game:  # NScripter2: `english.message` writes hearts, `english.answer` leaves them out
        kept = line_type != "choice"
    else:
        kept = not (env.cp932 and unstorable("".join(want), env.symbols))
    message = f"Missing {want[0]}: {len(want)} in the Japanese, {len(got)} in the English"
    return [Issue(MISSING_SYMBOL, message, "warning")] if kept else []


def glossary_source(source_raw: str, config: ParserConfig) -> str | None:
    """The source text glossary terms are matched in (the draft prompt's), or None when it no longer parses."""
    try:
        return plain_source(mask(source_raw, config).view)
    except ParseError:
        return None


def run_qc(
    source_raw: str,
    translation: str | None,
    config: ParserConfig,
    ignored: list[str],
    env: QcEnv = QcEnv(),
    *, line_type: str = "narration",
    font_size: int | None = None,
    address: Address | None = None,
) -> list[Issue]:
    if translation is None:
        return []
    issues: list[Issue] = []
    try:
        problems = macro_problems(source_raw, translation, config, engine=env.engine, line_type=line_type)
    except ParseError:
        problems = ()  # tag preservation reports malformed input
    issues.extend(Issue(UNRESOLVED_MACRO, f"Untranslated game macro: {p}", "error") for p in problems)
    config = effective_config(config, engine=env.engine, line_type=line_type)
    if TAG_PRESERVATION not in ignored:
        issues += _tag_issues(source_raw, translation, config)
    if EMPTY_TRANSLATION not in ignored and not translation.strip() and not blank_source(source_raw):
        issues.append(Issue(EMPTY_TRANSLATION, "Translation is empty", "error"))

    if not translation.strip():
        return issues

    if RESIDUAL_JAPANESE not in ignored:
        vis = visible_text(translation)
        seen_jp: set[str] = set()
        distinct_jp: list[str] = []
        for ch in _RESIDUAL_JP.findall(vis):
            if ch not in seen_jp:
                seen_jp.add(ch)
                distinct_jp.append(ch)
        if distinct_jp:
            issues.append(
                Issue(
                    RESIDUAL_JAPANESE,
                    f"Japanese text left: {''.join(distinct_jp[:5])}",
                    "warning",
                )
            )

    if JP_PUNCTUATION not in ignored:
        punct = punctuation_chars(translation)
        if punct:
            issues.append(
                Issue(
                    JP_PUNCTUATION,
                    f"Non-ASCII punctuation: {' '.join(punct)}",
                    "warning",
                )
            )

    if MISSING_SYMBOL not in ignored:
        issues += _heart_issues(source_raw, translation, config, env, line_type)

    width, rows = box_for(env.chars_per_line, env.lines_per_box, config.bgi_default_font_size, font_size)
    if env.cp932 and ENCODING not in ignored:
        # Where the export rewrites the text (a heart becomes `〓`), the check reads what it writes.
        written = english.message(translation, width) if env.overflow_stops_game else translation
        if lost := unstorable(written, env.symbols):
            issues.append(Issue(ENCODING, f"The game's text encoding cannot store: {' '.join(lost)}", "error"))

    # An answer of a choice is one row the game never wraps, so it has no box to overflow.
    if BOX_OVERFLOW not in ignored and not (env.overflow_stops_game and line_type == "choice"):
        wrapped = english.rows(translation, width) if env.overflow_stops_game else wrap_lines(translation, width)
        message = None
        if len(wrapped) > rows:
            message = (
                f"Wraps to {len(wrapped)} lines, the box holds {rows}"
                if (width, rows) == (env.chars_per_line, env.lines_per_box)
                else f"Wraps to {len(wrapped)} rows of {width} characters, the box holds {rows} at font size {font_size}"
            )
        elif env.overflow_stops_game and (longest := max(map(english.cells, wrapped), default=0)) > width:
            message = f"A word is {longest} wide, a row holds {width}"
        if message:
            issues.append(Issue(BOX_OVERFLOW, message, "error" if env.overflow_stops_game else "warning"))

    if env.glossary and GLOSSARY_CONSISTENCY not in ignored:
        source_plain = glossary_source(source_raw, config)
        if source_plain is not None:
            vis_lower = visible_text(translation).casefold()
            for term in env.glossary:
                if not term.source or not term.target:
                    continue
                if f"{GLOSSARY_CONSISTENCY}:{term.source}" in ignored:
                    continue
                # The source check first: it is a substring test that rules out most terms before any regex runs.
                if not source_mentioned(source_plain, term.source, term.source_exclusions,
                                        (other.source for other in env.glossary)):
                    continue
                forms = (term.target, *term.forms)
                if not any(target_mentioned(vis_lower, form, hyphen_optional=True) for form in forms) \
                        and not _addressed(term, address, line_type, source_plain, vis_lower):
                    expected = (
                        f"should be one of {', '.join(forms)}"
                        if term.forms
                        else f"should be {term.target}"
                    )
                    issues.append(
                        Issue(
                            GLOSSARY_CONSISTENCY,
                            f"Glossary: {term.source} {expected}",
                            "warning",
                            key=term.source,
                        )
                    )

    return issues


def qc_status(issues: list[Issue]) -> Literal["clean", "warning", "error"]:
    if any(i.severity == "error" for i in issues):
        return "error"
    return "warning" if issues else "clean"


_TAG_ISSUE = re.compile(r"(Missing|Extra) tag \[([^\s\]]+)")
_PREFIX_LABELS = ("Unknown placeholder", "Malformed tag", REIMPORT_NEEDED)


def qc_label(issue: dict) -> str:
    rule = issue.get("rule")
    if rule == UNRESOLVED_MACRO:
        return "Untranslated game macro"
    if rule == RESIDUAL_JAPANESE:
        return "Japanese left"
    if rule == JP_PUNCTUATION:
        return "Punctuation"
    if rule == MISSING_SYMBOL:
        return "Missing symbol"
    if rule == BOX_OVERFLOW:
        return "Too long for box"
    if rule == GLOSSARY_CONSISTENCY:
        return "Glossary"
    if rule == EMPTY_TRANSLATION:
        return "Empty translation"
    if rule == ENCODING:
        return "Encoding"
    if m := _TAG_ISSUE.match(issue.get("message", "")):
        return f"{m[1]} {m[2]} tag"
    msg = issue.get("message", "")
    return next((p for p in _PREFIX_LABELS if msg.startswith(p)), msg)


def _holder(entry: GlossaryEntry, characters: list[Character], keys: dict[int, set[str]]) -> int | None:
    if entry.category != "person":
        return None
    # ponytail: owners_of still scans every character's nickname rule per unmatched term (O(T*C)); fine for a few hundred characters
    found = owners_of(entry, characters, keys)
    return found[0].id if len(found) == 1 else None


def qc_env(db: Session) -> QcEnv:
    project = db.query(Project).one_or_none()
    cpl = project.chars_per_line if project is not None else 60
    lpb = project.lines_per_box if project is not None else 3
    entries = [e for e in db.query(GlossaryEntry).all() if e.source_term and e.target_term]
    characters = db.query(Character).all() if any(e.category == "person" for e in entries) else []
    keys = name_key_map(characters)  # once per call: owners_of would rebuild every character's keys for every term
    terms = tuple(
        GlossaryTerm(
            e.source_term,
            e.target_term,
            forms_of(db, e)[1:] if e.kind == KIND_FLEXIBLE else (),
            tuple(e.source_exclusions),
            _holder(e, characters, keys),
        )
        for e in entries
    )
    from app.patching import adapter_for  # app.patching imports QC through the engines; a top-level import cycles

    engine = project.engine if project is not None else "kirikiri"
    adapter = adapter_for(engine)
    symbols = adapter.game_symbols(project.parser_config or {}) if project is not None else ""
    return QcEnv(chars_per_line=cpl, lines_per_box=lpb, glossary=terms, engine=engine,
                 cp932=adapter.writes_cp932(), symbols=symbols, overflow_stops_game=adapter.overflow_stops_game(),
                 holder_groups=group_holders({t.holder for t in terms if t.holder is not None}, characters, keys))


_UNSET = object()  # apply_qc's address: not given (read it from the line's scene), as against None (the rule off)


def apply_qc(line: Line, config: ParserConfig, env: QcEnv | None = None, address: Address | None | object = _UNSET) -> None:
    session = object_session(line)
    if env is None:
        env = qc_env(session) if session is not None else QcEnv()
    if address is _UNSET:
        from app.qc.address import address_of  # address imports this module

        address = address_of(session, line, env) if session is not None else None
    issues = run_qc(line.source_raw, line.translation, config, line.qc_ignored, env=env, line_type=line.line_type,
                    font_size=line.font_size, address=address)
    line.qc_status = qc_status(issues)
    line.qc_issues = [asdict(i) for i in issues]  # reassigned, so MutableList tracks it
    if line.status == "accepted" and line.qc_issues:
        line.status = "drafted"

