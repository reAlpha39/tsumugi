"""Path boundaries for the API extraction agent's tools."""

import ntpath
import os
import re
from dataclasses import dataclass
from pathlib import Path


class PathRefused(ValueError):
    pass


@dataclass(frozen=True)
class Roots:
    work: Path
    dump: Path
    game: Path
    tools: Path
    user_tools: Path | None

    @property
    def readable(self) -> tuple[Path, ...]:
        return (self.work, self.dump, self.game, self.tools) + ((self.user_tools,) if self.user_tools else ())

    @property
    def writable(self) -> tuple[Path, ...]:
        return self.work, self.dump

    @property
    def downloads(self) -> Path:
        return self.work / 'downloads'


def _is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())


def resolve(roots: Roots, raw: str, *, write: bool = False) -> Path:
    drive, tail = ntpath.splitdrive(raw)
    if (drive and not tail.startswith(('\\', '/'))) or raw.startswith(('\\', '//')):
        raise PathRefused(f'Path refused: {raw}')
    if os.name == 'nt' and not drive and raw.startswith('/'):
        raise PathRefused(f'Path refused: {raw}')
    if os.name != 'nt':
        if drive:
            raise PathRefused(f'Path refused: {raw}')
        raw = raw.replace('\\', '/')
    path = Path(raw)
    if not path.is_absolute():
        path = roots.work / path
    # Inspect lexical components before resolving, including links followed by '..'.
    resolved = path.resolve(strict=False)
    for root in roots.writable if write else roots.readable:
        base = root.resolve(strict=False)
        lexical_root = root.absolute()
        if path.is_relative_to(lexical_root) and resolved.is_relative_to(base):
            current = lexical_root
            for part in path.relative_to(lexical_root).parts:
                current = current / part
                if _is_link(current):
                    raise PathRefused(f'Path refused: {raw}')
            return resolved
    raise PathRefused(f'Path refused: {raw}')


def runnable(roots: Roots, raw: str) -> tuple[Path, bool]:
    path = resolve(roots, raw)
    if path.is_file():
        if path.is_relative_to(roots.downloads.resolve(strict=False)):
            return path, True
        if any(path.is_relative_to(root.resolve(strict=False)) for root in (roots.tools, roots.user_tools) if root):
            return path, False
    raise PathRefused(f'Program refused: {raw}')


def check_args(roots: Roots, args: list[str]) -> None:
    for arg in args:
        candidate = arg
        # A slash switch has a single option name, not a path prefix.
        switch = re.match(r"^(?:-[^/\\=:]+|/[^/\\=:]+)[=:](.*)$", arg)
        if switch:
            candidate = switch.group(1)
            if arg.startswith('/') and not (Path(candidate).is_absolute() or ntpath.isabs(candidate)):
                raise PathRefused(f'Argument refused: {arg}')
        drive, _ = ntpath.splitdrive(candidate)
        if not (Path(candidate).is_absolute() or ntpath.isabs(candidate) or candidate.startswith('\\') or drive or '..' in candidate or candidate != arg):
            continue
        try:
            path = resolve(roots, candidate)
            if not path.is_file():  # an unpacker writes into a folder it is given, so an existing one counts as an output
                resolve(roots, candidate, write=True)
        except (PathRefused, OSError, ValueError) as exc:
            raise PathRefused(f'Argument refused: {arg}') from exc
