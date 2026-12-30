"""The judge's pass over the Scan's speaking-style proposals: its prompt, its request, its verdicts and the code gate
every style passes. Pure: the run in `prepare.py` asks the judge and writes what this settles."""

import re
import unicodedata
from collections.abc import Mapping, Sequence

from app.glossary_forms import NOTE_CUT
from app.db.models import Character, GlossaryEntry, Project, Proposal
from app.proposals import _ACCEPT_REASON
from app.translation.candidates import Sample
from app.translation.names import _flat
from app.translation.prepare_characters import STYLE_CUT
from app.translation.prepare_judge import VERDICTS, Settled, judge_header
from app.translation.speakers import KNOWN_NAMES
from app.translation.runners import ChunkRequest, Reply
from app.translation.speaker_merge import _FLAG_REASON

UNKNOWN_NAME = "style names someone the project does not know"

JUDGE_STYLE_SYSTEM = """You judge speaking-style proposals for the characters of a visual novel translation.
A cheaper agent proposed each style below from sample lines that are often not translated yet. Every style goes into every translation prompt for that character, so a wrong detail spreads. Rule like a judge: settle each proposal now, so the owner only sees the doubtful ones.
- "accept": the style fits the samples and the style guide.
- "edit": the style is wrong in one detail and you are sure of a better one; give the whole replacement in "style", one or two plain English sentences, at most 300 characters. Never invent a habit the samples do not show.
- "flag": you cannot settle it (the samples show no clear voice, two voices fit, it contradicts the guide): the owner decides.
A style may name other people only by the English names listed above (Known characters and Glossary). Flag a style that names someone by a name or address form that is not listed there; generic family, school or self-reference address forms (Onii-chan, Senpai, Ore-sama) are fine. A listed character's given or family name alone, with or without an address suffix, counts as listed (Nana-chan and Miyama-san for Nana Miyama). When you flag for such a name, quote it in single quotes in "text".
Each sample line starts with its speaker tag in brackets. Lines marked (context) are other speakers around the character's lines: judge the voice only from the unmarked ones.
Prefer accept when the style is reasonable.
Reply with only one JSON object from each proposal number to:
- "text": one short reason for your verdict.
- "verdict": "accept", "edit" or "flag".
- "style": only with "edit", the replacement style.
Write no other text.
Example reply: {"1": {"text": "Matches the teasing in the samples.", "verdict": "accept"}, "2": {"text": "Reads formal; the samples are casual.", "verdict": "edit", "style": "Casual and curt, drops pronouns."}, "3": {"text": "The samples show no distinct voice.", "verdict": "flag"}}"""

_HONORIFIC = re.compile(r"[A-Za-z][\w']*(?:-[A-Za-z][\w']*)*-(?:kun|san|chan|sama|senpai|sensei|dono|tan)\b", re.IGNORECASE)
QUOTED_NAME = re.compile(r"(?<!\w)'([^']{1,40})'(?!\w)")
KINSHIP = "onii onee anee oni nii nee ani ane oji oba ojii obaa jii baa okaa otou kaa tou imouto otouto"
ADDRESS_SUFFIX = re.compile(rf"-(?:kun|san|chan|sama|senpai|sensei|dono|tan|{'|'.join(KINSHIP.split())})$", re.IGNORECASE)
MIN_NICKNAME = 3  # letters of a truncated known name (`Ichi-chan` for Ichito) that still count as it
GENERIC_ADDRESS = frozenset(
    f"{KINSHIP} "
    # role
    "ojou ojo bocchan senpai sempai kouhai sensei danna goshujin oku hime kami "
    # self-reference
    "ore boku atashi watashi uchi".split()
)  # a first segment that is a generic address form: no one in particular, so never an unknown name


