"""Identity of the semantic settings used to build a patch."""

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from app.db.models import Project
from app.engines.kirikiri.tags import effective_config
from app.projects import parser_config
from app.semantic_macros import masking_context_key

POLICY_FILE = "semantic-policy.json"
# facts about the build, not its identity
_BUILD_FACTS = ("errors_left_out", "font_lowered", "export_digest")


def project_policy(project: Project) -> tuple[dict[str, str], tuple]:
    config = effective_config(parser_config(project), engine=project.engine, line_type="dialogue")
    return dict(config.semantic_macros), masking_context_key(config)


def _record(engine: str, mapping: dict[str, str], masking_context: tuple, built_at: datetime) -> dict:
    if built_at.tzinfo is None:
        built_at = built_at.replace(tzinfo=UTC)
    return {"schema": 1, "engine": engine, "mapping": dict(sorted(mapping.items())),
            "masking_context": masking_context, "built_at": built_at.astimezone(UTC).isoformat()}


def _write_record(build_dir: Path, record: dict) -> None:
    build_dir.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=build_dir, delete=False) as f:
            name = f.name
            json.dump(record, f, ensure_ascii=False)
        os.replace(name, build_dir / POLICY_FILE)
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)



def invalidate_build_policy(build_dir: Path) -> None:
    _write_record(build_dir, {"schema": 1, "state": "building"})


def write_build_policy(build_dir: Path, *, engine: str, mapping: dict[str, str],
                       masking_context: tuple, built_at: datetime, errors_left_out: int, font_lowered: int,
                       export_digest: str | None = None) -> None:
    facts = {"errors_left_out": errors_left_out, "font_lowered": font_lowered}
    if export_digest is not None:
        facts["export_digest"] = export_digest
    _write_record(build_dir, _record(engine, mapping, masking_context, built_at) | facts)


def _read_record(build_dir: Path) -> dict | None:
    try:
        record = json.loads((build_dir / POLICY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return None
    return record if isinstance(record, dict) else None


def read_errors_left_out(build_dir: Path) -> int | None:
    """What the last build left out for a QC error; None when its record is missing, old or still being written."""
    count = (_read_record(build_dir) or {}).get("errors_left_out")
    return count if isinstance(count, int) else None


def read_font_lowered(build_dir: Path) -> int | None:
    """How many messages the last build drew at a smaller font; None when its record is missing, old or still being written."""
    count = (_read_record(build_dir) or {}).get("font_lowered")
    return count if isinstance(count, int) else None


def read_export_digest(build_dir: Path) -> str | None:
    """`patching.export_digest` of what the last build took; None when its record is missing, old or still being written."""
    digest = (_read_record(build_dir) or {}).get("export_digest")
    return digest if isinstance(digest, str) else None


def is_building(build_dir: Path) -> bool:
    """A build that is running, or that failed or was killed before it wrote its record."""
    return (_read_record(build_dir) or {}).get("state") == "building"


def build_policy_matches(build_dir: Path, *, engine: str, mapping: dict[str, str],
                         masking_context: tuple, built_at: datetime | None) -> bool:
    try:
        record = json.loads((build_dir / POLICY_FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return not mapping
    except (OSError, ValueError, UnicodeError):
        return False
    if built_at is None:
        return False
    if isinstance(record, dict):
        record = {k: v for k, v in record.items() if k not in _BUILD_FACTS}
    expected = _record(engine, mapping, masking_context, built_at)
    return record == json.loads(json.dumps(expected, ensure_ascii=False))
