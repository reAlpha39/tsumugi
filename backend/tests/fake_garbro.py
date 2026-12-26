"""Fake GARbro console: FAKE_GARBRO_PLAN names a JSON file mapping an archive file name to "unknown"
or {"entries": {name: str | byte list | {"symlink": target} | {"missing": true}}, "sleep": seconds, "extract_exit": code,
"extract_error": a line printed after the last entry}.

`fake_garbro.py <archive>` lists entries; `fake_garbro.py <archive> <name>...` writes each
requested entry under the current directory. An unknown archive prints
`<path>: unknown format` on stderr and exits 0, like the real tool.
"""
import json
import os
import re
import sys
import time
from pathlib import Path


def main() -> int:
    plan = json.loads(Path(os.environ['FAKE_GARBRO_PLAN']).read_text(encoding='utf-8'))
    archive, names = sys.argv[1], sys.argv[2:]
    entry = plan.get(re.split(r'[\\/]', archive)[-1], 'unknown')
    if entry == 'unknown':
        print(f'{archive}: unknown format', file=sys.stderr, flush=True)
        return 0
    entries = entry['entries']
    if not names:
        for offset, (name, contents) in enumerate(entries.items()):
            size = len(contents.encode('utf-8')) if isinstance(contents, str) else len(contents)
            print(f'{size:>9} [{offset:08X}] {name}', flush=True)
    for name in names:
        contents = entries[name]
        if isinstance(contents, dict) and contents.get('missing'):
            continue  # listed, exit 0, but no file written
        path = Path(*re.split(r"[\\/]", name))  # GARbro writes a `\` entry name as subfolders, on every OS
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contents, dict):
            path.symlink_to(contents['symlink'], target_is_directory=Path(contents['symlink']).is_dir())
        else:
            path.write_bytes(contents.encode('utf-8') if isinstance(contents, str) else bytes(contents))
        print(f'Extracting {name} ...', flush=True)
    if names and 'extract_error' in entry:
        print(entry['extract_error'], file=sys.stderr, flush=True)
    time.sleep(entry.get('sleep', 0))
    return entry.get('extract_exit', 0) if names else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
