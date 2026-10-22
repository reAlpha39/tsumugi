"""Tells start.bat whether frontend/dist needs a rebuild: `python frontend_stale.py <frontend dir>` exits 1 when stale."""
import sys
from pathlib import Path


def _newest_source_mtime(frontend: Path) -> float:
    sources = [p for p in (frontend / "src").rglob("*") if p.is_file()]
    sources += [p for p in (frontend / "index.html", frontend / "package.json", frontend / "package-lock.json") if p.is_file()]
    return max((p.stat().st_mtime for p in sources), default=0.0)


def is_stale(frontend: Path) -> bool:
    index = frontend / "dist" / "index.html"
    return not index.is_file() or index.stat().st_mtime < _newest_source_mtime(frontend)


if __name__ == "__main__":
    sys.exit(1 if is_stale(Path(sys.argv[1])) else 0)
