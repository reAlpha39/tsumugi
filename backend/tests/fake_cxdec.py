"""Fake Cxdec_Tools: FAKE_CXDEC_PLAN names a JSON file describing its output.

The plan has files (relative output paths to UTF-8 strings or byte-value lists),
lines (strings), sleep (seconds), exit_code, restored_files, unrestored_files,
summary (false to omit the final summary), dump (a plan that overrides the others for the
`dump` command), and hold_stdout (spawn a fake child that holds stdout open for this many seconds after the parent exits).
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main() -> int:
    plan = json.loads(Path(os.environ['FAKE_CXDEC_PLAN']).read_text(encoding='utf-8'))
    if plan.get('hold_stdout'):
        subprocess.Popen([sys.executable, __file__, '--hold', str(plan['hold_stdout'])])
    if sys.argv[1] == 'dump':
        plan = {**plan, **plan.get('dump', {})}
    out = Path(sys.argv[-1])
    for name, contents in plan.get('files', {}).items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents.encode('utf-8') if isinstance(contents, str) else bytes(contents))
    for line in plan.get('lines', []):
        print(line, flush=True)
    time.sleep(plan.get('sleep', 0))
    if plan.get('summary', True):
        restored = plan.get('restored_files', len(plan.get('files', {})))
        unrestored = plan.get('unrestored_files', 0)
        print(f'final summary game=Cxdec HxCrypt restored_files={restored} unrestored_files={unrestored}', flush=True)
    return plan.get('exit_code', 0)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--hold':
        time.sleep(float(sys.argv[2]))
    else:
        sys.exit(main())
