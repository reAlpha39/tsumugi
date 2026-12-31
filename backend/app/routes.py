"""The routes of a story: the lists of scripts one Route review session reads in order."""

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from graphlib import CycleError, TopologicalSorter
from itertools import pairwise
from os.path import commonprefix
from typing import Annotated, NamedTuple

from pydantic import BaseModel, StringConstraints

from app.importer import _file_key
from app.translation.explicit import H_FILE

MIN_LINES = 20  # a smaller group is a menu or a test script, not a route
MAX_LINKS = 12  # a script with more is a menu, a list of scenes or an engine file; the widest real branch seen is 8
# Parts of a script name that say what kind of scene it is, not whose route.
NOT_A_ROUTE = frozenset({"h", "sub", "ev", "ep", "after", "その"})
TEST_SCRIPT = re.compile(r"^(test|debug)|テスト|デバッグ|サンプル|動作確認|定義")  # 定義: a list of names or images
# How the groups every route reads first begin, in story order.
READ_FIRST = (("pro", "prologue", "プロローグ"), ("op", "start"), ("com", "common", "main", "共通"))
# A group with one of these words is read after all others, unless its scripts say more.
READ_LAST = frozenset({"ed", "end", "ending", "epi", "epilogue", "エピローグ", "badend", "ex", "extra", "omake", "おまけ", "番外編"})

RouteName = Annotated[str, StringConstraints(strip_whitespace=True)]  # "Nana" and "Nana " would look like one route


class StoryRoute(BaseModel):
    name: RouteName
    before: list[RouteName] = []  # the routes read first; those they read first come along (`read_before`)
    scripts: list[int] = []  # ScriptFile ids, in story order


def check_routes(routes: list[StoryRoute], script_ids: set[int]) -> None:
    """Raises ValueError, with the text the owner sees, for routes that no run could read in order."""
    names = [route.name for route in routes]
    if not all(names):
        raise ValueError("Give every route a name.")
    for name, count in Counter(names).items():
        if count > 1:
            raise ValueError(f'Two routes are named "{name}".')
    used = [script for route in routes for script in route.scripts]
    if len(used) != len(set(used)):
        raise ValueError("A script can be in one route only.")
    if not script_ids.issuperset(used):
        raise ValueError("A script in a route is not in this project.")
    for route in routes:
        for name in route.before:
            if name not in names:
                raise ValueError(f'"{route.name}" reads "{name}" first, but there is no route "{name}".')
    try:
        TopologicalSorter({route.name: route.before for route in routes}).prepare()
    except CycleError as e:
        one, other = e.args[1][:2]
        raise ValueError(f'"{one}" and "{other}" wait for each other.') from None


def _story_order(before: dict[str, list[str]]) -> list[str]:
    """Every route after all it reads first: down one branch to its end, then the next, branches in list order."""
    order: dict[str, None] = {}
    waiting = [name for name in reversed(before) if not before[name]]
    while waiting:
        name = waiting.pop()
        order[name] = None
        waiting += [other for other in reversed(before) if name in before[other] and order.keys() >= set(before[other])]
    return list(order)


def reading_order(routes: list[dict], paths: dict[int, str]) -> list[str]:
    """The paths of the routes' scripts in the order Read-through starts them: every route that is ready, then those
    that waited for them, where `_story_order` follows one branch to its end. A script that is gone is left out."""
    scripts = {route["name"]: route["scripts"] for route in routes}
    names = TopologicalSorter({route["name"]: route["before"] for route in routes}).static_order()
    return [paths[script] for name in names for script in scripts[name] if script in paths]


def read_before(routes: list[dict], name: str) -> list[dict]:
    """The routes a reader has read when this one starts, in story order: its "Read first", and what those read first."""
    by_name = {route["name"]: route for route in routes}
    story: list[dict] = []
    wanted = set(by_name[name]["before"])
    for other in reversed(_story_order({n: route["before"] for n, route in by_name.items()})):
        if other in wanted:
            story.append(by_name[other])
            wanted.update(by_name[other]["before"])
    return story[::-1]


