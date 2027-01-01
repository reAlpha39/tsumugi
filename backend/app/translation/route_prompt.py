"""What Route review tells a session and how it reads the answers: the texts, the cut into messages and sessions, and
the parsers. Text only: the stage reads the database, masks tags and saves.

`JOB`, `LIST`, `ASK` and `TERMS_NOTE` are the tested prompts, copied on purpose: a later edit of Review's own prompt
must not change them. Added to the tested words: the placeholder sentence, the two sentences in `LIST` on rows without
an id and on missing lines, and the project's box size.
"""

import json
import math
import re
from collections.abc import Callable
from difflib import SequenceMatcher
from itertools import groupby
from typing import NamedTuple

from app.engines.bgi.encoding import HEART
from app.translation.runners import InvalidReply, Reply, _line_id

MESSAGE_ROWS = 90
SESSION_ROWS = 1_800
LEFTOVER_ROWS = 300  # a start holds at most 100,000 tokens, so more lines than this are worth one of their own
CODEX_TOKENS = 4_400  # what Codex itself adds to a session's start
WORTH_LINES = 90
WORTH_PER_1000 = 3
QUOTES = re.compile("\"|(?<!\\w)'|'(?!\\w)")  # not an apostrophe inside a word
ALIKE = 0.5  # Japanese at least this similar may well have the same English

JOB = """\
You are the reviewer of an English translation of a Japanese visual novel. The English was written by a weaker \
translator who saw only a few lines at a time, and you are the last to compare it with the Japanese: what you leave \
wrong, the player reads. You get one route in story order, a part per message, and you remember all of it.

The English must be right about the story. Japanese leaves out subjects and objects, and the English had to choose. \
For every line, settle from the Japanese, the scene and what happened earlier, before you look at the English:
- Who does or feels this, to or about whom, whose is it? Who is "you", "we", "he", "she", "they"? Is someone spoken \
to, or spoken about?
- Who is narrating? The narrator is "I".
- When is it: already over, still true, or still to come? Which earlier event, person or thing does it point back to, \
and how did that really go?
- Is there an "if", a "not", an "only", a "maybe", a comparison, a reason, a number?
Then read the English as a player would, who sees no Japanese: does it say that, and do its "it", "that", "the \
first", "there" point at the right thing after the English before it?

Default to keep. Keep any line that gets the meaning across, even if it is looser or shorter than the Japanese. \
Change a line only to repair a real error: a fact, who does what to whom, a yes or no, a condition, a time, a number \
or a name that is changed, dropped or invented; English a player would take to mean something else; a wrong speaker \
voice; or a break of the glossary or the style guide. A dropped hedge, filler or repeated name, softer or stronger \
wording and restructuring within the line are what the style guide asks for, not errors. Change no more of the line \
than the repair needs, and keep it in the voice of the lines around it. The message box holds {{box}}: a changed line \
must fit it. Keep every [[T0]] placeholder unchanged in a sensible position.

Narration can switch to another character's point of view partway through a chunk, usually at a scene change. After \
such a switch, if the protagonist is not in the scene and the narration follows one character's own actions and \
thoughts, that character is narrating: those lines belong in that character's first person (I, my), even when the \
lines before them say she or he. While the protagonist is in the scene, or when the narration describes characters \
from outside, keep the person the earlier narration uses.
"""

LIST = """\
Each message holds JSON rows [id, speaker, Japanese, English]; a null speaker is narration. A row with null in place \
of its id is only there to be read: do not answer it. "(12 lines left out)" stands where lines are missing. Go \
through all rows in order. Reply with only a JSON object of the lines you change, {} if none: {"<id>": {"kind": \
"meaning" | "term" | "wording", "text": "<the corrected English>", "note": "<what was wrong, at most 12 words>"}}
"meaning": the English told the player something else than the Japanese does (who, whom, whose, when, if, not, a \
fact, a number, what a word points back to). "term": a name, a glossary entry or a style guide rule was broken. \
"wording": anything else, such as tone, a pause, a stutter, or closer to the Japanese."""

ASK = """\
The route is done. A check in code stopped the lines below: [id, speaker, Japanese, the English as it stands now, \
what the check says]. The check is a plain word search and is often wrong: it wants the listed glossary word even \
where the English rightly says "you" or leaves a name out.
For each line, look back at its scene. If the check found a real fault, repair it. If the listed word can stand in \
the line naturally, for example as the name someone is called by, put it in. Otherwise keep the line. Never change \
what the line says, and stay within {{box}}. Keep every [[T0]] placeholder unchanged in a sensible position.
Reply with only a JSON object, one entry per line below: {"<id>": {"text": "<the corrected English>"} or "keep"}
"""

TERMS_NOTE = """\
(A flexible entry gives the usual word; its note says when another wording is right. Both are correct English here, \
so neither is a reason to change a line that follows the note.)"""

