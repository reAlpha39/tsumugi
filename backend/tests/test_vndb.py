import json
import time
from pathlib import Path

import httpx
import pytest

from app.vndb import (
    MAX_PAGES,
    MAX_REPLY_BYTES,
    VnHit,
    VndbError,
    clean_description,
    fetch_characters,
    gender_word,
    search_vn,
)

FIXTURE = Path(__file__).parent / "data" / "vndb_v36687_characters.json"
BUSY = "VNDB is busy, try again in a minute"
UNREACHABLE = "Could not reach VNDB"


def _character(cid="c1", **kw):
    row = {"id": cid, "name": "N", "original": None, "aliases": [], "description": None, "sex": None, "gender": None}
    return {**row, **kw}


def _page(results, more=False):
    return httpx.Response(200, json={"results": results, "more": more})


def _transport(handler):
    return httpx.MockTransport(handler)


def test_fetch_characters_maps_the_real_d_c_5_response():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, content=FIXTURE.read_bytes(), headers={"content-type": "application/json"})

    characters = fetch_characters("v36687", transport=_transport(handler))

    assert len(characters) == 18
    by_name = {c.name: c for c in characters}
    souma = by_name["Kujou Souma"]
    assert souma.original == "玖星 創眞" and souma.gender == "male"
    assert "Icchan" in by_name["Tokisaka Ichito"].aliases  # the Latin alias stays; filtering is not this module's job
    assert isinstance(by_name["Tokisaka Ichito"].aliases, tuple)
    assert by_name["Aisia"].gender == "female" and "[url" not in by_name["Aisia"].description
    assert by_name["Sagisawa Arisa"].description == ""
    assert seen == [
        {
            "filters": ["vn", "=", ["id", "=", "v36687"]],
            "fields": "name, original, aliases, description, sex, gender",
            "results": 100,
            "page": 1,
        }
    ]


def test_only_the_first_sex_or_gender_value_is_used():
    row = _character(original=None, sex=["f", "m"], gender=["f", "m"])
    [character] = fetch_characters("v1", transport=_transport(lambda request: _page([row])))
    assert character.gender == "female" and character.original is None and character.description == ""


@pytest.mark.parametrize(
    ("sex", "gender", "word"),
    [
        (["m", "f"], None, "male"),
        (["f"], [], "female"),
        (["m", "m"], ["o", "m"], "non-binary"),
        (["m", "m"], ["a", "m"], "ambiguous"),
        (["b", "b"], None, "both"),
        (["n", "n"], None, "none"),
        (["m", "m"], [None, "f"], "male"),
        (["x"], None, ""),
        (None, None, ""),
        ([], [], ""),
    ],
)
def test_gender_word(sex, gender, word):
    assert gender_word(sex, gender) == word


def test_names_aliases_and_originals_are_capped_at_200():
    row = _character(name="n" * 300, original="o" * 300, aliases=["a" * 300, "short"])
    [character] = fetch_characters("v1", transport=_transport(lambda request: _page([row])))
    assert len(character.name) == 200 and len(character.original) == 200
    assert [len(a) for a in character.aliases] == [200, 5]


def test_clean_description_drops_spoilers_and_keeps_link_text():
    assert clean_description("A [spoiler]dies[/spoiler] [url=https://x]friend[/url].") == "A friend."
    assert clean_description("[b]Bold[/b] and [quote]quoted[/quote]\n\n text") == "Bold and quoted text"
    assert clean_description("Safe [spoiler]never shown") == "Safe"  # an unclosed spoiler hides the rest
    assert clean_description("a [spoiler]x [spoiler]y[/spoiler] LEAK[/spoiler] b") == "a b"  # nested
    assert clean_description("a [SPOILER]LEAK[/Spoiler] b") == "a b"  # any case
    assert clean_description("a [/spoiler] b [spoiler]LEAK[/spoiler] c") == "a b c"  # a stray closer is just dropped
    assert clean_description("[spoiler]" * 50_000 + "LEAK") == ""
    assert len(clean_description("x" * 6000)) == 5000


@pytest.mark.parametrize(
    "hostile",
    ["[a=" * 50_000, "[a" * 100_000, "[" * 150_000, "[url=" + "[b]" * 50_000],
    ids=["open-tags-with-equals", "open-tags", "brackets", "url-then-codes"],
)
def test_clean_description_stays_fast_and_capped_on_hostile_input(hostile):
    started = time.perf_counter()
    cleaned = clean_description(hostile)
    assert time.perf_counter() - started < 2  # generous: it takes milliseconds
    assert len(cleaned) <= 5000


def _paged(last_page):
    """A handler that says `more` until `last_page`, and the list of page numbers it was asked for."""
    asked = []

    def handler(request):
        page = json.loads(request.content)["page"]
        asked.append(page)
        return _page([_character(f"c{page}")], more=page < last_page)

    return handler, asked