def scope_names(routes: list[dict], file_ids: list[int] | None, script_ids: set[int]) -> list[str] | None:
    """What a run covers, for the Pipeline page: its whole routes, then what is left over. None without routes."""
    if not routes:
        return None
    if file_ids is None:
        return ["Whole game"]
    wanted = script_ids.intersection(file_ids)
    groups = [(route["name"], script_ids.intersection(route["scripts"])) for route in routes]
    outside = script_ids.difference(*(scripts for _, scripts in groups))
    groups.append(("Scripts not in a route", outside))
    whole = [(name, scripts) for name, scripts in groups if scripts and scripts <= wanted]
    names = [name for name, _ in whole]
    if rest := len(wanted.difference(*(scripts for _, scripts in whole))):
        names.append("1 other script" if rest == 1 else f"{rest} other scripts")
    return names


def _natural(name: str) -> list[str | int]:
    """Sort key that reads digit runs as numbers (`0_2` before `0_10`)."""
    return [int(part) if i % 2 else part for i, part in enumerate(re.split(r"(\d+)", name))]


def _group(name: str) -> str:
    """The first two words of a script name that can name a route, up to its scene number: after that, a word names a
    variant of the scene (`c01_03_b`). A number before the first word is passed over (`01_common_06`, `01愛子_05`)."""
    words: list[str] = []
    for i, part in enumerate(re.split(r"[_\-・ ]", name)):
        if part[:1].isdigit() and (words or i and part.isdigit()):
            break
        # Latin letters right behind a number are the scene's (`02h`), any other name is a name (`01愛子`).
        word, rest = re.match(r"(?:[\W\d]*(?=[^\W\da-z]))?([^\W\d]*)(.*)", part).groups()
        if word and word not in NOT_A_ROUTE:
            words.append(word)
            if rest[:1].isdigit():
                break
    return " ".join(words[:2])


def _rank(group: str) -> int:
    """Where a group stands in the story: the opening it is named like, or after all of them, or at the very end."""
    if not READ_LAST.isdisjoint(group.split()):
        return len(READ_FIRST) + 1
    return next((rank for rank, starts in enumerate(READ_FIRST) if group.startswith(starts)), len(READ_FIRST))


def _same_route(one: str, other: str) -> bool:
    """`yuki com` and `yuki` are parts of one route, `nana a` and `nana b` are not."""
    return f"{one} ".startswith(f"{other} ") or f"{other} ".startswith(f"{one} ")


class _Script(NamedTuple):
    id: int
    stem: str
    group: str  # whose route the name says it is, empty for a name of only numbers
    number: str  # what stands before the scene number: `01` in `01_17`, `s1` in `s1_01`
    lines: int
    is_h: bool


type _Links = dict[int, list[int]]


def _read_names(scripts: list[tuple[int, str, int]]) -> list[_Script]:
    """The scripts in natural name order."""
    files = sorted(((unicodedata.normalize("NFKC", _file_key(path)), script, lines) for script, path, lines in scripts),
                   key=lambda f: _natural(f[0]))
    # The shared start never ends inside a word or a number, or `ran` and `rena` would become `an` and `ena`.
    start = re.sub(r"[^\W_]+$", "", commonprefix([name.split(".")[0] for name, _, lines in files if lines >= MIN_LINES]))
    found = []
    for name, script, lines in files:
        stem = name.split(".")[0]
        own = stem.removeprefix(start)
        first, *more = re.split(r"[_\-]", own)
        number = first if more and re.fullmatch(r"[a-z]*\d+", first) else re.match(r"[^\W\d]*", first)[0]
        # The shared start can be all the name a script has.
        found.append(_Script(script, stem, _group(own) or _group(stem), number, lines, bool(H_FILE.search(name))))
    routes = {s.number for s in found if not s.group and s.number.isdigit()}
    return _without_shared_word([_with_one_name(s, routes) for s in found])


def _without_shared_word(scripts: list[_Script]) -> list[_Script]:
    """A first word that nearly all named scripts begin with (`sc_common`, `sc_nana`) names no route. The shared start
    misses it when a few other files have names of their own."""
    named = [s.group.split() for s in scripts if s.group and s.lines]
    word, count = Counter(words[0] for words in named).most_common(1)[0] if named else ("", 0)
    behind = {words[1] for words in named if words[0] == word and len(words) > 1}
    if 10 * count < 9 * len(named) or len(behind) < 3:
        return scripts
    return [s._replace(group=s.group.removeprefix(f"{word} ")) for s in scripts]