READ_NOTE = "Read-through: nothing to change."
WORDING_NOTE = "Read-through: style suggestion, not used."
NO_REASON = "Read-through gave no reason."
NO_TEXT = "Read-through wanted a change but gave no new text."


class Row(NamedTuple):
    """One line as a session sees it, its texts ready to send: tags already masked."""

    id: int
    speaker: str | None  # the script's own tag, shown in rows
    speaker_en: str | None  # the name the export uses, shown in English text
    source: str
    english: str | None
    ask: bool  # a line to check; the others only go along
    out: bool  # kept from Codex: neither its text nor its id is ever shown, whatever `ask` says


class Message(NamedTuple):
    script: str
    first_row: int  # the number in the script of the first of `rows`, from 1
    rows: list[Row]
    lead: str  # the English of what lies between the message before and this one


Scripts = list[tuple[str, list[Row]]]  # (name, all its rows) in story order


# --- what a session hears ---


def _boxed(text: str, chars_per_line: int, lines_per_box: int) -> str:
    return text.replace("{{box}}", f"{lines_per_box} rows of {chars_per_line} characters")


def instructions_text(chars_per_line: int, lines_per_box: int) -> str:
    """Stands in front of a session's first message, not in the start: routes share the start."""
    return _boxed(f"{JOB}\n{LIST}", chars_per_line, lines_per_box)


def start_text(style_guide: str, characters: str, glossary: str, story: str) -> str:
    start = f"Style guide:\n{style_guide}\n\nCharacters:\n{characters}\n\nGlossary:\n{glossary}\n{TERMS_NOTE}"
    return f"{start}\n\nThe story before this route, in English:\n\n{story}" if story else start


def _with_gaps(rows: list[Row], show: Callable[[Row], object]) -> list:
    """What `show` gives for each row, with one mark in place of each run of rows kept out."""
    shown: list = []
    for is_out, run in groupby(rows, key=lambda row: row.out):
        group = list(run)
        if is_out:
            shown.append(f"({len(group)} line{'' if len(group) == 1 else 's'} left out)")
        else:
            shown.extend(show(row) for row in group)
    return shown


def _english_line(row: Row) -> str:
    name = row.speaker_en or row.speaker
    return f"{name}: {row.english}" if name else str(row.english)


def _english(scripts: Scripts) -> list[str]:
    """Each script's text in English; a script with nothing to show has none."""
    texts = []
    for name, rows in scripts:
        if lines := _with_gaps([row for row in rows if row.out or row.english], _english_line):
            texts.append("\n".join((f"## {name}", *lines)))
    return texts


def story_text(scripts: Scripts, max_tokens: int) -> str:
    """The scripts in English. Over the limit, whole scripts go, the furthest back first."""
    texts = _english(scripts)
    while texts and tokens("\n\n".join(texts)) > max_tokens:
        texts = texts[1:]
    return "\n\n".join(texts)


def tokens(text: str) -> int:
    """An estimate: four ASCII characters or one other character a token. For a whole start add `CODEX_TOKENS`: that
    came within 3% of the three starts measured."""
    ascii_chars = len(text.encode("ascii", "ignore"))
    return math.ceil(ascii_chars / 4) + len(text) - ascii_chars


def _json_rows(rows: list) -> str:
    return "[" + ",\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "]"


def message_text(message: Message) -> str:
    rows = _with_gaps(message.rows, lambda row: [row.id if row.ask else None, row.speaker, row.source, row.english])
    head = f"File {message.script}" + (f", from line {message.first_row}" if message.first_row > 1 else "")
    lead = f"The story in between, in English:\n\n{message.lead}\n\n" if message.lead else ""
    return f"{lead}{head}:\n{_json_rows(rows)}"


def closing_text(rows: list[tuple[Row, str]], chars_per_line: int, lines_per_box: int) -> str:
    """`rows` pairs each line with what stopped it; a row kept out is left out here too."""
    lines = [[row.id, row.speaker, row.source, row.english, why] for row, why in rows if not row.out]
    return _boxed(ASK, chars_per_line, lines_per_box) + _json_rows(lines)


# --- how a run is cut ---


def _shown(rows: list[Row]) -> int:
    return sum(not row.out for row in rows)


def _pieces(rows: list[Row]) -> list[tuple[int, int]]:
    """Where a script is cut, as (start, end). Rows kept out are not counted and stay with the rows before them."""
    counted = [at for at, row in enumerate(rows) if not row.out]
    count = max(1, round(len(counted) / MESSAGE_ROWS))
    step = max(1, math.ceil(len(counted) / count))
    starts = [0, *counted[step::step]]
    return list(zip(starts, [*starts[1:], len(rows)], strict=True))


