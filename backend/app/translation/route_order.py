"""Which routes a route takes for granted and does not read first yet. No jump between the scripts says so: a last route
that looks back on the others, an epilogue under a name of its own. So the Reference runner reads how each part begins
and ends, then each part it names whole, and only what a line of the part itself proves is kept. Nothing here is saved."""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from difflib import SequenceMatcher
from itertools import accumulate
from typing import NamedTuple

from app.db.models import Project, ScriptFile
from app.explicit_scripts import scripts_left_out
from app.projects import ProjectContext
from app.routes import StoryRoute, read_before
from app.translation.explicit import is_explicit
from app.translation.route_prompt import Row, Scripts
from app.translation.route_rows import load_rows
from app.translation.runners import ChunkRequest, Reply, Runner, RunnerError

FIRST_ROWS = 100  # every case known shows itself this early in the part, or at the start of one of its later scenes
SCENE_ROWS = 12  # at the least, when not all scenes fit
END_ROWS = 12
PART_CHARS = 8_000  # of one part's text; a Japanese character is about one token
REQUEST_CHARS = 120_000  # for a runner without a limit of its own
ASKED = 5  # parts in one request of the first read; with a dozen one call takes ten minutes
OTHER_CHARS = 4_000  # of every part not asked about: how it begins and ends
OUTLINE_CHARS = 300  # with less room than this its name has to do
MIN_QUOTE = 6  # characters, without spaces and tags
SLIP = 0.8  # how much of a quote that is not in the text must still agree with one line of it

RULES = """You put the story of a Japanese visual novel in reading order. Its scripts are sorted into numbered parts: the common story, the routes, side stories, epilogues. An editor who knows only the common story is given one part at a time, together with the parts it "reads now". For some parts that list misses a part whose events it takes for granted.

A part misses another one that must have happened before it:
- it goes on where another part ended: an epilogue, life together after a route, a harem that grew out of one heroine's route, scenes after a capture or a wedding shown in another part;
- it looks back on other parts: a last route whose hero remembers the other routes or the other worlds, an afterword to the whole story;
- it opens in a state that another part brings about: they already are a couple, somebody is gone, a secret is out.
A part made of separate scenes may follow several parts, each scene another one. A scene in which the hero just meets or spends time with somebody follows none.

These are no reason to name a part:
- the same people appear in both, or both have the same heroine;
- both are choices at the same point, so a player sees one or the other;
- something is remembered from the common story, from childhood or from before the game began;
- talk of other worlds, other times or what might have been, when it does not tell who or what of that part is meant;
- the two are only alike, or one stands later in the list.
Most parts miss nothing."""

QUOTE = """The quote is one line copied exactly from the text of the part you are asked about (not of the other part), and it must show by itself, or with the lines next to it, that this other part came first. Give each part you name the line that is about it."""

SYSTEM = f"""{RULES}

For each part you are asked about, name every OTHER part that it misses. What you name is read again in full before it counts, so name it also when you only suspect it. Answer with one JSON object from the number of each part you are asked about to:
- "text": one short English sentence that says why, or "Nothing missing."
- "reads": a list, empty when nothing is missing, of {{"part": number, "quote": "..."}}. {QUOTE}
Write no other text.
Example: {{"4": {{"text": "Nothing missing.", "reads": []}}, "5": {{"text": "One scene is set after the wedding of route 2, another after the operation in route 3.", "reads": [{{"part": 2, "quote": "式を挙げてから、もう一か月になる。"}}, {{"part": 3, "quote": "手術が終わって、彼女はよく笑うようになった。"}}]}}}}"""

