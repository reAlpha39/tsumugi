"""The hibiki engine against the real game 新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ.

Every test here is guarded by REAL_GAME.is_dir(), and every write goes into tmp_path: nothing in the game folder is created, changed or deleted. The values (the 259-byte key, the 15 *.lst tables, 446 imported scripts, 53,898 messages/choices and the 00共通_010401_00.ks round-trip) come from this installed game.

Two product bugs this file surfaced on the real game are pinned with xfail(strict=True): the marker turns into a hard failure the moment the bug is fixed, at which point the marker must be removed. Both block key recovery, so every step after detection is unreachable today.

1. app/engines/hibiki/dat.py _lst_decrypted demands every padding byte of a .lst record's 256-byte name field be 0x80. The real alpha.lst has one record whose name field carries leftover non-0x80 bytes (entry 16, al_01_vertical_010_o.png), so _key_decrypts rejects the true 259-byte key and both key-recovery methods (recover_key's .text loop and _scan_lst_fallback) fail. The key itself is located correctly; only the verification is too strict.
2. app/engines/hibiki/adapter.py HibikiAdapter.export_scripts reads the staged script with Path.read_text(encoding="cp932"), whose default universal-newline mode turns the real game's CRLF into LF. rewrite_ks then re-parses the script and compares each region's source_hash against the import's, so every multi-line message fails with StaleExport. Reading bytes and decoding (read_bytes().decode("cp932")) keeps the hashes identical; synthetic fixtures use \n only, which is why the unit tests never caught it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ExportMessage, promote_source
from app.engines.hibiki.adapter import BUILD_MANIFEST, HibikiAdapter
from app.engines.hibiki.dat import parse_toc, read_exe_bundle, xor_payload

REAL_GAME = Path(r"E:\OFFICELOVE\hibiki works\ALL×CATION\新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ")
TARGET_SCRIPT = "00共通_010401_00.ks"
KEY_LENGTH = 259
TOTAL_MESSAGES = 53898
TOTAL_CHOICES = 201
IMPORTED_FILES = 446  # 449 `.ks` entries; three hold no message and are skipped

pytestmark = pytest.mark.skipif(not REAL_GAME.is_dir(), reason=f"the real game is not installed at {REAL_GAME}")


def adapter() -> HibikiAdapter:
    return HibikiAdapter(load_settings())


def import_real(work: Path):
    """Import the real game into `work` (a `tmp_path` folder) and promote `source.new` to `source`."""
    result = adapter().import_scripts(REAL_GAME, None, work, {}, frozenset(), None)
    promote_source(work)
    return result


# --- detection (passes on the installed game) --------------------------------


def test_detect_picks_the_hibiki_adapter_for_the_real_game():
    found = detect(load_settings(), REAL_GAME)

    assert isinstance(found, HibikiAdapter)
    assert found.engine_name() == "hibiki"
    assert adapter().identify(REAL_GAME) is True
    assert not list(REAL_GAME.glob("*.tsumugi-orig")), "the live game folder must never hold our backups"


# --- executable bundle and key recovery --------------------------------------


@pytest.mark.xfail(strict=True, reason="dat._lst_decrypted rejects the true key: alpha.lst entry 16 has non-0x80 "
                                       "bytes in its name-field padding")
def test_read_exe_bundle_recovers_the_key_init_and_every_lst():
    bundle = read_exe_bundle(REAL_GAME / "bride.exe")

    assert len(bundle.key) == KEY_LENGTH
    assert bundle.init_text is not None and len(bundle.init_text) > 1000
    assert sorted(bundle.lsts) == [
        "alpha", "bgimage", "bgimage_l", "bgm", "evimage", "evimage_l", "font", "image", "others",
        "psb", "rule", "sound", "system", "thumbnail", "voice",
    ]


# --- import ------------------------------------------------------------------


@pytest.mark.xfail(strict=True, reason="import needs the recovered key, blocked by the same _lst_decrypted bug")
def test_import_reads_every_script_from_the_real_game(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    result = import_real(work)

    assert result.unreadable == []
    assert sum(len(f.messages) for f in result.files) == TOTAL_MESSAGES
    assert sum(1 for f in result.files for m in f.messages if m.line_type == "choice") == TOTAL_CHOICES
    assert len(result.files) == IMPORTED_FILES
    assert all(f.relative_path.endswith(".ks") for f in result.files)

    meta = json.loads((work / "source.new" / "hibiki-meta.json").read_text(encoding="utf-8"))
    assert len(bytes.fromhex(meta["key"])) == KEY_LENGTH
    assert meta["slot_rel"] == "append7.dat"
    assert meta["replaces_existing"] is False
    assert meta["original_sha256"] is None

    target = next(f for f in result.files if f.relative_path == TARGET_SCRIPT)
    assert any("《" in m.source_raw for m in target.messages)  # ruby arrives as a plain `base《reading》` hint
    assert any(m.line_type == "choice" for f in result.files for m in f.messages)  # `@exlink` text is a choice
    # A run of tag-only lines (a standalone `[se ...]`) never becomes a message.
    assert not [m for f in result.files for m in f.messages
                if m.source_raw.strip().startswith("[se ") and m.source_raw.strip().endswith("]")]


# --- export and build round-trip ---------------------------------------------


@pytest.mark.xfail(strict=True, reason="export needs the import (key recovery) and then hits the CRLF read_text "
                                       "newline translation that makes every multi-line message StaleExport")
def test_export_and_build_round_trip_one_real_script(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    result = import_real(work)
    target = next(f for f in result.files if f.relative_path == TARGET_SCRIPT)

    messages = []
    for message in target.messages:
        body = "EN " + message.source_raw
        if "[r]" not in body:
            body = body + "[r]second line"
        speaker = message.speaker_raw if message.line_type == "dialogue" else None
        messages.append(ExportMessage(message.ordinal, message.source_hash, speaker, body))

    written = adapter().export_scripts(work, {}, {TARGET_SCRIPT: messages}, work / "build/scripts")
    assert [p.name for p in written] == [TARGET_SCRIPT]
    patch = adapter().build_patch(work / "build/scripts", work / "build", work)

    assert patch.name == "patch.dat"
    assert patch.parent == work / "build"
    record = json.loads((work / "build" / BUILD_MANIFEST).read_text(encoding="utf-8"))
    assert record["slot_rel"] == "append7.dat"

    key = bytes.fromhex(json.loads((work / "source/hibiki-meta.json").read_text(encoding="utf-8"))["key"])
    data = patch.read_bytes()
    texts = {entry.name: xor_payload(data[entry.offset:entry.offset + entry.size], key).decode("cp932")
             for entry in parse_toc(data)}
    assert list(texts) == [TARGET_SCRIPT]
    assert "EN " in texts[TARGET_SCRIPT]
    assert "[r]second line" in texts[TARGET_SCRIPT]
    assert "\r\n" in texts[TARGET_SCRIPT]  # the real script's CRLF line endings are kept

    # The import wrote nothing into the game folder, only into tmp_path.
    assert not list(REAL_GAME.glob("*.tsumugi-orig"))
    assert not (REAL_GAME / "append7.dat").exists()
