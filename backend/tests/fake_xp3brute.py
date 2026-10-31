"""Fake xp3-brute unpack, controlled by FAKE_XP3BRUTE_PLAN."""
import json
import os
import sys
import time
from pathlib import Path

plan = json.loads(Path(os.environ['FAKE_XP3BRUTE_PLAN']).read_text())
archive, out = Path(sys.argv[2]), Path(sys.argv[3])
entry = plan.get(archive.name, {})
if 'argv_file' in plan:
    Path(plan['argv_file']).write_text(json.dumps(sys.argv[1:]))
for name, contents in entry.get('entries', {}).items():
    path = out / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding='utf-8')
time.sleep(entry.get('sleep', 0))
total = len(entry.get('entries', {}))
solved = entry.get('solved', total)
print(f'summary total={total} solved={solved} unresolved={total-solved} ignored=0 reconstruct_failed=0', flush=True)
sys.exit(entry.get('exit', 0))
