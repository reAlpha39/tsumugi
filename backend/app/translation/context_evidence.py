"""The Reference run's request for the style guide's Context line, and the check of its reply (pure)."""

import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence

from app.db.models import Character, Line
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.translation.candidates import find_candidates, plain_text
from app.translation.runners import ChunkRequest, Reply
from app.translation.speakers import is_placeholder

CONTEXT_MAX = 600
WINDOWS, WIN_LEN, MIN_FILE = 16, 6, 20
SAMPLE_CUT = 160
TOP_SPEAKERS, TOP_TERMS, FILE_NAMES = 12, 30, 40
PRONOUNS = ("俺", "僕", "私", "わたし", "あたし", "うち")

CONTEXT_SYSTEM = """You write the Context line of a visual novel translation style guide. Translators of every line read it, so it must be right.
From the evidence, write at most three plain English sentences, 450 characters at most:
1. The premise: the protagonist (gender, role), where and when the story is set, and the situation that drives it. State dark, sexual or adult premises plainly; do not soften them.
2. The cast: one heroine or several, and how they relate to the protagonist.
3. The tone.
Name no character and romanize no Japanese word: say "the protagonist", "his younger sister", "the heroines". Write no Japanese characters. Do not mention file names or the evidence itself.
Use only what the evidence shows. The samples are scattered through the game, so do not build the premise on one scene; leave out what you cannot tell.
Reply with only one JSON object:
{"1": {"text": "<the sentences>", "note": "<what you based it on, one sentence>"}}
Write no other text."""

H_FILE = re.compile(r"(?i)(_h[._]|\dh\.|^h_|_h$)")
HEARTS = re.compile(r"[♥♡❤]")
# ponytail: a fixed word list (it also matches `ユイット`; a dropped line only costs a sample).
# Upgrade path: a per-game list, or the runner's own block signal.
EXPLICIT = re.compile(
    "ペニス|チンポ|チンチン|ちんぽ|おちんちん|マンコ|まんこ|オマンコ|クリトリス|精液|ザーメン|射精|挿入|膣|子宮|乳首"
    "|フェラ|セックス|アナル|ケツマンコ|イク|イッちゃ|イっちゃ|陰毛|勃起|愛液|潮吹|中出し|精子|おっぱい|パイズリ"
    "|処女膜|絶頂|犯さ|犯し|レイプ|輪姦|性器|肉棒|おしっこ|オシッコ|イッ|ァー|ンッ|ぁっ|ぁん"
)
_FILE_SUFFIX = re.compile(r"\.(ks\.scn|txt\.scn|ks|scn|bgi|ws2|ss|ast|lua|ybn)$")
_NOT_ENGLISH = re.compile(r"[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ<]")


def _base_name(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]


def _label(line: Line) -> str:
    return (line.speaker_raw or "").strip() or "narration"


def _is_explicit(text: str) -> bool:
    return bool(HEARTS.search(text) or EXPLICIT.search(text))


def _windows(lines: Sequence[Line], paths: Mapping[int, str], config: ParserConfig) -> list[list[Line]]:
    """16 windows of 6 lines from files of 20+ lines, none from an h-scene file, none holding explicit text."""
    by_file: dict[int, list[Line]] = defaultdict(list)
    for line in sorted(lines, key=lambda l: (l.file_id, l.ordinal or 0, l.id)):
        h_file = H_FILE.search(_base_name(paths.get(line.file_id, "")))
        if line.line_type != "choice" and line.status != ORPHANED and not h_file:
            by_file[line.file_id].append(line)
    files = [f for f in sorted(by_file) if len(by_file[f]) >= MIN_FILE]
    if not files:
        return []
    plan: Counter[int] = Counter(files[k * len(files) // WINDOWS] for k in range(WINDOWS))
    out: list[list[Line]] = []
    for f in files:
        count, rows = plan[f], by_file[f]
        for j in range(count):
            start = max(0, min(len(rows) - WIN_LEN, int((j + 0.5) / count * len(rows)) - WIN_LEN // 2))
            out.append(rows[start : start + WIN_LEN])
    return [w for w in out if not any(_is_explicit(plain_text(l, config)) for l in w)]


def _facts(
    lines: Sequence[Line], paths: Mapping[int, str], characters: Sequence[Character], config: ParserConfig
) -> str:
    english = {c.name_jp: c.name_en for c in characters if c.name_jp and c.name_en}
    live = [l for l in lines if l.status != ORPHANED and l.line_type != "choice"]
    speakers = Counter(l.speaker_raw.strip() for l in live if (l.speaker_raw or "").strip())
    top = [f"{s}{f' ({english[s]})' if s in english else ''}: {n}" for s, n in speakers.most_common(TOP_SPEAKERS)]
    narration = [plain_text(l, config) for l in live if not (l.speaker_raw or "").strip()]
    pronouns = ", ".join(f"{p} {sum(1 for t in narration if p in t)}" for p in PRONOUNS)
    found, _ = find_candidates(lines, config, lambda t: False, set())
    terms = [
        f"{c.term} ({c.count})"
        for c in sorted(found, key=lambda c: -c.count)
        if not EXPLICIT.search(c.term)
    ][:TOP_TERMS]
    names = [_base_name(paths[f]) for f in sorted(paths) if not H_FILE.search(_base_name(paths[f]))]
    step = max(1, len(names) / FILE_NAMES)
    picked = [_FILE_SUFFIX.sub("", names[int(i * step)]) for i in range(min(FILE_NAMES, len(names)))]
    return (
        "Top speakers by line count:\n" + "\n".join(top)
        + "\n\nNarration lines containing each first-person pronoun: " + pronouns
        + "\n\nMost frequent recurring terms (lines):\n" + ", ".join(terms)
        + "\n\nScript file names (spaced through the game):\n" + ", ".join(picked)
    )


def context_request(
    lines: Sequence[Line],
    paths: Mapping[int, str],
    characters: Sequence[Character],
    config: ParserConfig,
    *,
    blocked: bool,
) -> tuple[ChunkRequest, list[int]]:
    """The Context request and the ids of the sample lines in it; blocked sends the facts only."""
    facts = _facts(lines, paths, characters, config)
    windows = [] if blocked else _windows(lines, paths, config)
    if not windows:
        return ChunkRequest(system=CONTEXT_SYSTEM, user=facts, line_ids=(1,)), []
    body = "\n\n".join("\n".join(f"[{_label(l)}] {plain_text(l, config)[:SAMPLE_CUT]}" for l in w) for w in windows)
    heading = "Samples (runs of consecutive lines, spaced through the game; speaker labels are context):"
    user = f"{facts}\n\n{heading}\n\n{body}"
    return ChunkRequest(system=CONTEXT_SYSTEM, user=user, line_ids=(1,)), [l.id for w in windows for l in w]


def parse_context_reply(reply: Reply | None) -> str | None:
    """The reply's text stripped, or None when empty, a placeholder, too long, or holding Japanese or `<`."""
    text = (reply.text if reply else "").strip()
    if not text or is_placeholder(text) or len(text) > CONTEXT_MAX or _NOT_ENGLISH.search(text):
        return None
    return text