def _plain(text: str) -> str:
    """Casefolded, without combining marks: `Ojō` reads `ojo`."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(ch))


def label_sample(text: str, tag: str | None, own: bool) -> str:
    """A sample line with its speaker tag; a line the character does not speak is marked (context)."""
    label = f"[{tag or 'narration'}] {text}"
    return label if own else f"(context) {label}"


def style_judge_request(
    project: Project,
    characters: Sequence[Character],
    guide: str,
    props: Sequence[Proposal],
    samples: Mapping[int, Sequence[Sample]],
    glossary: Sequence[GlossaryEntry] = (),
    *,
    heal: bool = False,
) -> ChunkRequest:
    """One numbered section per proposal: the character, the proposed style and why, and its sample lines. A `heal`
    request leaves the judge's own earlier verdict out of the reason, so it is not led by it."""
    by_key = {c.name_jp: c for c in characters}
    styles = " ".join(str(p.payload.get("style", "")) for p in props).casefold()
    named = [c for c in characters if any(w.casefold() in styles for w in _english_words(c) if len(w) >= MIN_NICKNAME)]
    ordered = [*named, *(c for c in characters if c not in named)]  # the header's cap must not drop a name a style uses
    sections = []
    for number, prop in enumerate(props, start=1):
        lines = [f"{number}. {prop.key}"]
        holder = by_key.get(prop.key)
        if holder is not None and (holder.name_en or "").strip():
            lines.append(f"   English name: {holder.name_en.strip()}")
        lines.append(f"   Proposed style: {prop.payload.get('style', '')}")
        note = _FLAG_REASON.sub("", _ACCEPT_REASON.sub("", prop.note or "")).strip() if heal else prop.note
        if note:
            lines.append(f"   Reason: {note}")
        lines.extend(
            f"   - {s.source} | {s.translation}" if (s.translation or "").strip() else f"   - {s.source}"
            for s in samples.get(prop.id, ())
        )
        sections.append("\n".join(lines))
    parts = judge_header(project, ordered, guide, name_parts=True)
    waiting = [n for p in props for n in (p.payload.get("judged") or {}).get("waiting", ())]

    def rank(e: GlossaryEntry) -> int:  # the cap must not drop the name a flag waits for or a style uses
        if any(is_known(n, [], [e]) for n in waiting):
            return 0
        term = e.target_term.strip().casefold()
        return 1 if len(term) >= MIN_NICKNAME and term in styles else 2

    entries = sorted((e for e in glossary if (e.target_term or "").strip()), key=rank)[:KNOWN_NAMES]
    if known := [f"{e.source_term} = {e.target_term.strip()}" for e in entries]:
        parts.append("Glossary (Japanese = English):\n" + "\n".join(known))
    parts = [*parts, "Proposals to judge, each with sample lines:\n" + "\n".join(sections)]
    return ChunkRequest(JUDGE_STYLE_SYSTEM, "\n\n".join(parts), tuple(range(1, len(props) + 1)))


def _english_words(character: Character) -> list[str]:
    return [w for text in (character.name_en, character.family_en, character.given_en, character.speaker_en) for w in (text or "").split()]