def _with_one_name(script: _Script, routes: Collection[str]) -> _Script:
    """A script with a name behind its number: the end of the route with that number (`02_epi_1` where `02_05` is), or
    a named route whose number counts its scenes or chapters (`01_com05`, `07_com02`)."""
    if not script.group or not script.number.isdigit():
        return script
    if script.number in routes and script.group in READ_LAST:
        return script._replace(group="")
    return script._replace(number="")


def _reached(start: int, links: _Links) -> set[int]:
    seen, waiting = {start}, [start]
    while waiting:
        new = [other for other in links.get(waiting.pop(), ()) if other not in seen]
        seen.update(new)
        waiting += new
    return seen


def _forward(starts: Iterable[int], links: _Links) -> tuple[_Links, set[int]]:
    """The links without those that lead back to a script on the way here (a loop, the way back to a menu), and the
    starts that no earlier start leads to."""
    ahead: _Links = defaultdict(list)
    is_done: dict[int, bool] = {}
    entries = set()
    for start in starts:
        if start in is_done:
            continue
        entries.add(start)
        is_done[start] = False
        path = [(start, iter(links.get(start, ())))]
        while path:
            script, rest = path[-1]
            other = next(rest, None)
            if other is None:
                is_done[script] = True
                path.pop()
            elif is_done.get(other) is not False:
                ahead[script].append(other)
                if other not in is_done:
                    is_done[other] = False
                    path.append((other, iter(links.get(other, ()))))
    return ahead, entries


def _maps(scripts: list[_Script], links: _Links) -> _Links:
    """The screens the story comes back to for its next scene, such as a map, with the first scene of each route they
    open. A gallery is come back to as well, but it opens h-scenes."""
    by_id = {s.id: s for s in scripts}
    maps = {}
    for script, others in links.items():
        back = [other for other in others if script in links.get(other, ())]
        if (len(others) > MAX_LINKS and by_id[script].lines < MIN_LINES and len(back) > 1
                and not any(by_id[other].is_h for other in others)):
            first: dict[str, int] = {}
            for s in scripts:
                if s.id in others:
                    first.setdefault(s.group, s.id)
            maps[script] = list(first.values())
    return maps


def _story_links(scripts: list[_Script], links: _Links) -> tuple[_Links, _Links]:
    """The links that carry the story forward: those of the game, and those with every script nothing leads to put
    behind the one before it by name."""
    into = Counter(other for others in links.values() for other in others)
    maps = _maps(scripts, links)
    links = {script: maps.get(script) or [other for other in others if into[other] <= MAX_LINKS or other in maps]
             for script, others in links.items()}
    links = {script: others for script, others in links.items() if len(others) <= MAX_LINKS}
    reach = {s.id: _reached(s.id, links) for s in scripts}
    # The story starts at the first script that leads to at least half of what any script leads to, and that no such
    # scene of another name leads to unless it leads back to it.
    most = max(map(len, reach.values()), default=0)
    wide = {s.id for s in scripts if 2 * len(reach[s.id]) >= most}
    later = {other.id for s in scripts if s.id in wide and s.lines >= MIN_LINES for other in scripts
             if other.id in reach[s.id] and s.id not in reach[other.id] and s.group != other.group}
    starts = [s.id for s in sorted(scripts, key=lambda s: (s.id not in wide, s.id in later, s.lines < MIN_LINES))]
    _, entries = _forward(starts, links)
    named = {script: list(others) for script, others in links.items()}
    for one, other in pairwise(scripts):
        if other.id not in entries or one.group != other.group or one.id in links.get(other.id, ()):
            continue
        if other.stem.startswith(one.stem) or (one.number == other.number
                                               and one.id not in _reached(other.id, named)):
            named.setdefault(one.id, []).append(other.id)
    ahead, _ = _forward(starts, named)
    own = {script: [other for other in others if other in links.get(script, ())] for script, others in ahead.items()}
    return {script: others for script, others in own.items() if others}, ahead