AGAIN = f"""{RULES}

You are asked about one part. You get its text, or as much of it as fits, and how every other part begins and ends. Go through the text scene by scene, to the last one; a line "## name" starts a scene. Decide for each scene on its own which parts must have happened before it that are not read yet. Two questions first, for every part you think of:
- Does the scene, or a stretch of it, go on from that part, or is it about what happened there? One line in passing, which a reader can follow without that part, is no reason.
- Does it happen in that part? When that part looks back on it as well, or tells what came of it later, both know it from earlier, perhaps from an earlier game, and that is no reason.
When you are not sure, leave it out. Then answer with one JSON object from the number of the part to:
- "scenes": an object from the name of every scene to the list of the numbers of those parts, empty when there is none;
- "text": one short English sentence that says why, or "Nothing missing."
- "reads": a list of {{"part": number, "told": "...", "quote": "..."}} with every part named under "scenes" once, empty when there is none. "told" says in a few English words what happens in that other part, by what you see of it, that this part takes for granted; when you see nothing there that fits, do not name it. {QUOTE}
Write no other text.
Example: {{"5": {{"scenes": {{"after_01": [2], "after_02": [3], "after_03": []}}, "text": "One scene is set after the wedding of route 2, another after the operation in route 3.", "reads": [{{"part": 2, "told": "They marry at its end.", "quote": "式を挙げてから、もう一か月になる。"}}, {{"part": 3, "told": "She has the operation.", "quote": "手術が終わって、彼女はよく笑うようになった。"}}]}}}}"""

_TAG = re.compile(r"\[\[T\d+\]\]")  # how `mask` shows an engine code
_READING = re.compile(r"《[^》]*》")  # and this the reading of a word, which a quote may leave out
_LOOSE = re.compile(r"[\s「」『』（）()]")  # a quote may stop in the middle of a spoken line and close it itself
_SPEAKER = re.compile(r"^[^「:：]{1,20}[:：]\s*")


class Part(NamedTuple):
    name: str
    before: list[str]
    scripts: Scripts


class Link(NamedTuple):
    """`route` has to read `reads` first: line `line_id` of it says so."""

    route: str
    reads: str
    line_id: int
    quote: str
    why: str


class Found(NamedTuple):
    """`unproven`: the (route, reads) pairs the runner named without a line that shows them."""

    links: list[Link]
    unproven: list[tuple[str, str]]


# --- what the runner is shown ---


def _source(row: Row) -> str:
    return _TAG.sub("", row.source)


def _text(row: Row) -> str:
    return f"{row.speaker}: {_source(row)}" if row.speaker else _source(row)


def _shown_lines(part: Part) -> list[tuple[str, list[str]]]:
    scripts = [(name, [_text(row) for row in rows if not row.out and _source(row).strip()]) for name, rows in part.scripts]
    return [(name, lines) for name, lines in scripts if lines]


def _end(part: Part) -> str:
    lines = [line for _, lines in _shown_lines(part) for line in lines][-END_ROWS:]
    return "\n".join(["How it ends:", *lines])


