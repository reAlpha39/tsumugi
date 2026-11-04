"""`artemis.lua_scenario`: the message blocks of a generated `scenario/*.lua`, read into entries and written back.

Every message here is invented; the layout of the fixtures is the game's own (measured, see the module). A file the
reader does not fully understand is refused with `None` rather than half-read, and the writer refuses it too rather
than write part of it.
"""

import pytest

from app.engines.artemis.lua_scenario import is_scenario, read_entries, write_script

ANN = '{[1] = "name", ["0"] = [[Ann]], ["1"] = [[v1]]}'
BOB = '{[1] = "name", ["0"] = [[Bob]], ["1"] = [[v2]]}'
CHOICE = '{[1] = "sel_text", ["file"] = [[a_b]], ["text"] = [[first line]], ["label"] = [[select1]]}'
CHARSEL = '{[1] = "charsel_text", ["file"] = [[a_c]], ["text"] = [[second line]]}'


def _tags(*tags: str) -> str:
    """A `["tag"]` body: the numbered sub-tables the game writes, one per tag."""
    return "".join(f"[{n}] = {tag}, " for n, tag in enumerate(tags, 1))


def _block(number: int, text: str | None = None, tags: str | None = None, prev: bool = False) -> str:
    """One numbered block in the file's own layout: `[n] = \\t{`, two-tab keys, a two-tab brace."""
    lines = []
    if text is not None:
        lines.append(f'["text"] = {{[[{text}]]}}')
    if tags is not None:
        lines.append(f'["tag"] = {{{tags}}}')
    if prev:
        lines.append('["prev"] = {["wait"] = {[1] = "1", [2] = [[wait]]}, }')
    return f"[{number}] = \t{{\r\n" + "".join(f"\t\t{line},  \r\n" for line in lines) + "\t\t},\r\n"


def _file(*blocks: str, name: str = "a") -> bytes:
    return (f'scenario["{name}"] = {{\r\n' + "".join(blocks) + "\r\n}\r\n").encode()


def test_a_block_with_only_text_is_a_message():
    assert read_entries(_file(_block(1, text="one"))) == [{"message": "one"}]


def test_a_name_tag_gives_the_speaker():
    assert read_entries(_file(_block(1, text="one", tags=_tags(ANN)))) == [{"name": "Ann", "message": "one"}]


def test_the_first_name_tag_wins_and_the_second_is_not_a_message():
    # a character-select scene names two characters in one block
    entries = read_entries(_file(_block(1, text="one", tags=_tags(ANN, BOB))))
    assert entries == [{"name": "Ann", "message": "one"}]


def test_choices_follow_the_blocks_own_message_in_tag_order():
    entries = read_entries(_file(_block(1, text="one", tags=_tags(CHOICE, CHARSEL))))
    assert entries == [{"message": "one"}, {"message": "first line"}, {"message": "second line"}]


def test_a_choice_in_a_block_without_text_is_still_an_entry():
    # measured: one block holds only a choice, no message of its own
    assert read_entries(_file(_block(1, tags=_tags(CHOICE)))) == [{"message": "first line"}]


def test_prev_is_skipped_and_its_absence_changes_nothing():
    with_prev = _file(_block(1, text="one", tags=_tags(ANN), prev=True), _block(2, text="two"))
    without = _file(_block(1, text="one", tags=_tags(ANN)), _block(2, text="two"))
    assert read_entries(with_prev) == read_entries(without) == [
        {"name": "Ann", "message": "one"},
        {"message": "two"},
    ]


def test_two_scenario_tables_in_one_file_are_read_in_file_order():
    data = _file(_block(1, text="one"), name="a") + _file(_block(1, text="two"), name="b")
    assert read_entries(data) == [{"message": "one"}, {"message": "two"}]


def test_a_quoted_message_is_refused_like_any_other_shape():
    # the game writes every message as `{[[…]]}`, and only that shape is understood
    assert read_entries(_file('[1] = \t{\r\n\t\t["text"] = {"one"},  \r\n\t\t},\r\n')) is None


