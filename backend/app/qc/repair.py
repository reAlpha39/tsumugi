"""What code puts back into a runner's answer before it is saved: a speech's quote marks and the hearts of the Japanese."""

import re

from sqlalchemy.orm import Session

from app.db.models import Line
from app.engines.bgi.encoding import HEART
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import effective_config
from app.qc.address import line_issues
from app.qc.punctuation import _TAG, with_dialogue_quotes
from app.qc.rules import QcEnv, glossary_source, qc_env
from app.wrap import visible_text

_CLOSING = re.compile(r'[」』）)"”\s]*$')
_LAST_HEARTS = re.compile("[❤♥♡\ufe0f]+$")
_SENTENCE_JP = re.compile(r"[^。！？!?\s❤♥♡]+[。！？!?\s❤♥♡\ufe0f]*")
# A stop ends a sentence only before a capital, so the pause of "Ah... so good" does not, nor does a title's ("Mr. Sato").
_TITLES = "".join(rf"(?<!\b{title})" for title in ("Mr", "Mrs", "Ms", "Dr", "St"))
_SENTENCE_EN = re.compile(rf".*?{_TITLES}[.!?…]+(?=\s+[^a-z\s]|\s*$)\s*|.+$", re.S)


def _hearts(text: str) -> str:
    return "".join(HEART.findall(text))


def _with(text: str, hearts: str) -> str:
    """`text` with the hearts after its last character that is not a space."""
    end = len(text.rstrip())
    return text[:end] + hearts + text[end:]


def put_hearts(source: str, text: str) -> str | None:
    """`text`, which holds no heart, with those of `source` (the Japanese as the prompts show it), or None where their
    place is not certain. It is when they all end the Japanese, or when both languages hold the same number of sentences.
    An engine code inside the English may set the font a heart needs, so such a line is not certain either."""
    codes = re.match(rf"(?:{_TAG})*", text).end()
    close = _CLOSING.search(text, codes).start()
    core = text[codes:close]
    japanese = source[:_CLOSING.search(source).start()]
    hearts = _hearts(japanese)
    if not hearts or not core.strip('" ') or visible_text(text[codes:]) != text[codes:]:
        return None
    if (last := _LAST_HEARTS.search(japanese)) and _hearts(last.group()) == hearts:
        return text[:codes] + core + hearts + text[close:]
    wanted, sentences = _SENTENCE_JP.findall(japanese), _SENTENCE_EN.findall(core)
    if len(wanted) != len(sentences) or _hearts("".join(wanted)) != hearts:  # a heart before any text is in no sentence
        return None
    return text[:codes] + "".join(_with(en, _hearts(jp)) for jp, en in zip(wanted, sentences)) + text[close:]


def with_hearts(db: Session, line: Line, text: str, config: ParserConfig, env: QcEnv | None = None) -> str:
    """`text` with the hearts it lost against the line's Japanese. Unchanged when it kept any (a model has to say where the
    rest go), when their place is not certain, and when QC would not ask for them or finds another issue once they are in."""
    if not HEART.search(line.source_raw) or HEART.search(text):
        return text
    env = env or qc_env(db)
    source = glossary_source(line.source_raw, effective_config(config, engine=env.engine, line_type=line.line_type))
    candidate = put_hearts(source or "", text)
    if candidate is None:
        return text
    before, after = (line_issues(db, line, version, config, env) for version in (text, candidate))
    return candidate if len(after) < len(before) else text


def repaired(db: Session, line: Line, text: str, config: ParserConfig) -> str:
    """A runner's answer, already unmasked, as every stage saves it."""
    return with_hearts(db, line, with_dialogue_quotes(line.source_raw, text, line.speaker_raw), config)