class _Parts:
    """The scripts split into parts of the story; joining two parts makes them one."""

    def __init__(self, scripts: list[_Script]) -> None:
        self.of = {s.id: s.id for s in scripts}  # in name order, so the first script of a part is its first by name

    def join(self, one: int, other: int) -> None:
        keep, gone = self.of[one], self.of[other]
        self.of = {script: keep if part == gone else part for script, part in self.of.items()}

    def take(self, part: int, scripts: Iterable[int]) -> None:
        """Moves scripts into a part. A part is always called by its first script, so what is left is named anew."""
        moved = self.of | dict.fromkeys(scripts, part)
        first: dict[int, int] = {}
        self.of = {script: first.setdefault(old, script) for script, old in moved.items()}

    def members(self) -> dict[int, list[int]]:
        found: dict[int, list[int]] = {}
        for script, part in self.of.items():
            found.setdefault(part, []).append(script)
        return found


def _split(scripts: list[_Script], links: _Links) -> tuple[dict[int, list[int]], list[tuple[int, int]]]:
    """The parts of the story as {part: its scripts}, and the links from one part to another as scripts."""
    by_id = {s.id: s for s in scripts}
    parts = _Parts(scripts)
    crossing = []
    for one, others in links.items():
        for other in others:
            a, b = by_id[one], by_id[other]
            # The names go on, and this is no choice between two numbers (`00_11` leads to `01_01` and `02_01`).
            if a.group == b.group and (len(others) == 1 or a.number == b.number):
                parts.join(one, other)
            else:
                crossing.append((one, other))
    first: dict[tuple[str, str], int] = {}
    for s in scripts:
        parts.join(first.setdefault((s.group, s.number), s.id), s.id)

    # A part nothing leads to belongs to the group it is named like, unless it is what leads to that group.
    entered = {parts.of[other] for one, other in crossing if parts.of[one] != parts.of[other]}
    leads_to: dict[int, set[str]] = defaultdict(set)
    for one, other in crossing:
        leads_to[parts.of[one]].add(by_id[other].group)
    linked = links.keys() | {other for others in links.values() for other in others}
    home: dict[str, int] = {}
    members = parts.members()
    for part in sorted(members, key=lambda part: part not in entered):
        group = by_id[members[part][0]].group
        if part in entered:
            home.setdefault(group, part)
        elif (group or not linked.isdisjoint(members[part])) and not (home.get(group) in entered
                                                                      and group in leads_to[part]):
            parts.join(home.setdefault(group, part), part)
    _join_chained(parts, by_id, links)
    _join_woven(parts, crossing)
    return parts.members(), crossing


def _join_chained(parts: _Parts, by_id: dict[int, _Script], links: _Links) -> None:
    """Joins a script whose name no other has to the one before it, when nothing else is played between or instead: such
    a name is the title of a scene. An opening keeps its own part."""
    count = Counter(s.group for s in by_id.values())
    follows = _only_ways(by_id, links)
    for one, other in follows.items():
        alone = [by_id[script].group for script in (one, other) if count[by_id[script].group] == 1]
        if alone and not any(_rank(group) < len(READ_FIRST) or TEST_SCRIPT.search(group) for group in alone):
            parts.join(one, other)
    # What is played between two scripts of a part belongs to that part, whatever its name says.
    for start in follows.keys() - follows.values():
        chain = [start]
        while chain[-1] in follows:
            chain.append(follows[chain[-1]])
        while chain:
            part = parts.of[chain[0]]  # read each time: `take` can rename a part
            last = max(i for i, script in enumerate(chain) if parts.of[script] == part)
            parts.take(part, chain[:last])
            chain = chain[last + 1:]


def _only_ways(by_id: dict[int, _Script], links: _Links) -> dict[int, int]:
    """{script: the one played right after it}, where neither has another way on or in. A script without text (a menu)
    is no way."""
    shown = {one: [other for other in others if by_id[other].lines] for one, others in links.items() if by_id[one].lines}
    into = Counter(other for others in shown.values() for other in others)
    return {one: others[0] for one, others in shown.items() if len(others) == 1 and into[others[0]] == 1}


def _join_woven(parts: _Parts, crossing: list[tuple[int, int]]) -> None:
    """Joins two parts the story goes back and forth between, when no other part leads to the smaller one: that would
    be a scene several routes visit."""
    while True:
        into: dict[int, set[int]] = defaultdict(set)
        for one, other in crossing:
            if parts.of[one] != parts.of[other]:
                into[parts.of[other]].add(parts.of[one])
        size = Counter(parts.of.values())
        pair = next(((big, small) for small in list(into) for big in into[small]
                     if into[small] == {big} and small in into.get(big, ()) and size[small] <= size[big]), None)
        if pair is None:
            return
        parts.join(*pair)


