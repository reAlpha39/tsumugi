"""Which scripts of a game lead to which. A jump, a call or a choice holds the name of the script it goes to, in the
scripts of nearly every engine we read, so no engine's commands have to be known here. Yu-ris and Siglus games keep the
order of their scenes in a script of its own, which `script_flow` and `scene_flow` in their engines read."""

import re
from collections import Counter, defaultdict
from pathlib import Path

from app.engines.catsystem2.cst import CstError, _body
from app.engines.kirikiri.psb import PsbError, _unpacked
from app.importer import _file_key

_WORD = re.compile(r"\w+")


def read_links(source: Path, scripts: dict[int, str]) -> dict[int, list[int]]:
    """The scripts each script names, in the order it names them, for scripts given as {id: path below `source`}.
    A script that cannot be read has none, and so has a name two scripts share."""
    stems = {script: _file_key(path).split(".")[0] for script, path in scripts.items()}
    shared = Counter(stems.values())
    by_word: dict[str, list[tuple[int, re.Pattern[str]]]] = defaultdict(list)
    for script, stem in stems.items():
        word = _WORD.search(stem)
        if word and shared[stem] == 1:
            name = re.escape(stem)
            if stem.isalpha():  # a plain word (`opening`) is a script only outside a sentence
                name = rf"(?:(?<! ){name}|{name}(?![ ,!?'’]|\.\s))"
            # `-` is a part of a name too: `hs-b_1-0001` is a voice file.
            by_word[word[0]].append((script, re.compile(rf"(?<![\w-]){name}(?![\w-])")))
    links = {}
    for script, path in scripts.items():
        found: dict[int, int] = {}
        for text in _texts(source / path):
            for word in by_word.keys() & set(_WORD.findall(text)):
                for other, name in by_word[word]:
                    if other != script and other not in found and (match := name.search(text)):
                        found[other] = match.start()
        if found:
            links[script] = sorted(found, key=found.__getitem__)
    return links


def _texts(path: Path) -> list[str]:
    """A script's text in each encoding it can be in, in lower case. Bytes that are no text become noise around it."""
    try:
        data = path.read_bytes()
        data = _body(data) if data.startswith(b"CatScene") else _unpacked(data)
    except (OSError, CstError, PsbError):
        return []
    if data.startswith(b"\xff\xfe"):
        return [data.decode("utf-16", "replace").lower()]
    try:
        texts = [data.decode("utf-8")]
    except UnicodeDecodeError:
        texts = [data.decode("cp932", "replace"), data.decode("utf-8", "replace")]
    if data.count(0) > len(data) // 10:  # two-byte text inside a binary script starts at an even or an odd place
        texts += [data.decode("utf-16-le", "replace"), data[1:].decode("utf-16-le", "replace")]
    return [text.lower() for text in texts]
