"""The game's own `.inc` dictionary: the command names and the speaker renames the Siglus compiler knows.

A game ships its `.inc` files beside its scenes (`__lib_macro.inc`, `000_名前定義.inc`) and the compiler reads them
before every scene, so they say exactly which `@name` tokens are commands and which `【name】` boxes are another name:

    #define   @揺れ                 @shake_round
    #macro    @揺れ弱(@wait(0), …)  @shake_round(@wait, @time, 2, 10, @end_order)
    #define   【有村さん】          【町民女性１】

Only two things are kept: the set of command names starting with `@` (a `#define`, `#macro` or `#replace`; a macro's
name ends at its `(`) and the map of a `【name】` to the `【value】` it is defined as. Every other directive is ignored,
and a line that is not one of those shapes is skipped rather than an error: the compiler is the authority on its own
files, and the matcher refuses any scene whose rows our reading does not explain.

`ss_parser` splits an inline `@token` by the longest command name that is a prefix of it, and reads a speaker box by
its defined value; a game with no `.inc` file has the empty dictionary, which changes nothing.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

INC_SUFFIX = ".inc"

# `#define`/`#macro`/`#replace`, any case (Sana-chan writes `#DEFINE` and `#MACRO`), then the rest of the line.
_DIRECTIVE = re.compile(r"\s*#(?:define|macro|replace)[ \t]+(\S.*)", re.IGNORECASE)
_COMMAND = re.compile(r"@([^\s(]+)")  # the name stops at whitespace or the macro's `(`
_RENAME = re.compile(r"【([^【】]+)】[ \t]+【([^【】]+)】")


@dataclass(frozen=True)
class IncDictionary:
    commands: frozenset[str] = frozenset()  # command names without their `@`
    names: Mapping[str, str] = field(default_factory=dict)  # a `【name】` (no brackets) -> the name it is defined as


EMPTY = IncDictionary()


def parse_inc(text: str) -> IncDictionary:
    """The dictionary one `.inc` file's text defines."""
    commands: set[str] = set()
    names: dict[str, str] = {}
    for line in text.splitlines():
        directive = _DIRECTIVE.match(line.split("//", 1)[0])
        if directive is None:
            continue
        rest = directive.group(1).strip()
        if command := _COMMAND.match(rest):
            commands.add(command.group(1))
        elif rename := _RENAME.match(rest):
            names.setdefault(rename.group(1), rename.group(2))
    return IncDictionary(frozenset(commands), names)


def read_inc_dictionary(folder: Path, rels: Iterable[str]) -> IncDictionary:
    """The dictionary of every `.inc` among `rels` (paths under `folder`), read cp932 and in name order, so a name two
    files define is the first file's. A byte cp932 cannot read is replaced: the rest of the file still counts. A file
    that cannot be opened is an `OSError`."""
    commands: set[str] = set()
    names: dict[str, str] = {}
    for rel in sorted(r for r in rels if r.lower().endswith(INC_SUFFIX)):
        found = parse_inc((folder / rel).read_bytes().decode("cp932", errors="replace"))
        commands |= found.commands
        for name, value in found.names.items():
            names.setdefault(name, value)
    return IncDictionary(frozenset(commands), names)


def longest_command(token: str, dictionary: IncDictionary) -> int:
    """The length of the longest defined command name that is a prefix of `token` (an inline tag's name, without its
    `@`), or 0 when none is. What follows that prefix is text: `揺れ小` is the command `揺れ` and the word `小`."""
    return next((end for end in range(len(token), 0, -1) if token[:end] in dictionary.commands), 0)
