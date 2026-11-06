"""First-import detection of a `.ks` game's message-end command and speaker convention.

Pure Python over decoded script text: the parser's own segmentation says where each message starts, so a candidate
is counted the way `_parse` would read it."""

import re
from collections import Counter
from dataclasses import dataclass, replace

from app.engines.kirikiri.ks_parser import ParseError, ParserConfig, _parse, _translatable, tokenize

PARSER_NOTE = "Most scripts have no [p], [cm] or [er]: a blank line ends a message (Settings › Text box)"

SPEAKER_KEYS = ("speaker_pattern", "speaker_tag", "speaker_tag_pattern", "speaker_tag_export")  # any one held = by hand
SPEAKER_MIN_SHARE = 0.20
SPEAKER_MIN_MESSAGES = 50
SPEAKER_MIN_NAMES = 2
CAST_MAX_SHARE = 0.02
CAST_MAX_NAMES = 50
END_MIN_SHARE = 0.90
TAG_NAME_SPEAKER = r"^【(.+?)】$"
BLANK_LINE_MIN_SCRIPTS = 10
_TAG_NAME_KEY = "tag_name"  # a "Tag.attr" candidate always holds a dot, so this cannot collide
_TAG_NAME_RE = re.compile(TAG_NAME_SPEAKER)


@dataclass(frozen=True)
class SpeakerFinding:
    keys: dict[str, object]  # {} when nothing passes or the text pattern already names >= 20%
    messages: int  # message regions under the config given
    named: int  # messages with a speaker once `keys` apply (today's count when keys == {})
    names: int  # distinct speakers once `keys` apply
    summary: str  # one line for the note and the UI


# --- message end ------------------------------------------------------------


def _has_text_line(text: str) -> bool:
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith((";", "@", "*")):
            continue
        if re.sub(r"\[[^\]]*\]", "", line).strip():
            return True
    return False


def blank_line_fallback(texts: list[str], config: ParserConfig) -> bool:
    """Today's test: a blank line ends a message when under 10% of the text-bearing scripts hold a boundary tag."""
    texts = [text for text in texts if _has_text_line(text)]
    tags = "|".join(re.escape(tag) for tag in config.boundary_tags)
    boundary = re.compile(r"\[(?:" + tags + r")(?:\s[^\]]*)?\s*\]", re.IGNORECASE) if tags else None
    with_boundary = sum(bool(boundary and boundary.search(text)) for text in texts)
    return len(texts) >= BLANK_LINE_MIN_SCRIPTS and with_boundary * 10 < len(texts)


def _run_enders(text: str, config: ParserConfig) -> list[str | None]:
    """The name of the tag or command ending each run of text, None for a label, a block, a blank line or the end of the file."""
    enders: list[str | None] = []
    pending = False
    previous = None
    for tok in tokenize(text, config):
        if tok.kind == "comment":
            continue
        if tok.kind == "text":
            pending = pending or bool(tok.value.strip())
        elif tok.kind == "newline":
            if pending and previous == "newline":  # a blank line ends the run, so a run never spans messages
                enders.append(None)
                pending = False
        elif pending:
            enders.append(tok.name if tok.kind in ("tag", "cmd") else None)
            pending = False
        previous = tok.kind
    if pending:
        enders.append(None)
    return enders


def detect_message_end(texts: list[str], config: ParserConfig) -> dict[str, object]:
    if not blank_line_fallback(texts, config):
        return {"blank_line_ends_message": False}
    enders: Counter[str | None] = Counter()
    for text in texts:
        try:
            enders.update(_run_enders(text, config))
        except ParseError:
            continue  # the import itself reports the script
    total = sum(enders.values())
    if total:
        name, count = enders.most_common(1)[0]
        known = {tag for names in config.tag_classes.values() for tag in names} | set(config.boundary_tags)
        if name and name not in known and count / total >= END_MIN_SHARE:
            return {"boundary_tags": [*config.boundary_tags, name], "blank_line_ends_message": False}
    return {"blank_line_ends_message": True}


# --- speakers ---------------------------------------------------------------


