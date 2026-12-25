"""AGENTS.md must stay small enough to be read whole at the start of every session."""

from pathlib import Path

AGENTS = Path(__file__).resolve().parents[2] / "AGENTS.md"
# Codex stops reading project instructions here (`project_doc_max_bytes`, 32 KiB by default).
MAX_BYTES = 32 * 1024


def test_agents_md_fits_in_what_codex_reads():
    size = len(AGENTS.read_bytes().replace(b"\r\n", b"\n"))
    assert size <= MAX_BYTES, (
        f"AGENTS.md is {size:,} bytes, over {MAX_BYTES:,}. Move status entries to docs/status-log.md "
        "and detail to docs/architecture.md or docs/known-limits.md."
    )
