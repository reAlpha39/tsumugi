"""Fake msg-tool: FAKE_MSG_TOOL_PLAN names a JSON file mapping an archive file name to
{"entries": {name: str | byte list}, "errors": n, "lines": [...], "sleep": seconds, "no_summary": true, "exit": code}.

`fake_msg_tool.py unpack [flags] <archive> <folder>` writes the entries under <folder> without its last extension, prints
`lines`, one line per error, then the summary, and exits 0 even after errors, like the real tool. An archive that is not in
the plan gives one error and no file. `argv_file` in the plan receives one JSON line of arguments per call.
"""
import json
import os
import re
import sys
import time
from pathlib import Path


def main() -> int:
    plan = json.loads(Path(os.environ['FAKE_MSG_TOOL_PLAN']).read_text(encoding='utf-8'))
    if 'argv_file' in plan:
        with Path(plan['argv_file']).open('a', encoding='utf-8') as f:
            f.write(json.dumps(sys.argv[1:]) + '\n')
    archive, out = sys.argv[-2:]
    entry = plan.get(re.split(r'[\\/]', archive)[-1], {'errors': 1})
    folder = Path(out).with_suffix('')
    entries = entry.get('entries', {})
    for name, contents in entries.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents.encode('utf-8') if isinstance(contents, str) else bytes(contents))
    for line in entry.get('lines', []):
        print(line, flush=True)
    for n in range(entry.get('errors', 0)):
        print(f'Error opening file {n}: made up', file=sys.stderr, flush=True)
    time.sleep(entry.get('sleep', 0))
    if not entry.get('no_summary'):
        print(f"OK: {len(entries) + 1}, Ignored: 0, Error: {entry.get('errors', 0)}, Warning: 0", file=sys.stderr, flush=True)
    return entry.get('exit', 0)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
