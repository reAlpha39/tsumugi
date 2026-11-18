"""Tag masking: the `[[Tn]]` view the translator and grid see, and its inverse."""

import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Literal

from app.engines.kirikiri.ks_parser import ParserConfig, ParseError, Token, iter_tokens, tokenize
from app.semantic_macros import self_marker

if TYPE_CHECKING:
    from app.db.models import Line

TagClass = Literal["keep", "reflow", "ruby"]

_PLACEHOLDER = re.compile(r"\[\[T(\d+)\]\]")
_LINE_BREAKS = re.compile(r"\r\n|\r|\n")
_SPACES = re.compile(" {2,}")
_SELF_ANNOTATION = r"⟪SELF[^⟫]*(?:⟫|$)"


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
    semantic: tuple[int, ...] = ()
    semantic_active: bool = field(default=False, compare=False)


def _inline(raw: str, tok: Token) -> str:
    """`[x y]` for a tag; a `@x y` cmd is normalized to the same form."""
    text = raw[tok.start : tok.end]
    return f"[{text[1:].rstrip()}]" if tok.kind == "cmd" else text


def _ruby_text(tok: Token) -> str | None:
    return next((a.value for a in tok.attrs if a.name == "text"), None)


def _semantic(raw: str, tok: Token, config: ParserConfig) -> bool:
    return tok.kind == "tag" and tok.name in config.semantic_macros and raw[tok.start:tok.end] == f"[{tok.name}]"


def effective_config(config: ParserConfig, *, engine: str, line_type: str) -> ParserConfig:
    if engine == "hibiki" and line_type in ("dialogue", "narration"):
        return config
    return replace(config, semantic_macros={}) if config.semantic_macros else config


def mask_for_line(line: "Line", config: ParserConfig, *, engine: str) -> Masked:
    return mask(line.source_raw, effective_config(config, engine=engine, line_type=line.line_type))


def semantic_collisions(raw: str, config: ParserConfig) -> tuple[str, ...]:
    return tuple(_inline(raw, tok) for tok in tokenize(raw, config)
                 if tok.kind in ("tag", "cmd") and not _semantic(raw, tok, config)
                 and _inline(raw, tok) in {f"[{name}]" for name in config.semantic_macros})


def macro_problems(source_raw: str, translation: str, config: ParserConfig, *, engine: str, line_type: str) -> tuple[str, ...]:
    annotations = list(re.finditer(_SELF_ANNOTATION, translation)) if config.semantic_macros else []
    config = effective_config(config, engine=engine, line_type=line_type)
    if not config.semantic_macros:
        # A choice in a mixed chunk sees SELF beside it; a copied annotation is never valid English.
        return tuple(m.group() for m in annotations)
    # Preserve offsets while keeping malformed syntax inside annotations inert.
    scanned = re.sub(_SELF_ANNOTATION, lambda m: re.sub(r"[^\r\n]", " ", m.group()), translation)
    problems: list[str] = []
    names = "|".join(re.escape(name) for name in config.semantic_macros)
    pattern = r"(?<!\[)(?:\[\[)*(\[(?:" + names + r")\])"
    offset = 0
    first_error: ParseError | None = None
    while offset < len(scanned):
        part = scanned[offset:]
        parsed_end = 0
        try:
            for tok in iter_tokens(part, config, at_line_start=offset != 0):
                parsed_end = tok.end
                if _semantic(part, tok, config):
                    problems.append(translation[offset + tok.start:offset + tok.end])
            break
        except ParseError as error:
            if first_error is None:
                first_error = error
            # A malformed tag ends at the physical line; an unclosed skip block can span lines.
            line_end = None if error.reason.endswith(" block") else re.search(r"\r\n|\r|\n", part[parsed_end:])
            tail_end = parsed_end + line_end.start() if line_end else len(part)
            problems.extend(m.group(1) for m in re.finditer(pattern, part[parsed_end:tail_end]))
            if line_end is None:
                break
            offset += parsed_end + line_end.end()
    problems.extend(m.group() for m in annotations)
    if first_error is not None and not problems:
        raise first_error
    return tuple(problems)


def mask(raw: str, config: ParserConfig) -> Masked:
    if config.semantic_macros and "⟪SELF" in raw:
        raise ParseError(len(re.findall(r"\r\n|\r|\n", raw[:raw.index("⟪SELF")])) + 1,
                         "reserved SELF marker prefix in source")
    tokens = tokenize(raw, config, at_line_start=True)
    parts: list[str] = []
    tags: list[str] = []
    semantic: list[int] = []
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
            if _semantic(raw, tok, config):
                semantic.append(len(tags))
                parts.append(self_marker(len(tags)))
            else:
                parts.append(f"[[T{len(tags)}]]")
            tags.append(_inline(raw, tok))
        elif cls == "ruby":
            ruby = _ruby_text(tok)
    return Masked("".join(parts), tuple(tags), tuple(config.tag_classes.get("reflow", ())), tuple(semantic), bool(config.semantic_macros))


def clean(view: str, reflow: tuple[str, ...], *, protect_self: bool = False) -> str:
    """Decision 12: reflow tags and line breaks become one space, repeated spaces collapse, the ends are trimmed."""
    names = "|".join(re.escape(n) for n in reflow)
    text = _LINE_BREAKS.sub(" ", view)
    if names:
        pattern = rf"\[(?:{names})\]"
        if protect_self:
            text = re.sub(rf"{_SELF_ANNOTATION}|{pattern}",
                          lambda m: m.group() if m.group().startswith("⟪SELF") else " ", text)
        else:
            text = re.sub(pattern, " ", text)
    return _SPACES.sub(" ", text).strip()


def unmask(view: str, masked: Masked) -> str:
    """Decision 12 cleanup, then known placeholders become tags and every other `[` is escaped."""
    text = clean(view, masked.reflow, protect_self=masked.semantic_active)
    markers = {self_marker(n): masked.tags[n] for n in masked.semantic}

    def restore(m: re.Match[str]) -> str:
        literal = m.group(0)
        if literal == "[":
            return "[["
        if literal.startswith("⟪SELF"):
            return markers.get(literal, literal.replace("[", "[["))
        n = int(m.group(1))
        return masked.tags[n] if n < len(masked.tags) else literal.replace("[", "[[")

    pattern = rf"{_SELF_ANNOTATION}|" if masked.semantic_active else ""
    return re.sub(pattern + r"\[\[T(\d+)\]\]|\[", restore, text)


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
        n = queue.popleft() if queue else first[tag]
        return self_marker(n) if n in masked.semantic else f"[[T{n}]]"

    return pattern.sub(replace, translation)


def keep_tags(raw: str, config: ParserConfig, at_line_start: bool = True) -> Counter[str]:
    return Counter(
        _inline(raw, tok)
        for tok in tokenize(raw, config, at_line_start)
        if tok.kind in ("tag", "cmd") and classify(tok.name, config) == "keep"
        and not _semantic(raw, tok, config)
    )


def stray_placeholders(raw: str) -> list[str]:
    return [m.group(0) for m in _PLACEHOLDER.finditer(raw)]
