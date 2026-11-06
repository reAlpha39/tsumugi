import pytest

from app.engines.kirikiri.detect import (
    PARSER_NOTE,
    TAG_NAME_SPEAKER,
    detect_message_end,
    detect_speakers,
    first_import_keys,
)
from app.engines.kirikiri.ks_parser import ParserConfig

NAMES = ["莉愛", "澪", "忍"]


def scripts(messages: list[str], per_script: int = 10) -> list[str]:
    return ["".join(messages[i : i + per_script]) for i in range(0, len(messages), per_script)]


def talk(n: int, name: str | None = None) -> str:
    return f"@Talk name={name or NAMES[n % 3]} voice=V{n}\n本文{n}\n@Hitret id={n}\n\n"


def narration(n: int) -> str:
    return f"本文{n}\n@Hitret id={n}\n\n"


def p_named(n: int, name: str | None) -> str:
    head = f"@Talk name={name}\n" if name else ""
    return f"{head}本文{n}[p]\n"


def config_with(keys: dict) -> ParserConfig:
    return ParserConfig.from_dict(keys)


def test_talk_name_is_picked():
    texts = scripts([talk(n) for n in range(72)] + [narration(n) for n in range(8)], per_script=5)
    end = detect_message_end(texts, ParserConfig())
    assert end == {"boundary_tags": ["p", "cm", "er", "Hitret"], "blank_line_ends_message": False}
    finding = detect_speakers(texts, config_with(end))
    assert finding.keys == {"speaker_tag": "Talk.name", "speaker_tag_export": False}
    assert (finding.messages, finding.named, finding.names) == (80, 72, 3)
    assert "Talk.name" in finding.summary


def test_tag_name_is_picked():
    named = [f'[vo s="x"][【{NAMES[n % 3]}】]「本文{n}」[p]\n' for n in range(60)]
    plain = [f"[fc]本文{n}[p]\n" for n in range(60)]
    texts = scripts([m for pair in zip(named, plain) for m in pair])
    finding = detect_speakers(texts, ParserConfig())
    assert finding.keys == {"speaker_tag_pattern": TAG_NAME_SPEAKER}
    assert finding.keys["speaker_tag_pattern"] == "^【(.+?)】$"
    assert (finding.messages, finding.named, finding.names) == (120, 60, 3)


def test_text_pattern_already_naming_a_fifth_changes_nothing():
    messages = [f"【{NAMES[n % 3]}】「本文{n}」[p]\n" if n % 5 == 0 else f"本文{n}[p]\n" for n in range(200)]
    finding = detect_speakers(scripts(messages), ParserConfig())
    assert finding.keys == {}
    assert finding.named == 40


def test_floors():
    def run(total: int, named: int, names: list[str]) -> dict:
        messages = [p_named(n, names[n % len(names)] if n < named else None) for n in range(total)]
        return detect_speakers(scripts(messages), ParserConfig()).keys

    ok = {"speaker_tag": "Talk.name", "speaker_tag_export": False}
    assert run(400, 80, NAMES) == ok  # 20% passes
    assert run(400, 76, NAMES) == {}  # 19% fails
    assert run(100, 50, NAMES) == ok  # 50 messages pass
    assert run(100, 49, NAMES) == {}  # 49 fail
    assert run(100, 100, ["莉愛"]) == {}  # a single name fails
    assert run(100, 100, NAMES) == ok


def test_per_line_japanese_attribute_loses_to_the_cast():
    both = [f"@cg title=夕焼け{n}\n@Talk name={NAMES[n % 3]}\n本文{n}[p]\n" for n in range(120)]
    assert detect_speakers(scripts(both), ParserConfig()).keys["speaker_tag"] == "Talk.name"
    only_cg = [f"@cg title=夕焼け{n}\n本文{n}[p]\n" for n in range(120)]
    assert detect_speakers(scripts(only_cg), ParserConfig()).keys == {}


