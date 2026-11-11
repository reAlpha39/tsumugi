"""Tag masking: the `[[Tn]]` view the translator and grid see, and its inverse."""

import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from typing import Literal

from app.engines.kirikiri.ks_parser import ParserConfig, Token, tokenize

TagClass = Literal["keep", "reflow", "ruby"]

_PLACEHOLDER = re.compile(r"\[\[T(\d+)\]\]")
_LINE_BREAKS = re.compile(r"\r\n|\r|\n")
_SPACES = re.compile(" {2,}")


def classify(name: str, config: ParserConfig) -> TagClass:
    for cls in ("reflow", "ruby"):
        if name in config.tag_classes.get(cls, ()):
            return cls
    return "keep"  # unknown names count as keep


@dataclass(frozen=True)
class Masked:
    view: str
    tags: tuple[str, ...]  # tags[n] is the inline form of placeholder n
    # Reflow tag names, so unmask can drop them from an LLM view; a cache of the config, not identity.
    reflow: tuple[str, ...] = field(default=("r",), compare=False)


def _inline(raw: str, tok: Token) -> str:
    """`[x y]` for a tag; a `@x y` cmd is normalized to the same form."""
    text = raw[tok.start : tok.end]
    return f"[{text[1:].rstrip()}]" if tok.kind == "cmd" else text


def _ruby_text(tok: Token) -> str | None:
    return next((a.value for a in tok.attrs if a.name == "text"), None)


def mask(raw: str, config: ParserConfig) -> Masked:
    tokens = tokenize(raw, config, at_line_start=True)
    parts: list[str] = []
    tags: list[str] = []
    ruby: str | None = None
    after_break = False
    for tok in tokens:
        if tok.kind == "text":
            # A scene indents the line after a hand break with U+3000; once the break is dropped it splits a phrase.
            value = tok.value.lstrip("\u3000") if after_break else tok.value
            after_break = False
            if ruby is not None and value:  # `Y《X》`: the ruby text follows the first character
                value = f"{value[0]}《{ruby}》{value[1:]}"
            ruby = None
            parts.append(value)
            continue
        ruby = None  # a ruby tag with no text right after it has nothing to annotate
        after_break = False
        if tok.kind not in ("tag", "cmd"):
            continue  # newline, comment (labels and skips never occur inside a body)
        cls = classify(tok.name, config)
        after_break = cls == "reflow"
        if cls == "keep":
            parts.append(f"[[T{len(tags)}]]")
            tags.append(_inline(raw, tok))
        elif cls == "ruby":
            ruby = _ruby_text(tok)
    return Masked("".join(parts), tuple(tags), tuple(config.tag_classes.get("reflow", ())))


def clean(view: str, reflow: tuple[str, ...]) -> str:
    """Decision 12: reflow tags and line breaks become one space, repeated spaces collapse, the ends are trimmed."""
    names = "|".join(re.escape(n) for n in reflow)
    text = _LINE_BREAKS.sub(" ", view)
    if names:
        text = re.sub(rf"\[(?:{names})\]", " ", text)
    return _SPACES.sub(" ", text).strip()


def unmask(view: str, masked: Masked) -> str:
    """Decision 12 cleanup, then known placeholders become tags and every other `[` is escaped."""
    text = clean(view, masked.reflow)

    def restore(m: re.Match[str]) -> str:
        literal = m.group(0)
        if literal == "[":
            return "[["
        n = int(m.group(1))
        return masked.tags[n] if n < len(masked.tags) else literal.replace("[", "[[")

    return re.sub(r"\[\[T(\d+)\]\]|\[", restore, text)


def mask_translation(translation: str, masked: Masked) -> str:
    """Raw translation to grid view: tags become placeholders, `[[` becomes `[`."""
    indices: dict[str, deque[int]] = defaultdict(deque)
    for n, tag in enumerate(masked.tags):
        indices[tag].append(n)
    first = {tag: ns[0] for tag, ns in indices.items()}
    # `[[` comes first in the alternation, so a tag inside an escaped bracket (`[[sic]`) never matches.
    pattern = re.compile("|".join([r"\[\[", *(re.escape(t) for t in sorted(first, key=len, reverse=True))]))

    def replace(m: re.Match[str]) -> str:
        tag = m.group(0)
        if tag == "[[":  # tags start `[name`, so a `[[` match is always the escape
            return "["
        queue = indices[tag]  # each occurrence takes the next unused index, then falls back to the first
        return f"[[T{queue.popleft() if queue else first[tag]}]]"

    return pattern.sub(replace, translation)


def keep_tags(raw: str, config: ParserConfig, at_line_start: bool = True) -> Counter[str]:
    return Counter(
        _inline(raw, tok)
        for tok in tokenize(raw, config, at_line_start)
        if tok.kind in ("tag", "cmd") and classify(tok.name, config) == "keep"
    )


def stray_placeholders(raw: str) -> list[str]:
    return [m.group(0) for m in _PLACEHOLDER.finditer(raw)]