@pytest.mark.parametrize(
    "data",
    [
        # a levelled long bracket, which the game never writes and this scanner cannot end
        b'scenario["a"] = {\r\n[1] = \t{\r\n\t\t["text"] = {[=[one]=]},\r\n\t\t},\r\n\r\n}\r\n',
        # an unclosed long bracket
        b'scenario["a"] = {\r\n[1] = \t{\r\n\t\t["text"] = {[[one},\r\n\t\t},\r\n\r\n}\r\n',
        # a `["text"]` that is not a `{[[…]]}` table
        _file('[1] = \t{\r\n\t\t["text"] = "one",  \r\n\t\t},\r\n'),
        # a `["text"]` holding two strings: two messages in one block is not a shape this reader knows
        _file('[1] = \t{\r\n\t\t["text"] = {[[one]], [[two]]},  \r\n\t\t},\r\n'),
        # no scenario table at all (the game's `scenario/label.lua` holds `label[…]` tables)
        b'\r\nlabel["start"] = {}\r\n',
        # a block key outside the measured grammar
        _file('[1] = \t{\r\n\t\t["bogus"] = {[[one]]},  \r\n\t\t},\r\n'),
        # a name tag with no speaker slot
        _file(_block(1, text="one", tags='{[1] = "name"}')),
        # a choice tag with no text
        _file(_block(1, text="one", tags='{[1] = "sel_text"}')),
        # a choice text that is not a `[[…]]` string: it is read, but there is no body to write a translation into
        _file(_block(1, text="one", tags='{[1] = "sel_text", ["text"] = "first line"}')),
        # bytes that are not UTF-8
        b'scenario["a"] = {\r\n[1] = \t{\r\n\t\t["text"] = {[[\xff]]},\r\n\t\t},\r\n\r\n}\r\n',
    ],
)
def test_a_file_outside_the_measured_grammar_is_refused(data):
    assert read_entries(data) is None


def _messages(data: bytes) -> list[str]:
    """The messages of a file, as a caller of `write_script` builds them: one per entry, unchanged."""
    entries = read_entries(data)
    assert entries is not None
    return [entry["message"] for entry in entries]


def test_writing_a_file_back_with_its_own_messages_is_byte_identical():
    data = _file(_block(1, text="one", tags=_tags(ANN, CHOICE), prev=True), _block(2, text="two", tags=_tags(CHARSEL)))
    assert b"\r\n" in data
    assert write_script(data, _messages(data)) == data


def test_one_replaced_message_changes_only_that_string():
    data = _file(_block(1, text="one", tags=_tags(ANN)), _block(2, text="two"))
    written = write_script(data, ["changed", "two"])
    assert written == data.replace(b"[[one]]", b"[[changed]]")
    assert read_entries(written) == [{"name": "Ann", "message": "changed"}, {"message": "two"}]


def test_the_last_message_of_the_file_is_replaced():
    # a message at the very end has nothing after it to keep the splice inside the file
    data = _file(_block(1, text="one"), _block(2, text="two"))
    assert write_script(data, ["one", "last"]) == data.replace(b"[[two]]", b"[[last]]")


def test_a_choice_text_is_replaced_where_its_tag_holds_it():
    data = _file(_block(1, text="one", tags=_tags(CHOICE, CHARSEL)))
    written = write_script(data, ["one", "first choice", "second choice"])
    assert written == data.replace(b"[[first line]]", b"[[first choice]]").replace(
        b"[[second line]]", b"[[second choice]]"
    )
    assert read_entries(written) == [
        {"message": "one"},
        {"message": "first choice"},
        {"message": "second choice"},
    ]