def _candidates(lead) -> dict[str, str]:
    """Each convention a message's lead offers, with the name it would give."""
    last = {t.name: t for t in lead if t.kind in ("tag", "cmd")}
    found: dict[str, str] = {}
    for name, tok in last.items():
        if "." in name:
            continue
        for attr in tok.attrs:
            if _translatable(attr.value):
                found.setdefault(f"{name}.{attr.name}", attr.value)
    for tok in lead:
        m = _TAG_NAME_RE.fullmatch(tok.name) if tok.kind == "tag" else None
        if m and m.group(1):
            found[_TAG_NAME_KEY] = m.group(1)
    return found


def _message_facts(texts: list[str], config: ParserConfig) -> list[tuple[str | None, str | None, dict[str, str]]]:
    """Per message: its speaker today, its speaker from the message text alone, and its candidates."""
    facts = []
    for text in texts:
        leads: list = []
        try:
            parsed = _parse(text, config, leads)
        except ParseError:
            continue  # the import itself reports the script
        for (region, tag_attr), lead in zip(parsed, leads):
            if region.kind != "message":
                continue
            by_text = region.speaker_raw if region.speaker_span and tag_attr is None else None
            facts.append((region.speaker_raw, by_text, _candidates(lead)))
    return facts


def _passes(count: int, names: int, messages: int) -> bool:
    return (
        count >= SPEAKER_MIN_MESSAGES
        and count / messages >= SPEAKER_MIN_SHARE
        and names >= SPEAKER_MIN_NAMES
        and names <= max(CAST_MAX_NAMES, CAST_MAX_SHARE * count)
    )


def _label(key: str) -> str:
    return "a tag name 【…】" if key == _TAG_NAME_KEY else key


def detect_speakers(texts: list[str], config: ParserConfig) -> SpeakerFinding:
    facts = _message_facts(texts, config)
    messages = len(facts)
    today = Counter(f[0] for f in facts if f[0])
    if not messages:
        return SpeakerFinding({}, 0, 0, 0, "no messages to read a speaker from")
    if sum(1 for f in facts if f[1]) / messages >= SPEAKER_MIN_SHARE:
        summary = f"the message text already names {sum(today.values())} of {messages} messages ({len(today)} speakers)"
        return SpeakerFinding({}, messages, sum(today.values()), len(today), summary)

    cast: dict[str, Counter[str]] = {}
    for _, _, found in facts:
        for key, name in found.items():
            cast.setdefault(key, Counter())[name] += 1
    passing = [k for k, names in cast.items() if _passes(sum(names.values()), len(names), messages)]
    if not passing:
        summary = f"no speaker convention found ({sum(today.values())} of {messages} messages have a speaker)"
        return SpeakerFinding({}, messages, sum(today.values()), len(today), summary)

    winner = max(passing, key=lambda k: sum(cast[k].values()))
    speakers = Counter(f[1] or f[2].get(winner) for f in facts)
    speakers.pop(None, None)
    keys: dict[str, object] = (
        {"speaker_tag_pattern": TAG_NAME_SPEAKER}
        if winner == _TAG_NAME_KEY
        else {"speaker_tag": winner, "speaker_tag_export": False}
    )
    named = sum(speakers.values())
    summary = f"speaker read from {_label(winner)}: {named} of {messages} messages, {len(speakers)} speakers"
    return SpeakerFinding(keys, messages, named, len(speakers), summary)


# --- first import -----------------------------------------------------------


def first_import_keys(texts: list[str], held: dict) -> tuple[dict[str, object], str | None]:
    """The parser_config keys a first import decides, never one already in `held`, and the note to show."""
    config = ParserConfig.from_dict(held)
    keys: dict[str, object] = {}
    notes: list[str] = []
    if "boundary_tags" not in held and "blank_line_ends_message" not in held:
        keys = detect_message_end(texts, config)
        config = replace(config, **keys)
        if keys.get("blank_line_ends_message"):
            notes.append(PARSER_NOTE)
        elif "boundary_tags" in keys:
            notes.append(f"{keys['boundary_tags'][-1]} ends a message (Settings › Text box)")
    if not any(key in held for key in SPEAKER_KEYS):
        finding = detect_speakers(texts, config)
        if finding.keys:
            keys = {**keys, **finding.keys}
            notes.append(finding.summary)
    return keys, "; ".join(notes) or None