def _known_words(characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> set[str]:
    """The words of every known English name and glossary English, whole and split on hyphens, plain-cased."""
    words = [w for c in characters for w in _english_words(c)] + [w for e in glossary for w in (e.target_term or "").split()]
    return {p for w in words for p in (_plain(w), *_plain(w).split("-")) if p}


def _address_forms(name: str) -> list[str]:
    """`name` plain-cased, then less each address suffix or kinship word at its end: hana-onee-chan, hana-onee, hana.
    The gate and `is_known` both read a name through this: a name only one of them knew would be asked in every run."""
    forms = [_plain(name.strip())]
    while (shorter := ADDRESS_SUFFIX.sub("", forms[-1])) != forms[-1]:
        forms.append(shorter)
    return forms


def unknown_name(style: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> str | None:
    """The first honorific name in `style` that is no generic address form and that no character or glossary English
    backs (a base of MIN_NICKNAME letters or more that starts a known word counts), or None."""
    words = _known_words(characters, glossary)

    def known(token: str) -> bool:
        forms = _address_forms(token)
        base = forms[-1]
        return (
            base.split("-")[0] in GENERIC_ADDRESS
            or any(form in words for form in forms)
            or (len(base) >= MIN_NICKNAME and any(w.startswith(base) for w in words))
        )

    return next((token for token in _HONORIFIC.findall(style) if not known(token)), None)


def is_known(name: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> bool:
    """Whether `name`, as written or less the address suffixes and kinship words at its end, is a whole known English
    name: a character's name, given, family or speaker English, or a glossary English. No prefix matching."""
    english = [t for c in characters for t in (c.name_en, c.given_en, c.family_en, c.speaker_en)]
    english += [e.target_term for e in glossary]
    known = {_plain(t.strip()) for t in english if (t or "").strip()}
    return any(form in known for form in _address_forms(name))


def gate_name(gate: str) -> str:
    """The name an UNKNOWN_NAME gate flagged, or "" for any other gate."""
    prefix = f"{UNKNOWN_NAME}: "
    return gate[len(prefix):] if gate.startswith(prefix) else ""


_CURLY = str.maketrans("\u2018\u2019", "''")  # a model may quote with curly single quotes


def quoted_names(reason: str) -> list[str]:
    """The names a reason quotes in single quotes (straight or curly), in order, once each."""
    return list(dict.fromkeys(m.strip() for m in QUOTED_NAME.findall(reason.translate(_CURLY))))


NOT_LISTED = re.compile(
    r"\b(?:absent|missing from|unlisted|not listed|isn't listed|not known"
    r"|not (?:in|among|on) (?:the )?(?:\w+ )?(?:list|glossary|names|characters))\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.;!?]+")
KNOWN_NAMES_REASON = "Its only objection named known names ({})."


def known_names_only(reason: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> list[str]:
    """The names `reason` quotes when every sentence that quotes a name also says it is not listed, and every quoted
    name is known; else []. Such a flag names no one the project does not know. A sentence that quotes a name without
    not-listed wording ("she calls him 'Nana-chan'") is another objection and gives []."""
    reason = reason.translate(_CURLY)
    names: list[str] = []
    for sentence in _SENTENCE_END.split(reason):
        quoted = quoted_names(sentence)
        if quoted and not NOT_LISTED.search(sentence):
            return []
        names += quoted
    names = list(dict.fromkeys(names))
    if set(names) != set(quoted_names(reason)):  # a quote the split cut ('Nana-chan.') went unchecked
        return []
    return names if names and all(is_known(n, characters, glossary) for n in names) else []


def judged_record(settled: Settled, runner: str, characters: Sequence[Character], glossary: Sequence[GlossaryEntry]) -> dict:
    """What a proposal's `judged` holds after a style verdict. A flag also records the names it waits for: the gate's
    name and the quoted names that no character or glossary English backs yet."""
    record = {"verdict": settled.verdict, "reason": settled.reason, "runner": runner, "labeled": True}
    if settled.gate:
        record |= {"gate": settled.gate, "gate_name": gate_name(settled.gate)}
    if settled.overrode:
        record["overrode"] = settled.overrode
    if settled.verdict == "flag":
        # the gate's name skips `is_known`: the gate's own `known()` matches more loosely, so a name it refuses is
        # never `is_known` when written
        names = [gate_name(settled.gate), *(n for n in quoted_names(settled.reason) if not is_known(n, characters, glossary))]
        record["waiting"] = list(dict.fromkeys(n for n in names if n))
    return record


def settle_style(
    prop: Proposal,
    reply: Reply | None,
    characters: Sequence[Character],
    glossary: Sequence[GlossaryEntry],
) -> Settled | None:
    """The verdict on a style proposal after the code gate, or None when the proposal is no longer open to the judge
    (settled, new, its character gone or already styled) or the answer is missing or unusable: it then stays as it
    was. An accepted or edited style that names someone the project does not know becomes a flag."""
    payload = prop.payload
    holder = next((c for c in characters if c.name_jp == prop.key), None)
    if prop.status != "pending" or payload.get("is_new") or holder is None or (holder.personality_prompt or "").strip():
        return None
    return style_verdict(prop, reply, characters, glossary)


def style_verdict(
    prop: Proposal,
    reply: Reply | None,
    characters: Sequence[Character],
    glossary: Sequence[GlossaryEntry],
) -> Settled | None:
    """The verdict on `reply` for the style `prop` proposes, after the code gate; None when the answer is missing or
    unusable."""
    payload = prop.payload
    if reply is None:
        return None
    extra = reply.extra if isinstance(reply.extra, dict) else {}
    raw = extra.get("verdict")
    verdict = raw.strip().lower() if isinstance(raw, str) else None
    if verdict not in VERDICTS:
        return None
    reason = _flat(reply.text)[:NOTE_CUT]
    names = known_names_only(reason, characters, glossary) if verdict == "flag" else []
    if verdict == "flag" and not names:
        return Settled("flag", reason, {})

    style = str(payload.get("style") or "")
    if verdict == "edit":
        edited = extra.get("style")
        if not isinstance(edited, str) or not (style := _flat(edited)[:STYLE_CUT]):
            return None
    if (name := unknown_name(style, characters, glossary)) is not None:
        return Settled("flag", reason, {}, f"{UNKNOWN_NAME}: {name}")
    if names:  # a flag only for names the project knows: the style passed the gate, so it is accepted as proposed
        quoted = ", ".join(f"'{n}'" for n in names)
        return Settled("accept", KNOWN_NAMES_REASON.format(quoted), {}, overrode=reason)
    edits = {"style": style} if style != payload.get("style") else {}
    return Settled("edit" if edits else "accept", reason, edits)
