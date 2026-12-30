"""Read-through's question to the Judge: may a glossary entry that stopped lines it kept have one more wording?

QC knows an entry's wordings, not its note, so a line that follows the note can end in Triage, and the next route brings
more of them. Once all routes are read, the entries that stopped at least two such lines are asked about, one question
each. A yes loosens the glossary check for the whole project, so code leaves out what the question cannot tell apart (a
term that is only a part of a longer word, names), and no fallback runner is asked: no answer only means Triage."""

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple

from sqlalchemy.orm import Session

from app.core import proc as procs
from app.db.models import AiResponse, GlossaryEntry, GlossaryForm, Job, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.glossary_forms import FORM_CAP, KIND_FLEXIBLE, _is_character_key, form_count, forms_of, judge_write
from app.glossary_matching import target_mentioned
from app.person_names import strip_honorifics
from app.projects import ProjectContext, parser_config
from app.qc.recheck import recheck_lines
from app.qc.rules import GLOSSARY_CONSISTENCY, glossary_source
from app.queries import line_id_in
from app.translation import pipeline
from app.translation.audit import _only_pronouns
from app.translation.events import record
from app.translation.explicit import is_sexual
from app.translation.judge import NO_REASON, TALLY_KEYS
from app.translation.route_select import answered_in_run
from app.translation.runners import ChunkRequest, RunnerResult
from app.wrap import visible_text

MIN_LINES = 2  # a wording one line needs costs the owner one click, a wrong one the whole project
SHOWN = 12
SAMPLES = 3
_RUN = re.compile(r"[一-鿿々]+|[ァ-ヴー]+")  # a word can go on inside one of these
_ARTICLE = re.compile(r"^(?:the|an?) ", re.IGNORECASE)

SYSTEM = """\
You decide one question about the glossary of a visual novel translation: may an entry have one more English wording?
A reviewer who has read the whole route kept the lines below, although a word check stopped them: their English holds \
none of the wordings the entry lists. A wording you allow counts as right for this term in the whole game, so allow one \
only when all of this is true:
- The same English words stand for the term in at least two of the lines.
- They translate the term by itself, not a longer Japanese word that it is only a part of.
- In those lines the term has another meaning or another use, and the listed wording would be wrong there or would not \
fit the sentence. The entry's note may name that use. Another spelling, a synonym for the same thing or a freer \
translation is no reason: a glossary keeps one wording for one meaning.
- They are not "you", "he" or other words that only point at a person.
When in doubt, say no. A person then looks at the lines."""

REPLY = """\
Reply with only a JSON object: {"%d": {"wording": "<the English words exactly as they stand in the lines, or empty for \
no>", "when": "<the use in which they are right, in a few words>", "text": "<one short reason, also for a no>"}}"""


class _Group(NamedTuple):
    """The kept lines one entry stopped, in story order."""

    entry: GlossaryEntry
    lines: list[Line]
    free: list[Line]  # those where the term stands by itself: only they are shown, and only they count


class _Asked(NamedTuple):
    """What the question was about, as plain values: the write reads everything again."""

    entry_id: int
    term: str
    entry: tuple[str, str]  # its kind and how the question described it
    texts: dict[int, str]


def _stands_free(source: str, term: str) -> bool:
    """True when the term stands somewhere without a kanji or katakana run going on past it (夜学 in 夜学へ, not 夜学生)."""
    inside = {at for run in _RUN.finditer(source) for at in range(run.start() + 1, run.end())}
    starts = (found.start() for found in re.finditer(f"(?={re.escape(term)})", source))
    return any(at not in inside and at + len(term) not in inside for at in starts)


def _may_grow(db: Session, entry: GlossaryEntry) -> bool:
    if entry.category == "person" or entry.character_id is not None or strip_honorifics(entry.source_term)[1]:
        return False
    if is_sexual(f"{entry.source_term}\n{entry.target_term}\n{entry.notes}") or _is_character_key(db, entry.source_term):
        return False
    wordings = form_count(db, entry)
    # a fixed entry can still hold the wordings of a time when it was flexible: a yes would bring them back
    return wordings < FORM_CAP if entry.kind == KIND_FLEXIBLE else wordings == 1


def _stopped_by(line: Line) -> str | None:
    """The term whose glossary warning is the line's only problem."""
    if line.flags or len(line.qc_issues) != 1 or line.qc_issues[0].get("rule") != GLOSSARY_CONSISTENCY:
        return None
    return line.qc_issues[0].get("key")


