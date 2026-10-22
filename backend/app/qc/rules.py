"""M1 QC rules: tag preservation and empty translation (spec 6)."""

from dataclasses import asdict, dataclass
from typing import Literal

from app.db.models import Line
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import keep_tags, stray_placeholders

Severity = Literal["error", "warning"]

TAG_PRESERVATION = "TAG_PRESERVATION"
EMPTY_TRANSLATION = "EMPTY_TRANSLATION"
REIMPORT_NEEDED = "Re-import needed"


def reimport_message(reason: str) -> str:
    """QC issue and pipeline failure for a source that no longer parses (parser_config changed since the import)."""
    return f"{REIMPORT_NEEDED}: the source no longer parses with the parser settings ({reason})"


@dataclass(frozen=True)
class Issue:
    rule: str
    message: str
    severity: Severity


def _tag_issues(source_raw: str, translation: str, config: ParserConfig) -> list[Issue]:
    def error(message: str) -> Issue:
        return Issue(TAG_PRESERVATION, message, "error")

    try:
        want = keep_tags(source_raw, config)
    except ParseError as e:  # e.g. a skip block added to parser_config since the import
        return [error(reimport_message(e.reason))]
    try:
        got = keep_tags(translation, config, at_line_start=False)
    except ParseError as e:  # e.g. an unclosed `[` the translator typed
        return [error(f"Malformed tag: {e.reason}")]
    return [
        *(error(f"Missing tag {tag}") for tag in (want - got).elements()),
        *(error(f"Extra tag {tag}") for tag in (got - want).elements()),
        *(error(f"Unknown placeholder {p}") for p in stray_placeholders(translation)),
    ]


def run_qc(source_raw: str, translation: str | None, config: ParserConfig, ignored: list[str]) -> list[Issue]:
    if translation is None:
        return []
    issues: list[Issue] = []
    if TAG_PRESERVATION not in ignored:
        issues += _tag_issues(source_raw, translation, config)
    if EMPTY_TRANSLATION not in ignored and not translation.strip():
        issues.append(Issue(EMPTY_TRANSLATION, "Translation is empty", "error"))
    return issues


def qc_status(issues: list[Issue]) -> Literal["clean", "warning", "error"]:
    if any(i.severity == "error" for i in issues):
        return "error"
    return "warning" if issues else "clean"


def apply_qc(line: Line, config: ParserConfig) -> None:
    issues = run_qc(line.source_raw, line.translation, config, line.qc_ignored)
    line.qc_status = qc_status(issues)
    line.qc_issues = [asdict(i) for i in issues]  # reassigned, so MutableList tracks it