def test_a_tag_written_before_its_blocks_text_is_still_spliced_by_offset():
    # the generator writes a block's keys in whatever order it emitted, so a choice's bytes can come first in the
    # file while its entry comes second; splicing by entry order then shifts the wrong bytes and breaks the script
    data = _file(
        "[1] = \t{\r\n"
        f'\t\t["tag"] = {{{_tags(CHOICE)}}},  \r\n'
        '\t\t["text"] = {[[one]]},  \r\n'
        "\t\t},\r\n"
    )
    assert read_entries(data) == [{"message": "one"}, {"message": "first line"}]
    written = write_script(data, ["own message", "choice message"])
    assert written == data.replace(b"[[first line]]", b"[[choice message]]").replace(
        b"[[one]]", b"[[own message]]"
    )
    assert read_entries(written) == [{"message": "own message"}, {"message": "choice message"}]


def test_two_scenario_tables_are_both_written():
    data = _file(_block(1, text="one"), name="a") + _file(_block(1, text="two"), name="b")
    written = write_script(data, ["first", "second"])
    assert written == data.replace(b"[[one]]", b"[[first]]").replace(b"[[two]]", b"[[second]]")


def test_a_scenario_table_with_no_blocks_is_written_back_unchanged():
    data = _file()
    assert read_entries(data) == []
    assert write_script(data, []) == data


def test_a_replacement_holding_a_quote_or_a_backslash_is_written_as_it_is():
    # inside `[[…]]` neither character is special, so neither is escaped
    data = _file(_block(1, text="one"))
    message = 'say "hi" \\ bye'
    written = write_script(data, [message])
    assert written == data.replace(b"[[one]]", b'[[say "hi" \\ bye]]')
    assert read_entries(written) == [{"message": message}]


def test_an_identical_replacement_is_byte_identical():
    data = _file(_block(1, text="one", tags=_tags(ANN)))
    assert write_script(data, ["one"]) == data


def test_an_empty_replacement_empties_the_string():
    data = _file(_block(1, text="one"))
    assert write_script(data, [""]) == data.replace(b"[[one]]", b"[[]]")


@pytest.mark.parametrize("message", ["two]]three", "two]", "one\r\ntwo", "one\ntwo"])
def test_a_replacement_that_would_break_the_long_string_is_refused(message):
    data = _file(_block(1, text="one"), _block(2, text="two"))
    with pytest.raises(ValueError, match="entry 2"):
        write_script(data, ["one", message])


@pytest.mark.parametrize("messages", [["one"], ["one", "two", "three"]])
def test_a_message_count_that_does_not_match_the_entries_is_refused(messages):
    data = _file(_block(1, text="one"), _block(2, text="two"))
    with pytest.raises(ValueError):
        write_script(data, messages)


def test_a_file_the_reader_refuses_is_never_half_written():
    data = _file(_block(1, text="one")) + _file('[1] = \t{\r\n\t\t["bogus"] = {[[two]]},  \r\n\t\t},\r\n', name="b")
    assert read_entries(data) is None
    with pytest.raises(ValueError):
        write_script(data, ["one"])


def test_is_scenario_takes_a_scenario_lua_entry():
    assert is_scenario("scenario/01/a.lua", b'scenario["a"] = {\r\n}\r\n')
    # GARbro names entries with backslashes
    assert is_scenario("scenario\\01\\a.lua", b'scenario["a"] = {\r\n}\r\n')
    # the name alone is deliberately a superset: the listing filter has no bytes yet, so `label.lua` is admitted here
    # and only the bytes-mode call below rejects it
    assert is_scenario("scenario/label.lua")
    assert is_scenario("Scenario/01/a.lua")


def test_is_scenario_rejects_everything_else():
    assert not is_scenario("system/first.iet", b"pf8")
    assert not is_scenario("system/csv.lua", b'scenario["a"] = {\r\n}\r\n')
    # the game's `scenario/label.lua` is a label table, not a scenario
    assert not is_scenario("scenario/label.lua", b'\r\nlabel["start"] = {}\r\n')