def _play_order(members: Collection[int], links: _Links) -> list[int]:
    """The scripts of one part, each after those that lead to it: down one branch, then the next, by name."""
    rank = {script: i for i, script in enumerate(members)}
    waits = Counter(other for script in members for other in links.get(script, ()) if other in rank)
    ready = {script for script in members if not waits[script]}
    order: list[int] = []
    while ready:
        after = ready.intersection(links.get(order[-1], ())) if order else ()
        script = min(after or ready, key=rank.__getitem__)
        ready.remove(script)
        order.append(script)
        for other in links.get(script, ()):
            if other in rank:
                waits[other] -= 1
                if not waits[other]:
                    ready.add(other)
    return order


def _h_scenes_behind_their_callers(order: list[int], links: _Links, h_scenes: Collection[int]) -> list[int]:
    """The play order with each h-scene right behind the last script that leads to it, and behind the h-scenes already
    there. A scene that a script only calls leads nowhere, so `_play_order` can leave it for the end of the part."""
    placed: list[int] = []
    for script in order:
        at = len(placed)
        if script in h_scenes:
            at = next((i + 1 for i in reversed(range(at)) if script in links.get(placed[i], ())), at)
            while at < len(placed) and placed[at] in h_scenes:
                at += 1
        placed.insert(at, script)
    return placed


def _with_h_scenes(routes: dict[str, StoryRoute], played: list[list[int]]) -> dict[str, StoryRoute]:
    """The routes with the h-scenes of their parts, given as the scripts of each part in play order. An h-scene goes to
    the route of the script before it, as a part can be cut into two routes, or of the first one after it."""
    route_of = {script: name for name, route in routes.items() for script in route.scripts}
    scripts: dict[str, list[int]] = {name: [] for name in routes}
    for part in played:
        name = next(route_of[script] for script in part if script in route_of)
        for script in part:
            name = route_of.get(script, name)
            scripts[name].append(script)
    return {name: route.model_copy(update={"scripts": scripts[name]}) for name, route in routes.items()}


def _endings(routes: dict[str, StoryRoute], links: _Links, lines: dict[int, int]) -> dict[str, StoryRoute]:
    """The parts that hold the ending without a route, each cut in two. That ending is what is played when the story
    could leave for one of the routes behind it for the last time and does not, so none of those routes reads it first."""
    cut = {}
    for name, route in routes.items():
        behind = [{*other.scripts} for other in routes.values() if name in other.before]
        way_out = {script: [i for i, others in enumerate(behind) if not others.isdisjoint(links.get(script, ()))]
                   for script in route.scripts}
        if len({i for led in way_out.values() for i in led}) < 2 or f"{name} End" in routes:
            continue
        leads_out = {script for script in route.scripts if any(way_out.get(other) for other in _reached(script, links))}
        last = [script for script in leads_out if way_out[script] and leads_out.isdisjoint({*links[script]} - {script})]
        stays = {other for script in last for other in links[script]}.difference(*behind)
        over = [reached for other in stays if leads_out.isdisjoint(reached := _reached(other, links))]
        ending = [script for script in route.scripts if any(script in reached for reached in over)]
        if sum(lines[script] for script in ending) >= MIN_LINES:
            cut[name] = route.model_copy(update={"scripts": [i for i in route.scripts if i not in ending]})
            cut[f"{name} End"] = StoryRoute(name=f"{name} End", before=[name], scripts=ending)
    return cut


