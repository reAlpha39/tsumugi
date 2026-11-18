"""Pure validation and marker construction for verified macro meanings."""

import re


def valid_mapping(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(name, str) and re.fullmatch(r"[\w-]+", name) is not None
        and name not in ("名前", "苗字") and meaning == "first_person"
        for name, meaning in value.items()
    )


def self_marker(index: int) -> str:
    return f"⟪SELF{index}:first-person⟫"