def plan_sessions(scripts: Scripts, *, with_leftover: bool = False) -> list[list[Message]]:
    """The sessions of a route and their messages. All that stands before a session's first message (its script and
    `first_row`) belongs in that session's story: no message repeats it. `with_leftover`: a session may also hold what
    would be too small for one behind it."""
    limit = SESSION_ROWS + (LEFTOVER_ROWS if with_leftover else 0)
    sessions: list[list[Message]] = []
    used = 0  # rows of the current session, with those waiting in `between`
    between: Scripts = []  # read in English only, with the next message
    for script, rows in scripts:
        spans, sent = [], 0  # a message each: (its first row, where the piece with something to ask starts, its end)
        for start, end in _pieces(rows):
            if any(row.ask and not row.out for row in rows[start:end]):
                spans.append((sent, start, end))
                sent = end
        whole = _shown(rows[:sent])
        for first, asked, end in spans:
            size = _shown(rows[first:end])
            # a script goes into one session whole; only one too long for any is cut between its messages
            needed = whole if first == 0 and whole <= limit else size
            if not sessions or used + needed > limit:
                sessions.append([])
                used, between = 0, []
                if size > limit:  # more unasked rows than a session holds: they are left to its story too
                    first = asked
            sessions[-1].append(Message(script, first + 1, rows[first:end], "\n\n".join(_english(between))))
            used += _shown(rows[first:end])
            between = []
        between.append((script, rows[sent:]))
        used += _shown(rows[sent:])
    return sessions


def worth_it(ask: int, other_tokens: int) -> bool:
    """Whether checking `ask` lines pays for a session that has to read `other_tokens` besides them."""
    return ask >= WORTH_LINES and ask * 1000 >= WORTH_PER_1000 * other_tokens


# --- what a session says ---


def _reply(action: str, note: str | None, text: str = "") -> Reply:
    return Reply(text, note, {"action": action})


def _entries(reply: str, ids: tuple[int, ...]) -> dict[int, object]:
    """The answer's entries for `ids`, none for an empty object that stands alone. Read strictly, unlike other stages'
    replies: a line without an entry counts as read, so a reply cut off in the middle must not pass."""
    try:
        found = json.loads(reply[reply.find("{"):reply.rfind("}") + 1])
    except ValueError:
        raise InvalidReply("no usable answer") from None
    if not found and "".join(re.sub(r"```\w*", "", reply).split()) == "{}":
        return {}
    entries = {line_id: value for key, value in found.items() if (line_id := _line_id(key)) in ids}
    if not entries:  # also when all are about other messages: that says nothing about this one
        raise InvalidReply("no usable answer")
    return entries


def _is_keep(value: object) -> bool:
    """The word "keep" for an entry or as its text: an answer, never the line's new English."""
    text = value.get("text") if isinstance(value, dict) else value
    return isinstance(text, str) and text.strip().rstrip(".").lower() == "keep"


def _changed(value: object) -> Reply:
    if _is_keep(value):
        return _reply("keep", READ_NOTE)
    entry = value if isinstance(value, dict) else {}
    text, note = entry.get("text"), entry.get("note")
    reason = note.strip() if isinstance(note, str) else ""
    why = f" {reason.rstrip('.')}." if reason else ""
    has_text = isinstance(text, str) and bool(text.strip())
    if str(entry.get("kind")).strip().lower() == "wording":
        return _reply("keep", f"{WORDING_NOTE}{why}" + (f" Suggested: {text.strip()}" if has_text else ""))
    if not has_text:
        return _reply("flag", f"{NO_TEXT}{why}")
    return _reply("rewrite", reason or NO_REASON, text)


def parse_answer(reply: str, ids: tuple[int, ...]) -> dict[int, Reply]:
    """One reply per id, in the shape `apply_review` reads: the session lists only the lines it changes, so every other
    line was read and kept."""
    entries = _entries(reply, ids)
    return {i: _changed(entries[i]) if i in entries else _reply("keep", READ_NOTE) for i in ids}


def parse_closing(reply: str, ids: tuple[int, ...]) -> dict[int, Reply]:
    """The lines the closing answer settles, in the shape `apply_escalate` reads. The stage adds the note: that save
    turns an answer without one into a flag."""
    replies: dict[int, Reply] = {}
    for line_id, value in _entries(reply, ids).items():
        text = value.get("text") if isinstance(value, dict) else None
        if _is_keep(value):
            replies[line_id] = _reply("keep", None)
        elif isinstance(text, str) and text.strip():
            replies[line_id] = _reply("rewrite", None, text)
    if not replies:
        raise InvalidReply("no usable answer")
    return replies


class SameText:
    """Catches a change whose text belongs to another line of the session. Quote marks and hearts do not count, because
    saving a line adds them: a text read back from the database has some that the session's answer has not."""

    def __init__(self) -> None:
        self._first: dict[str, tuple[int, str]] = {}  # text -> the first line that used it and its Japanese

    def clash(self, line_id: int, text: str, source: str) -> int | None:
        """The first line changed to the same text, when its Japanese says something else."""
        first_id, first_source = self._first.setdefault(HEART.sub("", QUOTES.sub("", text)), (line_id, source))
        if first_id == line_id or SequenceMatcher(None, first_source, source).ratio() >= ALIKE:
            return None
        return first_id