def _detail(part: Part, limit: int) -> str:
    """The first lines of the part, the first ones of each later scene, as many as fit, and its end."""
    scenes = _shown_lines(part)
    if not scenes:
        return "(no text)"
    end = _end(part)
    whole = "\n".join(line for name, lines in scenes for line in (f"## {name}", *lines))
    if len(whole) <= limit:
        return whole

    def starts(rows: int) -> list[str]:
        shown, left = [], FIRST_ROWS
        for name, lines in scenes:
            shown.append("\n".join([f"## {name}", *lines[:max(left, rows)]]))
            left -= len(lines)
        return [shown[0][:limit // 2], *shown[1:]]

    def fits(texts: list[str]) -> bool:
        return sum(len(text) + 1 for text in texts) + len(end) <= limit

    for rows in range(FIRST_ROWS, SCENE_ROWS, -8):
        if fits(texts := starts(rows)):
            return "\n".join([*texts, end])
    first, *later = starts(SCENE_ROWS)
    for count in range(len(later), -1, -1):  # the most scenes that fit, spread over the part, the last one among them
        picked = [later[(n + 1) * len(later) // count - 1] for n in range(count)]
        if fits([first, *picked]):
            break
    return "\n".join([first, *picked, end])


def _head(number: int, part: Part) -> str:
    speakers = Counter(row.speaker for _, rows in part.scripts for row in rows if row.speaker and not row.out)
    who = ", ".join(name for name, _ in speakers.most_common(4)) or "narration"
    lines = sum(len(rows) for _, rows in part.scripts)
    return f"{number}. {part.name} (reads now: {', '.join(part.before) or 'nothing'}; {lines} lines; most heard: {who})"


def _outline(part: Part, limit: int) -> str:
    """How another part begins and ends; what stands between is what the reader has to take from its end."""
    lines = [line for _, lines in _shown_lines(part) for line in lines]
    if sum(len(line) + 1 for line in lines) <= limit:
        return "\n".join(lines)

    def some(lines: Iterable[str], limit: int) -> list[str]:
        sizes = accumulate(len(line) + 1 for line in lines)
        return [line for line, size in zip(lines, sizes) if size <= limit]

    return "\n".join(["How it begins:", *some(lines, limit // 4), "How it ends:", *reversed(some(lines[::-1], limit * 3 // 4))])


def _request(system: str, parts: Sequence[Part], asked: Sequence[int], cap: int | None, limit: int) -> ChunkRequest:
    """The parts asked about, each with at most `limit` characters of its text, after how all the others begin and end."""
    heads = [_head(number, part) for number, part in enumerate(parts, start=1)]
    is_one = len(asked) == 1
    ask = f"Which parts does part {asked[0]} miss?" if is_one else f"Which parts do these miss: {', '.join(map(str, asked))}?"
    room = (cap or REQUEST_CHARS) - len(system) - sum(len(head) + 40 for head in heads) - len(ask)
    own = {n: _detail(parts[n - 1], min(limit, room // 2 if is_one else room * 2 // 3 // len(asked))) for n in asked}
    share = min(OTHER_CHARS, (room - sum(map(len, own.values()))) // max(len(parts) - len(asked), 1))
    others = [f"{head}\n{_outline(part, share)}" if share >= OUTLINE_CHARS else head
              for n, (head, part) in enumerate(zip(heads, parts, strict=True), start=1) if n not in own]
    texts = ["The other parts:", *others, f"The part{'' if is_one else 's'} you are asked about:", *(f"{heads[n - 1]}\n{text}" for n, text in own.items()), ask]
    return ChunkRequest(system, "\n\n".join(texts), tuple(asked))


def order_requests(parts: Sequence[Part], cap: int | None) -> list[ChunkRequest]:
    """The first read: every part but the first is asked about once. `cap` is the most characters the runner can send."""
    room = (cap or REQUEST_CHARS) - len(SYSTEM) - sum(len(_head(n, part)) + 40 for n, part in enumerate(parts, start=1))
    size = max(1, min(ASKED, room * 2 // 3 // (PART_CHARS // 2)))
    numbers = range(2, len(parts) + 1)
    return [_request(SYSTEM, parts, numbers[at:at + size], cap, PART_CHARS) for at in range(0, len(numbers), size)]


def second_request(parts: Sequence[Part], number: int, cap: int | None) -> ChunkRequest:
    """One part again, with as much of its text as fits."""
    return _request(AGAIN, parts, [number], cap, cap or REQUEST_CHARS)


# --- what is kept of the answer ---


def _bare(text: str) -> str:
    return _LOOSE.sub("", _READING.sub("", _TAG.sub("", text)))


def _almost(part: Part, quote: str) -> Row | None:
    """The line a quote was copied from with a small slip: another speaker in front of it, a name for "she"."""
    said = _bare(_SPEAKER.sub("", quote))
    best, alike = None, SLIP
    for row in (row for _, rows in part.scripts for row in rows if not row.out):
        match = SequenceMatcher(None, said, _bare(row.source), autojunk=False)
        if match.real_quick_ratio() >= alike and match.quick_ratio() >= alike and (ratio := match.ratio()) >= alike:
            best, alike = row, ratio
    return best


def _quoted_line(part: Part, quote: object) -> tuple[int, str] | None:
    """The line of the part the quote begins in, and the quote as the script has it; None for one that is not there."""
    if not isinstance(quote, str) or len(_bare(said := _SPEAKER.sub("", quote))) < MIN_QUOTE:
        return None
    for _, rows in part.scripts:
        # A spoken line is shown behind its speaker and may be copied with it; so may several lines at once.
        for as_text, wanted in ((_source, said), (_text, quote)):
            shown = [(row.id, _bare(as_text(row))) for row in rows if not row.out]
            at = "".join(text for _, text in shown).find(_bare(wanted))
            if at < 0:
                continue
            for line_id, text in shown:
                if at < len(text):
                    return line_id, _TAG.sub("", wanted).strip()
                at -= len(text)
    row = _almost(part, quote)
    return (row.id, _source(row).strip()) if row and len(_bare(row.source)) >= MIN_QUOTE else None


def _reads(reply: Reply | None) -> list[dict]:
    """The parts an answer names, each with a number for "part"; what has another shape is passed over."""
    reads = reply.extra.get("reads") if reply else None
    return [{**read, "part": int(read["part"])} for read in (reads if isinstance(reads, list) else [])
            if isinstance(read, dict) and str(read.get("part")).isdecimal()]


def _claims(parts: Sequence[Part], replies: Mapping[int, Reply]) -> Found:
    links: dict[tuple[str, str], Link] = {}
    unproven: dict[tuple[str, str], None] = {}
    for number, part in enumerate(parts, start=1):
        reply = replies.get(number)
        for read in _reads(reply):
            if not 0 < read["part"] <= len(parts) or read["part"] == number:
                continue
            name = parts[read["part"] - 1].name
            if (line := _quoted_line(part, read.get("quote"))) is None:
                unproven[part.name, name] = None
            else:
                links.setdefault((part.name, name), Link(part.name, name, *line, reply.text.strip()))
    return Found(list(links.values()), [pair for pair in unproven if pair not in links])


def proven_links(parts: Sequence[Part], replies: Mapping[int, Reply]) -> Found:
    """The links a line of the part itself proves, that make no circle and that say something new."""
    claimed, unproven = _claims(parts, replies)
    pairs = {(link.route, link.reads) for link in claimed}
    before = {part.name: list(part.before) for part in parts}

    def read(name: str, before: dict[str, list[str]]) -> set[str]:
        return {route["name"] for route in read_before([{"name": n, "before": b} for n, b in before.items()], name)}

    kept = []
    for link in claimed:
        # Two parts that each say they come after the other: the reader was not sure of either.
        if (link.reads, link.route) in pairs or link.route in read(link.reads, before) | {link.reads}:
            unproven.append((link.route, link.reads))
            continue
        before[link.route].append(link.reads)
        kept.append(link)

    def comes_along(link: Link) -> bool:
        without = [name for name in before[link.route] if name != link.reads]
        return link.reads in read(link.route, {**before, link.route: without})

    had = {part.name: part.before for part in parts}
    return Found([link for link in kept if link.reads not in had[link.route] and not comes_along(link)],
                 [(route, reads) for route, reads in unproven if reads not in read(route, before)])


def _guarded(scripts: Scripts) -> Scripts:
    """Without its codes, as `_text` shows it, a line can hold a word that the guard did not see in it."""
    return [(name, [row._replace(out=row.out or is_explicit(_text(row))) for row in rows]) for name, rows in scripts]


def read_parts(ctx: ProjectContext, routes: Sequence[StoryRoute], *, guard: bool) -> list[Part]:
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        paths = dict(db.query(ScriptFile.id, ScriptFile.relative_path).all())
        skip = scripts_left_out(ctx.dir / "source", project, paths, guard=guard)
        loaded = [load_rows(db, project, [(i, paths[i]) for i in route.scripts], guard=guard, skip=skip).scripts for route in routes]
    return [Part(route.name, route.before, _guarded(scripts) if guard else scripts) for route, scripts in zip(routes, loaded, strict=True)]


def find_links(ctx: ProjectContext, routes: Sequence[StoryRoute], runner: Runner, *, guard: bool) -> Found:
    """What these routes still have to read first. Raises RunnerError when the runner fails."""
    parts = read_parts(ctx, routes, guard=guard)
    try:
        return read_order(parts, runner)
    except RunnerError as e:
        if e.reason != "blocked" or guard:
            raise
    parts = read_parts(ctx, routes, guard=True)  # a prompt filter refused it: once more, without its explicit lines
    return read_order(parts, runner)


def _answer(parts: Sequence[Part], request: ChunkRequest, runner: Runner) -> dict[int, Reply]:
    """An answer for every part asked about: a missing one would look like a part that misses nothing."""
    replies = runner.translate(request).replies
    if not replies.keys() >= set(request.line_ids):
        replies = replies | runner.translate(request).replies
    if left := [f'"{parts[n - 1].name}"' for n in request.line_ids if n not in replies]:
        raise RunnerError(f"no answer for {', '.join(left)}")
    return {n: replies[n] for n in request.line_ids}


def _at_once[Q, A](ask_one: Callable[[Q], A], questions: Sequence[Q], runner: Runner) -> list[A]:
    pool = ThreadPoolExecutor(max(1, min(getattr(runner, "max_concurrency", 1), len(questions))))
    try:
        return list(pool.map(ask_one, questions))
    finally:
        pool.shutdown(cancel_futures=True)  # after an error the questions not sent yet are not sent


def ask(parts: Sequence[Part], runner: Runner) -> dict[int, Reply]:
    """The first read: all parts, a few requests."""
    requests = order_requests(parts, getattr(runner, "prompt_cap", None))
    answers = _at_once(lambda request: _answer(parts, request, runner), requests, runner)
    return {n: reply for replies in answers for n, reply in replies.items()}


def _named(parts: Sequence[Part], replies: Mapping[int, Reply]) -> set[str]:
    """The parts that by these answers miss something, proven or not, that they do not read already."""
    routes = [{"name": part.name, "before": part.before} for part in parts]
    links, unproven = _claims(parts, replies)
    pairs = [*((link.route, link.reads) for link in links), *unproven]
    return {route for route, reads in pairs if reads not in {read["name"] for read in read_before(routes, route)}}


def _numbers(reply: Reply) -> frozenset[int]:
    return frozenset(read["part"] for read in _reads(reply))


def _agreed(replies: Sequence[Reply]) -> Reply:
    """One answer with what two of these name, and every line they quote for it."""
    votes = Counter(number for reply in replies for number in _numbers(reply))
    kept = {number for number, count in votes.items() if count > 1}
    best = next((reply for reply in replies if _numbers(reply) == kept), replies[0])
    return replace(best, extra={"reads": [read for reply in (best, *replies) for read in _reads(reply) if read["part"] in kept]})


def read_order(parts: Sequence[Part], runner: Runner) -> Found:
    """The first read is good at which parts miss something and not at what: asked about several parts at once, it may
    stop at the first scene of an epilogue. So each part it names is read again, alone and whole, and that answer
    counts. One read in four or so still adds or drops a link: two are made, and where they differ a third decides."""
    first = ask(parts, runner)
    named = _named(parts, first)
    cap = getattr(runner, "prompt_cap", None)
    requests = {number: second_request(parts, number, cap) for number, part in enumerate(parts, start=1) if part.name in named}
    reads: dict[int, list[Reply]] = {number: [] for number in requests}
    failures: dict[int, RunnerError] = {}

    def read_one(number: int) -> Reply | None:
        try:
            return _answer(parts, requests[number], runner)[number]
        except RunnerError as e:
            if e.reason in ("blocked", "quota"):  # the other calls would end the same way
                raise
            failures[number] = e
            return None

    def read(numbers: Sequence[int]) -> None:
        for number, reply in zip(numbers, _at_once(read_one, numbers, runner), strict=True):
            if reply is not None:
                reads[number].append(reply)

    read([*requests, *requests])
    read([number for number, replies in reads.items() if len(replies) < 2 or len({_numbers(reply) for reply in replies}) > 1])
    if left := [number for number, replies in reads.items() if len(replies) < 2]:
        raise failures[left[0]]
    return proven_links(parts, first | {number: _agreed(replies) for number, replies in reads.items()})
