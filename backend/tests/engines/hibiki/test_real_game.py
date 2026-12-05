"""The hibiki engine against the real game 新妻ＬＯＶＥＬＹ×Ｃ∧ＴＩＯＮ.

Every test here is guarded by REAL_GAME.is_dir(), and every write goes into tmp_path: nothing in the game folder is created, changed or deleted. The values (the 259-byte key, the 15 *.lst tables, 446 imported scripts, 53,898 messages/choices and the 00共通_010401_00.ks round-trip) come from this installed game.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ExportMessage, promote_source
from app.engines.hibiki import dat as dat_module
from app.engines.hibiki.adapter import BUILD_MANIFEST, HibikiAdapter
from app.engines.hibiki.dat import extract_rsrc_idi_arc, parse_toc, read_exe_bundle, xor_payload

# set HIBIKI_REAL_GAME in local.env to run these against an installed game; unset, `Path("")` is the cwd, so say it
_INSTALLED = bool(os.environ.get("HIBIKI_REAL_GAME"))
REAL_GAME = Path(os.environ["HIBIKI_REAL_GAME"]) if _INSTALLED else Path("HIBIKI_REAL_GAME-is-not-set")
TARGET_SCRIPT = "00共通_010401_00.ks"
KEY_LENGTH = 259
TOTAL_MESSAGES = 53898
TOTAL_CHOICES = 201
IMPORTED_FILES = 446  # 449 `.ks` entries; three hold no message and are skipped

pytestmark = pytest.mark.skipif(not (_INSTALLED and REAL_GAME.is_dir()),
                               reason="HIBIKI_REAL_GAME is not set in local.env")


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


def test_read_exe_bundle_recovers_the_key_init_and_every_lst():
    bundle = read_exe_bundle(REAL_GAME / "bride.exe")

    assert len(bundle.key) == KEY_LENGTH
    assert bundle.init_text is not None and len(bundle.init_text) > 1000
    assert sorted(bundle.lsts) == [
        "alpha", "bgimage", "bgimage_l", "bgm", "evimage", "evimage_l", "font", "image", "others",
        "psb", "rule", "sound", "system", "thumbnail", "voice",
    ]

    # Method B (the .lst padding fallback) must recover the same key from bride.exe, including alpha.lst's
    # entry 16 with its leftover non-0x80 name-field bytes.
    exe_bytes = (REAL_GAME / "bride.exe").read_bytes()
    assert dat_module._scan_lst_fallback(exe_bytes, extract_rsrc_idi_arc(exe_bytes)) == bundle.key


# --- import ------------------------------------------------------------------


def test_import_reads_every_script_from_the_real_game(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    result = import_real(work)

    assert result.unreadable == []
    assert sum(len(f.messages) for f in result.files) == TOTAL_MESSAGES
    assert sum(1 for f in result.files for m in f.messages if m.line_type == "choice") == TOTAL_CHOICES
    assert len(result.files) == IMPORTED_FILES
    assert all(f.relative_path.endswith(".ks") for f in result.files)

    meta = json.loads((work / "source" / "hibiki-meta.json").read_text(encoding="utf-8"))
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


# --- row cap -------------------------------------------------------------------


def test_both_row_cap_sites_occur_once_at_the_measured_offsets():
    """The owner's in-game checks changed 0x60176 (`1F` to `3D`, the main window's cap) and 0x61A0B (`03` to `02`, the
    name box's `sar`); the patterns must find exactly those bytes, and cap 61 must give the exe the owner played."""
    import hashlib

    from app.engines.hibiki.row_cap import CAP_STORE, NAME_BOX_DIVIDE, patch_row_cap

    exe_bytes = (REAL_GAME / "bride.exe").read_bytes()
    assert hashlib.sha256(exe_bytes).hexdigest().startswith("14ebc2b2")
    assert exe_bytes.count(CAP_STORE) == 1
    assert exe_bytes.find(CAP_STORE) + 6 == 0x60176
    assert exe_bytes.count(NAME_BOX_DIVIDE) == 1
    assert exe_bytes.find(NAME_BOX_DIVIDE) + len(NAME_BOX_DIVIDE) - 1 == 0x61A0B
    patched = patch_row_cap(exe_bytes, 61)
    assert [i for i, (a, b) in enumerate(zip(exe_bytes, patched)) if a != b] == [0x60176, 0x61A0B]
    assert hashlib.sha256(patched).hexdigest() == "cdaced7de62d7ba0973ede9b3270f7f4a54d5a41f09b603643ec27151d619eda"