def test_paging_follows_more_and_stops_at_ten_pages():
    handler, asked = _paged(last_page=3)
    characters = fetch_characters("v1", transport=_transport(handler))
    assert asked == [1, 2, 3] and [c.id for c in characters] == ["c1", "c2", "c3"]

    handler, asked = _paged(last_page=MAX_PAGES)  # exactly ten pages is fine
    assert len(fetch_characters("v1", transport=_transport(handler))) == MAX_PAGES

    handler, asked = _paged(last_page=MAX_PAGES + 1)
    with pytest.raises(VndbError, match=UNREACHABLE):
        fetch_characters("v1", transport=_transport(handler))
    assert asked == list(range(1, MAX_PAGES + 1))  # no eleventh request


def test_search_by_title_and_by_id():
    bodies = []
    row = {"id": "v36687", "title": "D.C.5", "alttitle": "ダ・カーポ5", "released": "2026-01-01", "extra": 1}

    def handler(request):
        bodies.append(json.loads(request.content))
        return _page([row])

    transport = _transport(handler)
    by_title = search_vn("D.C.5", transport=transport)
    by_id = search_vn("v36687", transport=transport)

    assert bodies[0]["filters"] == ["search", "=", "D.C.5"]
    assert bodies[1]["filters"] == ["id", "=", "v36687"]
    assert all(b["fields"] == "title, alttitle, released" and b["results"] == 10 for b in bodies)
    assert by_title == by_id == [VnHit("v36687", "D.C.5", "ダ・カーポ5", "2026-01-01")]


def test_search_treats_a_missing_alttitle_and_release_as_none():
    transport = _transport(lambda request: _page([{"id": "v1", "title": "T", "alttitle": None, "released": None}]))
    assert search_vn("T", transport=transport) == [VnHit("v1", "T", None, None)]


def _reply_of_size(size):
    shell = json.dumps({"results": [], "more": False, "pad": ""})
    return httpx.Response(200, content=json.dumps({"results": [], "more": False, "pad": "x" * (size - len(shell))}))


def test_an_oversize_reply_is_refused_without_quoting_it():
    assert fetch_characters("v1", transport=_transport(lambda request: _reply_of_size(MAX_REPLY_BYTES))) == []
    with pytest.raises(VndbError) as raised:
        fetch_characters("v1", transport=_transport(lambda request: _reply_of_size(MAX_REPLY_BYTES + 1)))
    assert str(raised.value) == UNREACHABLE
    with pytest.raises(VndbError) as raised:
        search_vn("D.C.5", transport=_transport(lambda request: _reply_of_size(MAX_REPLY_BYTES + 1)))
    assert str(raised.value) == UNREACHABLE


def _timeout(request):
    raise httpx.ReadTimeout("slow")


def _refused(request):
    raise httpx.ConnectError("refused")


FAILURES = {
    "429": (lambda request: httpx.Response(429, text="slow down secret"), BUSY),
    "500": (lambda request: httpx.Response(500, text="boom secret"), UNREACHABLE),
    "302": (lambda request: httpx.Response(302, headers={"location": "http://evil/"}), UNREACHABLE),
    "timeout": (_timeout, UNREACHABLE),
    "transport": (_refused, UNREACHABLE),
    "invalid-json": (lambda request: httpx.Response(200, text="<html>nope</html>"), UNREACHABLE),
    "missing-results": (lambda request: httpx.Response(200, json={"more": False}), UNREACHABLE),
    "results-not-a-list": (lambda request: httpx.Response(200, json={"results": {"a": 1}}), UNREACHABLE),
    "more-not-a-bool": (lambda request: httpx.Response(200, json={"results": [], "more": "yes"}), UNREACHABLE),
    "row-wrong-type": (lambda request: _page([_character(name=5)]), UNREACHABLE),
    "eleven-pages": (lambda request: _page([_character()], more=True), UNREACHABLE),
}


@pytest.mark.parametrize("case", FAILURES)
def test_failures_raise_vndb_error_with_a_plain_message(case):
    handler, message = FAILURES[case]
    with pytest.raises(VndbError) as raised:
        fetch_characters("v1", transport=_transport(handler))
    assert str(raised.value) == message


@pytest.mark.parametrize("case", [c for c in FAILURES if c != "eleven-pages" and c != "row-wrong-type"])
def test_search_fails_the_same_way(case):
    handler, message = FAILURES[case]
    with pytest.raises(VndbError) as raised:
        search_vn("D.C.5", transport=_transport(handler))
    assert str(raised.value) == message


def test_requests_name_the_app_and_use_https():
    requests = []

    def handler(request):
        requests.append(request)
        return _page([])

    transport = _transport(handler)
    search_vn("D.C.5", transport=transport)
    fetch_characters("v1", transport=transport)

    assert [r.method for r in requests] == ["POST", "POST"]
    assert all(str(r.url).startswith("https://api.vndb.org/kana/") for r in requests)
    assert [r.url.path for r in requests] == ["/kana/vn", "/kana/character"]
    assert all(r.headers["user-agent"].startswith("game-translator") for r in requests)
