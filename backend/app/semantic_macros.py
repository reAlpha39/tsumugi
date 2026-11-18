"""Pure validation and marker construction for verified macro meanings."""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.engines.kirikiri.ks_parser import ParserConfig


def valid_mapping(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(name, str) and re.fullmatch(r"[\w-]+", name) is not None
        and name not in ("名前", "苗字") and meaning == "first_person"
        for name, meaning in value.items()
    )


def masking_context_key(config: "ParserConfig") -> tuple:
    """Default-expanded masking inputs relevant while semantic meanings are enabled."""
    if not config.semantic_macros:
        return ()
    return (tuple(tuple(pair) for pair in config.skip_blocks),
            tuple((name, tuple(sorted(set(values)))) for name, values in sorted(config.tag_classes.items())))


def self_marker(index: int) -> str:
    return f"⟪SELF{index}:first-person⟫"


def with_semantic_rules(system: str, config: "ParserConfig") -> str:
    """Explain verified semantic slots without changing empty-policy prompts."""
    if not config.semantic_macros:
        return system
    return (system + "\n\nSELF annotations describe the speaking or narrating self. Translate their "
            "meaning naturally in context, including case and number; they may disappear into natural English. "
            "Do not copy SELF annotations into final text. Repair older English containing them as a whole sentence. "
            "[[Tn]] placeholders are mandatory game code and must be preserved exactly.")
