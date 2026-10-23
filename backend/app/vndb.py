"""A small client for the VNDB HTTPS API: find a novel, then list its characters (spec 2.4).

Everything that goes wrong becomes a `VndbError` whose message is safe to show the user;
response text never reaches it.
"""

import re
from dataclasses import dataclass
from typing import Generic, TypeVar

import httpx
from pydantic import BaseModel, ConfigDict

BASE_URL = "https://api.vndb.org/kana"
USER_AGENT = "game-translator"
MAX_PAGES = 10
TIMEOUT_S = 10
SEARCH_RESULTS = 10
CHARACTERS_PER_PAGE = 100
NAME_MAX = 200
DESCRIPTION_MAX = 5000
MAX_REPLY_BYTES = 4 * 1024 * 1024  # 100 characters with 5,000-character descriptions is about 1.5 MB
BUSY = "VNDB is busy, try again in a minute"
UNREACHABLE = "Could not reach VNDB"
GENDERS = {"m": "male", "f": "female", "o": "non-binary", "a": "ambiguous", "b": "both", "n": "none"}


class VndbError(Exception):
    """The message is the user-facing text."""


@dataclass(frozen=True)
class VnHit:
    id: str
    title: str
    alttitle: str | None
    released: str | None


@dataclass(frozen=True)
class VndbCharacter:
    id: str
    name: str
    original: str | None
    aliases: tuple[str, ...]
    description: str  # cleaned and capped
    gender: str  # a word, or "" when VNDB has none


class _Row(BaseModel):
    model_config = ConfigDict(strict=True)  # unknown fields are ignored; wrong types are not


class _VnRow(_Row):
    id: str
    title: str
    alttitle: str | None = None
    released: str | None = None


class _CharacterRow(_Row):
    id: str
    name: str
    original: str | None = None
    aliases: list[str] = []
    description: str | None = None
    sex: list[str | None] | None = None
    gender: list[str | None] | None = None


Row = TypeVar("Row", bound=_Row)


class _Page(_Row, Generic[Row]):
    results: list[Row]
    more: bool = False


_SPOILER_TAG = re.compile(r"(\[/?spoiler\])", re.I)
# [^\]\[] (not just [^\]]) keeps a run of unclosed "[a=" from rescanning to the end of the text from every "["
_CODE = re.compile(r"\[/?[a-z]+(?:=[^\]\[]*)?\]", re.I)


def _without_spoilers(text: str) -> str:
    """One pass with a depth count, so nested spoilers hide their text too; an unclosed one hides the rest."""
    depth, kept = 0, []
    for part in _SPOILER_TAG.split(text):
        tag = part.lower()
        if tag == "[spoiler]":
            depth += 1
        elif tag == "[/spoiler]":
            depth = max(depth - 1, 0)  # a stray closer is just dropped
        elif depth == 0:
            kept.append(part)
    return "".join(kept)


def clean_description(text: str) -> str:
    text = _CODE.sub("", _without_spoilers(text))  # [url=..]text[/url] and the other codes keep their text
    return " ".join(text.split())[:DESCRIPTION_MAX]


def gender_word(sex: list | None, gender: list | None) -> str:
    """Only the first element counts (the one that is not a spoiler); `gender` wins over `sex`."""
    code = (gender[0] if gender else None) or (sex[0] if sex else None)
    return GENDERS.get(code, "")


def _post(client: httpx.Client, path: str, body: dict, row: type[Row]) -> _Page[Row]:
    try:
        response = client.post(path, json=body)
    except httpx.HTTPError as exc:  # timeouts and every other transport failure
        raise VndbError(UNREACHABLE) from exc
    if response.status_code == 429:
        raise VndbError(BUSY)
    if not response.is_success or len(response.content) > MAX_REPLY_BYTES:
        raise VndbError(UNREACHABLE)
    try:
        return _Page[row].model_validate(response.json())
    except ValueError as exc:  # invalid JSON, or a body of the wrong shape (ValidationError is a ValueError)
        raise VndbError(UNREACHABLE) from exc


def _client(transport: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(
        base_url=BASE_URL, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S, transport=transport
    )


def search_vn(query: str, transport: httpx.BaseTransport | None = None) -> list[VnHit]:
    """`v<digits>` looks that novel up by id; anything else is a title search."""
    query = query.strip()
    is_id = re.fullmatch(r"v\d+", query, flags=re.I) is not None
    filters = ["id", "=", query.lower()] if is_id else ["search", "=", query]
    body = {"filters": filters, "fields": "title, alttitle, released", "results": SEARCH_RESULTS}
    with _client(transport) as client:
        page = _post(client, "vn", body, _VnRow)
    return [VnHit(r.id, r.title, r.alttitle, r.released) for r in page.results]


def _character(row: _CharacterRow) -> VndbCharacter:
    return VndbCharacter(
        id=row.id,
        name=row.name[:NAME_MAX],
        original=row.original[:NAME_MAX] if row.original is not None else None,
        aliases=tuple(alias[:NAME_MAX] for alias in row.aliases),
        description=clean_description(row.description or ""),
        gender=gender_word(row.sex, row.gender),
    )


def fetch_characters(vndb_id: str, transport: httpx.BaseTransport | None = None) -> list[VndbCharacter]:
    body = {
        "filters": ["vn", "=", ["id", "=", vndb_id]],
        "fields": "name, original, aliases, description, sex, gender",
        "results": CHARACTERS_PER_PAGE,
    }
    characters: list[VndbCharacter] = []
    with _client(transport) as client:
        for number in range(1, MAX_PAGES + 1):
            page = _post(client, "character", {**body, "page": number}, _CharacterRow)
            characters.extend(_character(row) for row in page.results)
            if not page.more:
                return characters
    raise VndbError(UNREACHABLE)  # still more after MAX_PAGES pages
