"""Style guide preparation request and reply parsing (spec 2.2)."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.db.models import Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.style_guide_text import with_project_rules
from app.translation.candidates import Candidate, SAMPLES_BLOCKED, Sample, pick_samples
from app.translation.names import NOTES_CUT, _flat
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply
from app.translation.speakers import is_placeholder

STYLE_SAMPLES = 10
STYLE_GUIDE_CUT = 10500
BASE_GUIDE_CUT = 9000  # leaves room under STYLE_GUIDE_CUT for what a game adds
STYLE_PREFIX = "You review the style guide"
BASE_STYLE_GUIDE = (Path(__file__).with_name("base_style_guide.md")).read_text(encoding="utf-8").strip()
BASE_CONTEXT_MARK = "<One or two sentences"
_CONTEXT_PLACEHOLDER = re.compile(r"Context:\s*" + re.escape(BASE_CONTEXT_MARK) + r"[^>]*>\s*")


def base_style_guide_text(settings: Settings) -> str:
    """The owner's base guide when set, else the shipped one."""
    return settings.base_style_guide or BASE_STYLE_GUIDE


def without_context_placeholder(base: str) -> str:
    """The base guide with its unfilled `Context: <...>` placeholder cut out, for prompts that carry it as the guide."""
    return _CONTEXT_PLACEHOLDER.sub("", base, count=1).strip()

FILL_CONTEXT = "replace its Context placeholder (the text in < >) with one or two sentences about this game from the samples"
KEEP_CONTEXT = "keep its Context line exactly as given"  # the Reference run already wrote it from spread samples

SYSTEM = f"""{STYLE_PREFIX} of a visual novel translation.
Propose a revised guide only when something important for consistent translation is missing (the default narration tense, how to render sound effects, how to write inner thoughts, and the like).
Keep the owner's wording and every existing rule, add and do not rewrite. Inspect source exchanges for recurring address conventions or misunderstandings whose setup a literal rule would erase. Infer no family relationship from an age-based address alone. Add only source-supported rules, never a guess from a lone fragment.
For an empty guide you get a base guide: {FILL_CONTEXT}, keep every base rule, and add only what this game needs.
For a nonempty guide, return only up to two short bullet additions in "text" (each beginning "- "), never the existing guide. The app appends them and leaves the proposal for owner review. Do not repeat rules already covered or contradict explicit owner choices.
Reply with only one JSON object:
{{"1": {{"text": "<complete initial guide, or bullet additions to a saved guide>", "note": "<what you added, one sentence>"}}}}
Or reply with "text": "-" when nothing is missing.
Write no other text."""


@dataclass(frozen=True)
class StyleAsk:
    dialogue: Candidate
    narration: Candidate


def style_ask(lines: Sequence[Line]) -> StyleAsk | None:
    """Groups non-orphaned dialogue and narration lines for style guide review."""
    dialogue_ids: list[int] = []
    narration_ids: list[int] = []
    for line in lines:
        if line.status == ORPHANED or line.line_type == "choice":
            continue
        if line.line_type == "dialogue":
            dialogue_ids.append(line.id)
        elif line.line_type == "narration":
            narration_ids.append(line.id)
        elif (line.speaker_raw or "").strip():
            dialogue_ids.append(line.id)
        else:
            narration_ids.append(line.id)

    if not dialogue_ids and not narration_ids:
        return None

    return StyleAsk(
        dialogue=Candidate("dialogue", ("style",), tuple(dialogue_ids)),
        narration=Candidate("narration", ("style",), tuple(narration_ids)),
    )


def style_samples(
    ask: StyleAsk,
    by_id: Mapping[int, Line],
    config: ParserConfig,
    *,
    blocked: bool = False,
) -> dict[str, list[Sample]]:
    """Picks dialogue and narration samples (10 each, or 3 when blocked)."""
    limit = SAMPLES_BLOCKED if blocked else STYLE_SAMPLES
    return {
        "dialogue": pick_samples(ask.dialogue, by_id, config, limit),
        "narration": pick_samples(ask.narration, by_id, config, limit),
    }


def style_guide_request(
    project: Project,
    samples: Mapping[str, Sequence[Sample]],
    base_text: str,
    context_given: bool = False,
) -> ChunkRequest:
    """Builds the prompt asking the runner to review and improve the style guide. `context_given`: the base guide's
    Context line is already filled, so the runner keeps it instead of writing one."""
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]

    guide_text = (project.style_guide or "").strip()
    if guide_text:
        parts.append(f"Current style guide:\n{guide_text}")
    else:
        parts.append(f"The style guide is empty. Base style guide:\n{base_text}")

    for kind, heading in (("dialogue", "Dialogue samples:"), ("narration", "Narration samples:"),
                          ("context", "Source exchange (in scene order; speaker labels are context):")):
        kind_samples = samples.get(kind, ())
        if kind_samples:
            lines = [heading]
            for s in kind_samples:
                if s.translation and s.translation.strip():
                    lines.append(f"- {s.source} | {s.translation}")
                else:
                    lines.append(f"- {s.source}")
            parts.append("\n".join(lines))

    return ChunkRequest(
        system=SYSTEM.replace(FILL_CONTEXT, KEEP_CONTEXT) if context_given else SYSTEM,
        user="\n\n".join(parts),
        line_ids=(1,),
    )


@dataclass(frozen=True)
class StyleReply:
    text: str | None
    note: str
    rules: tuple[str, ...] = ()  # lines to add to a saved guide's Project rules; text is then None


def parse_style_reply(
    reply: Reply | None,
    *,
    current: str,
) -> StyleReply | None:
    """Parses a runner reply for style guide review. None means unusable."""
    if reply is None:
        return None

    raw_text = (reply.text or "").strip()
    if len(raw_text) > STYLE_GUIDE_CUT:
        return None

    rules: tuple[str, ...] = ()
    if raw_text == "-" or raw_text == current.strip():
        text = None
    elif is_placeholder(raw_text):  # empty, no letter or digit, or n/a, none, null, tbd
        return None
    elif BASE_CONTEXT_MARK in raw_text:  # the base guide's Context left unfilled
        return None
    elif current.strip():
        additions = raw_text.splitlines()
        if not 1 <= len(additions) <= 2 or any(not line.startswith("- ") or not line[2:].strip() for line in additions):
            return None
        existing = {line.strip() for line in current.splitlines()}
        additions = list(dict.fromkeys(line for line in additions if line not in existing))
        text = None
        rules = tuple(additions)
        if rules and len(with_project_rules(current, rules)) > STYLE_GUIDE_CUT:
            return None
    else:
        text = raw_text

    note = _flat(reply.note)[:NOTES_CUT] if isinstance(reply.note, str) else ""
    return StyleReply(text=text, note=note, rules=rules)