def _ways_in(kept: list[int], order: dict[int, list[int]], crossing: list[tuple[int, int]]) -> dict[int, list[int]]:
    """{part: the kept parts that lead to its first script}, through any part that is no route, such as a menu."""
    part_of = {script: part for part, scripts in order.items() for script in scripts}
    outside = [(part_of[one], other) for one, other in crossing if part_of[one] != part_of[other]]
    led = {other for _, other in outside}
    first_led = {part: next((script for script in order[part] if script in led), None) for part in kept}
    routes_from = Counter(one for one, other in set(outside) if other in first_led.values())
    into: dict[int, list[int]] = defaultdict(list)
    for one, other in outside:
        part = part_of[other]
        # A jump further into a route is a visit, unless it is the first one known and the story splits there into
        # three routes or more.
        if part not in kept or other == order[part][0] or other == first_led[part] and routes_from[one] > 2:
            into[part].append(one)
    found = {}
    for part in kept:
        found[part] = []
        seen, waiting = {part}, into[part][::-1]
        while waiting:
            other = waiting.pop()
            if other not in seen:
                seen.add(other)
                if other in kept:
                    found[part].append(other)
                else:
                    waiting += into[other][::-1]
    return found


def _read_first(kept: list[int], ways_in: dict[int, list[int]], groups: dict[int, str],
                shared: dict[int, list[int]]) -> dict[int, list[int]]:
    """What each kept part reads first: the parts that lead to it, else what the names and speakers say."""
    before: dict[int, list[int]] = {part: [] for part in kept}
    led_to = set()
    for i, part in enumerate(kept):
        group = groups[part]
        rank = _rank(group)
        mine = [other for other in kept[:i] if group and groups[other] and _same_route(group, groups[other])]
        if mine:  # an extra of one route waits for that route only
            rank = min(rank, len(READ_FIRST))
        by_name = mine + [other for other in kept if group and _rank(groups[other]) < rank
                          and (groups[other] or rank > len(READ_FIRST))]
        for other in sorted(ways_in[part] or {*by_name, *shared.get(part, ())}, key=kept.index):
            if part not in _reached(other, before):  # never a circle
                before[part].append(other)
        if ways_in[part] and before[part]:
            led_to.add(part)
    # Several ways into a route are a choice between them, so a reader is sure only of what all of them read.
    sure = {part: set.intersection(*(_reached(other, before) for other in before[part]))
            for part in led_to if len(before[part]) > 1}
    before |= {part: sorted(shared, key=kept.index) for part, shared in sure.items() if shared}
    # What most routes read first is common to all, also to one whose way in is not known. Where the names say what it
    # reads, only the game's own links can add to it.
    linked, likely = _common(before, led_to), _common(before, kept[1:])
    for i, part in enumerate(kept):
        if part not in led_to and part not in likely and _rank(groups[part]) >= len(READ_FIRST):
            others, more = (kept[:i], linked) if before[part] else (kept, [*linked, *likely])
            before[part] = [other for other in others if other in before[part]
                            or other in more and part not in _reached(other, before)]
    return before


def _common(before: dict[int, list[int]], routes: Collection[int]) -> list[int]:
    """The parts at least half of these routes read first."""
    read = Counter(other for part in routes for other in _reached(part, before) - {part})
    return [part for part, n in read.items() if n > 1 and 2 * n >= len(routes)]


def _heard(kept: list[int], shown: dict[int, list[int]], speakers: dict[int, dict[str, int]]) -> dict[int, Counter]:
    """How many lines each person speaks in a part, without who is heard in over two thirds of
    the parts: the story's own hero."""
    heard = {part: sum((Counter(speakers.get(script)) for script in shown[part]), Counter()) for part in kept}
    parts_of = Counter(who for lines in heard.values() for who, _ in lines.most_common(2))
    return {part: Counter({who: n for who, n in lines.items() if 3 * parts_of[who] <= 2 * len(kept)})
            for part, lines in heard.items()}


def _leads(heard: dict[int, Counter]) -> dict[int, str]:
    """Whose route each part is: the one who speaks at least two fifths of it."""
    top = {part: lines.most_common(1)[0] for part, lines in heard.items() if lines}
    return {part: who for part, (who, n) in top.items() if 5 * n >= 2 * heard[part].total()}


def _shared_parts(kept: list[int], heard: dict[int, Counter]) -> dict[int, list[int]]:
    """For each part one person leads, the parts before all of these where that person and two others who lead a part
    speak the most: the part of the story all their routes have in common."""
    leads = _leads(heard)
    first = min((kept.index(part) for part in leads), default=0)
    top = {part: {name for name, _ in heard[part].most_common(3)} for part in kept[:first]}
    return {part: [other for other, names in top.items() if who in names and len(names.intersection(leads.values())) == 3]
            for part, who in leads.items()}