def test_r_is_never_a_message_end():
    texts = [f"本文{n}a[r]\n本文{n}b[r]\n\n" for n in range(12)]
    assert detect_message_end(texts, ParserConfig()) == {"blank_line_ends_message": True}


def blank_separated(per_script: int, ending: str) -> list[str]:
    msgs = [f"【{NAMES[i % 3]}】本文{i}" for i in range(per_script)]
    return ["\n\n".join(msgs) + f"\n{ending}\n" for _ in range(20)]


@pytest.mark.parametrize(("per_script", "ending"), [(30, "@jump storage=next.ks"), (8, "@fadeout time=500")])
def test_a_scene_command_after_blank_line_messages_is_not_a_message_end(per_script, ending):
    texts = blank_separated(per_script, ending)
    assert detect_message_end(texts, ParserConfig()) == {"blank_line_ends_message": True}
    keys, _ = first_import_keys(texts, {})
    assert "boundary_tags" not in keys


def end_corpus(with_hitret: int) -> list[str]:
    runs = [f"本文{n}\n@Hitret id={n}\n" if n < with_hitret else f"本文{n}\n*lbl{n}\n" for n in range(100)]
    return scripts(runs, per_script=5)


def test_message_end_needs_ninety_percent():
    assert detect_message_end(end_corpus(89), ParserConfig()) == {"blank_line_ends_message": True}
    assert detect_message_end(end_corpus(90), ParserConfig()) == {
        "boundary_tags": ["p", "cm", "er", "Hitret"],
        "blank_line_ends_message": False,
    }


def test_message_end_not_run_when_p_splits_the_game():
    texts = scripts([f"本文{n}[p]\n" for n in range(100)])
    assert detect_message_end(texts, ParserConfig()) == {"blank_line_ends_message": False}


def test_message_end_not_run_with_fewer_than_ten_scripts():
    texts = scripts([f"本文{n}\n@Hitret id={n}\n" for n in range(40)], per_script=10)
    assert detect_message_end(texts, ParserConfig()) == {"blank_line_ends_message": False}


def test_held_keys_are_never_written():
    texts = scripts([talk(n) for n in range(80)], per_script=5)
    keys, _ = first_import_keys(texts, {"speaker_tag": None})
    assert "boundary_tags" in keys
    assert not {"speaker_pattern", "speaker_tag", "speaker_tag_pattern"} & keys.keys()
    held = {"boundary_tags": ["p", "cm", "er", "Hitret"]}
    keys, note = first_import_keys(texts, held)
    assert keys == {"speaker_tag": "Talk.name", "speaker_tag_export": False}
    assert "boundary_tags" not in keys and "blank_line_ends_message" not in keys
    assert note and "Talk.name" in note


def test_first_import_keys_merges_keys_and_note():
    texts = scripts([talk(n) for n in range(80)], per_script=5)
    keys, note = first_import_keys(texts, {})
    assert keys == {
        "boundary_tags": ["p", "cm", "er", "Hitret"],
        "blank_line_ends_message": False,
        "speaker_tag": "Talk.name",
        "speaker_tag_export": False,
    }
    assert note.startswith("Hitret ends a message (Settings › Text box); ")


def test_first_import_note_for_blank_line_fallback_and_for_nothing():
    texts = [f"本文{n}a[r]\n本文{n}b[r]\n\n" for n in range(12)]
    keys, note = first_import_keys(texts, {})
    assert keys == {"blank_line_ends_message": True}
    assert note == PARSER_NOTE
    keys, note = first_import_keys(scripts([f"本文{n}[p]\n" for n in range(100)]), {})
    assert keys == {"blank_line_ends_message": False}
    assert note is None


def test_a_held_speaker_tag_export_is_a_held_speaker_key():
    texts = scripts([talk(n) for n in range(80)], per_script=5)
    keys, _ = first_import_keys(texts, {"speaker_tag_export": True})
    assert not {"speaker_pattern", "speaker_tag", "speaker_tag_pattern", "speaker_tag_export"} & keys.keys()