def _groups(db: Session, run: pipeline._Run, job: Job, route_ids: frozenset[int]) -> dict[int, _Group]:
    """By entry id: what to ask about now. A line the Judge answered for in this stage is left out."""
    kept = answered_in_run(db, job, route_ids, "escalate")  # the closing messages answer as Escalate does
    told = db.query(AiResponse.line_id).filter(  # not the rows of Fluency's own questions
        AiResponse.job_id == job.id, AiResponse.stage == "judge", AiResponse.id > run.start_ai_id)
    ids = kept.difference(line_id for (line_id,) in told)
    if not ids:
        return {}
    config = parser_config(db.query(Project).populate_existing().one())
    lines = db.query(Line).filter(line_id_in(ids, "kept_ids"), Line.status == "drafted", Line.translation.is_not(None))
    by_term: dict[str, list[Line]] = defaultdict(list)
    for line in lines.order_by(Line.file_id, Line.ordinal).populate_existing():
        if term := _stopped_by(line):
            by_term[term].append(line)
    entries = db.query(GlossaryEntry).filter(GlossaryEntry.source_term.in_(by_term)).order_by(GlossaryEntry.id)
    groups = {}
    for entry in entries.populate_existing().all():
        stopped = by_term[entry.source_term]
        free = [line for line in stopped if _stands_free(glossary_source(line.source_raw, config) or "", entry.source_term)
                and not is_sexual(f"{line.source_raw}\n{line.translation}")]
        if len(free) >= MIN_LINES and _may_grow(db, entry):
            groups[entry.id] = _Group(entry, stopped, free)
    return groups


# --- the question ---