def _titles(kept: list[int], groups: dict[int, str], numbers: dict[int, str], leads: dict[int, str]) -> dict[int, str]:
    """A name for each part: whose route it is, else its number, else that it is the story."""
    count = Counter(groups[part] for part in kept)
    routes_of = Counter(leads.values())
    titles: dict[int, str] = {}
    for part in kept:
        own = groups[part] if count[groups[part]] == 1 else numbers[part] or groups[part]
        title, n = (own or "story").title(), 2
        if own.isdigit() and routes_of[leads.get(part)] == 1:
            title = leads[part]
        while title in titles.values():
            title, n = f"{(own or 'story').title()} {n}", n + 1
        titles[part] = title
    return titles


def _part_name(groups: list[str], first: str) -> str:
    """What a part is called by the names of its scripts: its opening's name, else the name most of them have, else the
    word the first scene begins with."""
    opening = next((group for group in groups if _rank(group) < len(READ_FIRST)), None)
    if opening is not None or len(set(groups)) == 1:
        return opening or first
    name, count = Counter(groups).most_common(1)[0]
    return name if count > 1 else first.split(" ")[0]


def suggest_routes(scripts: list[tuple[int, str, int]], links: _Links | None = None,
                   speakers: dict[int, dict[str, int]] | None = None, flow: _Links | None = None, *,
                   h_scenes: bool = False) -> list[StoryRoute]:
    """Routes read from the script names, as (id, relative path, live lines), from which script leads to which, and
    from how many lines each person speaks in a script. The names say which scripts belong together, the links where a
    route starts, what it reads first and its order, the speakers whose route a number is and what routes share.
    Test scripts and small parts stay out, and so do h-scenes. With `h_scenes` those of a route's own part are listed in
    it, but they still have no say in what the routes are. Empty when less than half of the story finds a place. `flow`
    is for links that leave scenes out: they only say where the ending without a route is."""
    named = _read_names(scripts)
    by_id = {s.id: s for s in named}
    own, ahead = _story_links(named, links or {})
    members, crossing = _split(named, own)
    linked = own.keys() | {other for others in own.values() for other in others}
    order = {part: _play_order(scripts_, ahead) for part, scripts_ in members.items()}
    shown = {part: [i for i in scripts_ if by_id[i].lines and not by_id[i].is_h] for part, scripts_ in order.items()}
    # The first script long enough to be a scene names the route.
    lead = {part: next((by_id[i] for i in ids if by_id[i].lines >= MIN_LINES), by_id[ids[0]])
            for part, ids in shown.items() if ids}
    groups = {part: _part_name([by_id[i].group for i in shown[part]], first.group) for part, first in lead.items()}
    numbers = {part: first.number for part, first in lead.items()}
    lines = {part: sum(by_id[i].lines for i in ids) for part, ids in shown.items()}
    kept = [part for part in members
            if lines[part] >= MIN_LINES and (groups[part] or not linked.isdisjoint(members[part]))
            and not TEST_SCRIPT.search(groups[part])]
    if 2 * sum(lines[part] for part in kept) < sum(lines.values()):
        return []
    kept.sort(key=lambda part: _rank(groups[part]))
    # A scene of another route played in between says nothing about whose part this is.
    own_scenes = {part: [i for i in shown[part] if by_id[i].group == groups[part]] or shown[part] for part in kept}
    heard = _heard(kept, own_scenes, speakers or {})
    before = _read_first(kept, _ways_in(kept, order, crossing), groups, _shared_parts(kept, heard))
    titles = _titles(kept, groups, numbers, _leads(heard))
    routes = {titles[part]: StoryRoute(name=titles[part], before=[titles[other] for other in before[part]],
                                       scripts=shown[part]) for part in kept}
    # From all links, also those of a script with many ways out: an ending is where none is left.
    routes |= _endings(routes, flow or links or {}, {s.id: s.lines for s in named})
    if h_scenes:  # last, so they change nothing about the routes
        are_h = {s.id for s in named if s.is_h}
        played = [_h_scenes_behind_their_callers(order[part], ahead, are_h) for part in kept]
        routes = _with_h_scenes(routes, [[i for i in part if by_id[i].lines] for part in played])
    return [routes[name] for name in _story_order({name: route.before for name, route in routes.items()})]
