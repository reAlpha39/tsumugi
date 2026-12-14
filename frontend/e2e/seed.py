"""Prepares the e2e world in <dir> before the backend starts: a fixture game, settings with the fake runner, a workspace."""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from tests.fixtures import SAMPLE_KS, ks_bytes  # noqa: E402
from tests.helpers.xp3 import write_xp3  # noqa: E402


DIR_NAME = "gt-e2e"  # the folder is deleted first, so only one with this exact name is ever touched


def seed(root: Path) -> None:
    if root.name != DIR_NAME:
        raise SystemExit(f"refusing to seed {root}: the folder must be named {DIR_NAME}")
    if root.exists():
        shutil.rmtree(root)
    game = root / "game"
    game.mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    write_xp3(game / "data.xp3", {"scenario/first.ks": ks_bytes(SAMPLE_KS, "cp932")})
    scripts = root / "scripts" / "scenario"
    scripts.mkdir(parents=True)
    (scripts / "first.ks").write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    config = root / "config"
    config.mkdir()
    settings = {
        "access_token": "e2e-token",
        "bind_host": "127.0.0.1",  # the token is guessable, so never listen on the network
        "runners": [
            {"name": "fake", "base_url": "http://127.0.0.1:8799/v1", "model": "fake"},
            # a long host and model, so the runner table's meta lines are tested at their widest
            {"name": "long-host-runner", "base_url": "https://very-long-subdomain-for-a-provider.example-inference-host.com/v1", "model": "provider/a-very-long-model-name-with-a-version-and-a-size-70b-instruct", "reasoning": "high", "batch": True},
            {"name": "agy-layout", "type": "agy", "model": "gemini-4-hydrogen-medium"},
        ],
        "assistant": {"runner": "fake"},
    }
    (config / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    (root / "workspace").mkdir()

    japanese = "秤事" * 10  # a realistic term; the 300-character texts are the note, the reason and the when-note
    long_note = "あ" * 300
    long_reason = "理由" * 150
    judge_reason = "判断" * 150  # a different text from long_reason, so each can be found on its own
    long_hint = "桜の木" * 30
    layout_forms = {
        "japanese": japanese,
        "long_note": long_note,
        "long_reason": long_reason,
        "judge_reason": judge_reason,
        "long_hint": long_hint,
        "pending_forms": [{
            "id": 92, "entry_id": 1, "source_term": japanese, "main_form": "Hakarigoto",
            "text": "Hakarigoto ceremony", "when_note": "", "status": "pending", "origin": "fluency",
            "line_id": 42, "reason": long_reason, "draft_note": long_note,
        }],
        "term_notes": [{"line_id": 42, "note": long_note, "created_at": "2026-11-06T00:00:00Z"}],
        "glossary": {
            "id": 1, "source_term": japanese, "target_term": "Hakarigoto", "category": "concept",
            "notes": "", "kind": "flexible", "note_count": 1,
            "forms": [
                {"id": 91, "text": "Hakarigoto ritual", "when_note": long_note, "status": "listed", "origin": "owner", "line_id": None, "reason": "", "draft_note": ""},
                {"id": 92, "text": "Hakarigoto ceremony", "when_note": "", "status": "pending", "origin": "fluency", "line_id": 42, "reason": long_reason, "draft_note": long_note},
                {"id": 94, "text": "Hakarigoto rite", "when_note": "In formal scenes", "status": "listed", "origin": "judge", "line_id": 77, "reason": judge_reason, "draft_note": ""},
                {"id": 95, "text": long_hint, "when_note": "", "status": "suggested", "origin": "judge", "line_id": 78, "reason": "", "draft_note": ""},
            ],
        },
    }
    long_english = "Hakarigoto" * 12  # no space to break at
    layout_forms["flagged"] = {
        "proposals": {
            "job": None, "counts": {"pending": 0, "flagged": 1, "accepted": 0, "rejected": 0},
            "pending_by_kind": {"glossary": 0, "character": 0, "style_guide": 0},
            "flagged_by_kind": {"glossary": 1, "character": 0, "style_guide": 0}, "total": 1,
            "items": [{
                "id": 301, "kind": "glossary", "key": japanese, "status": "flagged", "note": None, "samples": [],
                "payload": {
                    "english": long_english, "category": "concept", "entry_note": "", "kind": "flexible", "marker": "",
                    "evidence": {"form_lines": 1, "term_lines": 3}, "sample_line_ids": [],
                    "judged": {"verdict": "flag", "reason": long_reason, "runner": "judge"},
                },
            }],
        },
        "entry_flags": [{
            "id": 93, "entry_id": 1, "source_term": japanese, "main_form": "Hakarigoto", "text": long_english,
            "reason": long_reason, "line_id": 123456789012, "created_at": "2026-11-06T00:00:00",
        }],
    }
    (root / "layout-forms.json").write_text(json.dumps(layout_forms, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    seed(Path(sys.argv[1]))