def _described(db: Session, entry: GlossaryEntry) -> str:
    rows = db.query(GlossaryForm).filter(
        GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending"))).order_by(GlossaryForm.id)
    return "\n".join([f"Entry: {entry.source_term} => {entry.target_term}", f"Its note: {entry.notes or '(none)'}",
                      *(f"Also listed: {row.text}" + (f" ({row.when_note})" if row.when_note else "") for row in rows)])


def _spread(lines: Sequence[Line], count: int) -> list[Line]:
    count = min(count, len(lines))
    return [lines[at * len(lines) // count] for at in range(count)]


def _accepted(db: Session, entry: GlossaryEntry, config: ParserConfig) -> list[Line]:
    """The accepted lines that hold a listed wording."""
    wordings = forms_of(db, entry)
    lines = db.query(Line).filter(Line.status == "accepted", Line.translation.is_not(None),
                                  Line.source_raw.contains(entry.source_term, autoescape=True))
    return [line for line in lines.order_by(Line.id)
            if entry.source_term in (glossary_source(line.source_raw, config) or "")
            and _holds(line, wordings) and not is_sexual(f"{line.source_raw}\n{line.translation}")]


def _holds(line: Line, wordings: Iterable[str]) -> bool:
    text = visible_text(line.translation)
    return any(target_mentioned(text, wording, hyphen_optional=True) for wording in wordings)


def _question(db: Session, group: _Group) -> ChunkRequest:
    config = parser_config(db.query(Project).one())

    def source(line: Line) -> str:
        return glossary_source(line.source_raw, config) or ""

    accepted, shown = _accepted(db, group.entry, config), _spread(group.free, SHOWN)
    part = f", {len(shown)} of them shown" if len(shown) < len(group.free) else ""
    rows = [json.dumps([line.id, line.speaker_raw, source(line), visible_text(line.translation)], ensure_ascii=False)
            for line in shown]
    user = "\n".join([
        _described(db, group.entry), "",
        f"Accepted lines with a listed wording: {len(accepted)}",
        *(f"- {source(line)} => {visible_text(line.translation)}" for line in _spread(accepted, SAMPLES)), "",
        f"Lines kept without one: {len(group.free)}{part}",
        "[" + ",\n".join(rows) + "]", "",
        REPLY % shown[0].id,
    ])
    return ChunkRequest(SYSTEM, user, tuple(line.id for line in shown))


# --- the answer ---


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _reason(value: Any) -> str:
    reason = _text(value) or NO_REASON
    return reason if reason.rstrip("\"'”’)").endswith((".", "!", "?")) else f"{reason}."


def _refusal(wording: str, when: str, lines: Sequence[Line]) -> str:
    """Why code does not take the wording the Judge allowed; empty when it does."""
    if _only_pronouns(wording):
        return "it only points at a person"
    if sum(_holds(line, (wording,)) for line in lines) < MIN_LINES:
        return f"fewer than {MIN_LINES} of the lines hold it by itself"
    return "" if when else "it does not say when that is right"


def _allow(db: Session, group: _Group, free: Sequence[Line], extra: Mapping[str, Any], reason: str) -> tuple[str, str]:
    """(the wording it added, "") or ("", why there is none)."""
    wording, when = _ARTICLE.sub("", _text(extra.get("wording"))), _text(extra.get("when"))
    if not wording:
        return "", reason
    if refusal := _refusal(wording, when, free):
        return "", f'"{wording}" is not used, because {refusal}. {reason}'
    action = "add" if group.entry.kind == KIND_FLEXIBLE else "make_flexible"
    written = judge_write(db, free[0], group.entry.id, action, wording, when, reason)
    return (wording, "") if written.ok else ("", f'"{wording}" is not used, because {written.reason}. {reason}')


def _check_again(db: Session, job: Job, route_ids: frozenset[int], term: str) -> list[int]:
    """QC again on the run's drafted route lines this entry stops; returns those with no problem left."""
    lines = db.query(Line).filter(line_id_in(route_ids, "route_ids"), Line.status == "drafted", Line.qc_status != "clean")
    file_ids = (job.scope or {}).get("file_ids")
    if file_ids is not None:
        lines = lines.filter(Line.file_id.in_(file_ids))
    stopped = [line for line in lines.order_by(Line.id).populate_existing()
               if any(issue.get("rule") == GLOSSARY_CONSISTENCY and issue.get("key") == term for issue in line.qc_issues)]
    recheck_lines(db, stopped, f"The Judge allowed another wording for {term}")
    return [line.id for line in stopped if line.qc_status == "clean"]


def _rule(db: Session, run: pipeline._Run, job: Job, route_ids: frozenset[int], asked: _Asked,
          extra: Mapping[str, Any], reason: str) -> tuple[str, list[int], str]:
    """Applies an answer: (the log line, the lines it is about, the key it counts under)."""
    group = _groups(db, run, job, route_ids).get(asked.entry_id)
    same = {line.id for line in group.lines if asked.texts.get(line.id) == line.translation} if group else set()
    free = [line for line in group.free if line.id in same] if group else []
    if len(free) < MIN_LINES or asked.entry != (group.entry.kind, _described(db, group.entry)):
        return f"Judge left {asked.term} alone: the entry or its lines changed while it was asked", [], "baseline"
    was_flexible = group.entry.kind == KIND_FLEXIBLE
    wording, refused = _allow(db, group, free, extra, reason)
    db.flush()
    cleared = _check_again(db, job, route_ids, asked.term) if wording else []
    for line in group.lines:
        if line.id in same:
            note = f'Allowed "{wording}" for {asked.term}: {reason}' if wording else f"No other wording for {asked.term}: {refused}"
            left = " This line still has a warning." if wording and line.id not in cleared else ""
            db.add(AiResponse(line_id=line.id, job_id=job.id, stage="judge", author=run.judge.author,
                              action="allowed" if line.id in cleared else "declined", note=note + left))
    if not wording:
        return f"Judge allowed no other wording for {asked.term}: {refused}", sorted(same), "baseline"
    message = f'Judge allowed "{wording}" for {asked.term} ({_text(extra.get("when"))}): {reason} {len(cleared)} lines have no warning left'
    return message, cleared, "added" if was_flexible else "made_flexible"


def _settle(db: Session, run: pipeline._Run, route_ids: frozenset[int], asked: _Asked, result: RunnerResult | None,
            error: str) -> None:
    """One question's answer in one transaction. It takes the write lock first, so nothing lands between its checks and
    its commit. No answer leaves no note on a line, so a continued run asks again."""
    job = pipeline._locked_job(db, run.job_id)
    if result is not None:
        pipeline._record_reply(db, run, result, "judge")
    reply = next(iter(result.replies.values()), None) if result is not None else None
    if reply is None:
        message, ids, key = f"Judge gave no answer about {asked.term}: {error or 'nothing usable came back'}", [], "failed"
    else:
        message, ids, key = _rule(db, run, job, route_ids, asked, reply.extra, _reason(reply.text))
    record(db, run.job_id, run.stage, "judged", message, line_ids=ids)
    total = Counter({**dict.fromkeys(TALLY_KEYS, 0), **(job.summary.get("judge") or {})})
    total.update(["asked", key, *(["picked"] if key in ("added", "made_flexible") else [])])
    job.summary = {**job.summary, "judge": dict(total)}
    db.commit()


def ask_about_wordings(ctx: ProjectContext, run: pipeline._Run, route_ids: frozenset[int]) -> None:
    """Asks `run.judge` about every entry that stopped lines the closing messages kept, one after the other: they are
    few. Called when no session is open any more."""
    with procs.owned_by((ctx.slug, run.job_id)), ctx.Session() as db:  # a Stop kills the call of this thread
        job = db.get(Job, run.job_id)
        for entry_id in list(_groups(db, run, job, route_ids)):
            if not pipeline._proceed(db, job, run):
                return
            group = _groups(db, run, job, route_ids).get(entry_id)  # a person may have worked on it since
            if group is None:
                continue
            asked = _Asked(entry_id, group.entry.source_term, (group.entry.kind, _described(db, group.entry)),
                           {line.id: line.translation for line in group.lines})
            question = _question(db, group)
            db.commit()  # no open transaction while the model works
            result, error = pipeline._judge_call(db, run, job, run.judge, question)
            if result is None and not pipeline._proceed(db, job, run):
                return  # stopped, not failed
            with ctx.Session() as write:  # fresh objects: this session's are as old as the question
                _settle(write, run, route_ids, asked, result, error)
