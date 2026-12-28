"""Which scripts of a BGI game lead to which. The game keeps its story in scripts without text (`root_common`), which play
a scene, wait for it to come back and play the next. The extraction puts them in `dump/flow`."""

from collections import defaultdict
from pathlib import Path

from app.engines.bgi.script import END_OPS, PUSH_STRING, ScriptError, code_start, read_ops, text_at
from app.story_flow import Flow, played

FLOW_DIR = "flow"
_PUSH_CODE, _JUMP, _JUMP_IF = 0x01, 0x18, 0x19
_PLAY, _LEAVE = 0xF0, 0xD0  # both run the script named last; only the first comes back


def read_flow(folder: Path, scripts: dict[int, str]) -> dict[int, list[int]]:
    """The scripts each script leads to, for scripts given as {id: path}, without the scenes picked on a map. Nothing
    for a project whose scripts were extracted before the flow scripts were kept."""
    by_name = {Path(path).stem.lower(): script for script, path in scripts.items()}
    flows = {}
    for path in sorted(folder.glob("*.bgi")):
        try:
            flows[path.stem.lower()] = _flow(path.read_bytes())
        except (OSError, ScriptError):
            continue
    # The rest are helpers, such as a fade between two scenes.
    roots = [name for name, flow in flows.items() if any(other in by_name for step in flow.plays.values() for other in step)]
    links: dict[int, dict[int, None]] = defaultdict(dict)
    pairs = {}
    for name in roots:
        then, plays, chooses = flows[name]
        story = {step: names for step, names in plays.items() if names[0] in by_name or names[0] in roots}
        pairs[name] = list(played(Flow(then, story, chooses), [0]))
    opening = {name: [other for one, other in pairs[name] if one is None] for name in roots}
    for name in roots:
        for one, other in pairs[name]:
            for script in opening.get(other, [other]):
                if one in by_name and script in by_name and one != script:
                    links[by_name[one]][by_name[script]] = None
    return {script: list(others) for script, others in links.items()}


def _flow(data: bytes) -> Flow[str]:
    start = code_start(data)
    ops = list(read_ops(data, start))
    step_at = {offset: step for step, (offset, _) in enumerate(ops)}
    then: list[list[int]] = []
    plays: dict[int, list[str]] = {}
    name, address = "", -1
    for step, (_, op) in enumerate(ops):
        next_ = [step + 1]
        if op.code == PUSH_STRING:
            name = text_at(data, start, op.operands[0]).raw.decode("cp932", "replace").lower()
        elif op.code == _PUSH_CODE:
            address = op.operands[0][1]
        elif op.code in (_JUMP, _JUMP_IF):
            target = [step_at[address]] if address in step_at else []
            next_ = target if op.code == _JUMP else [*next_, *target]
        elif op.code in (_PLAY, _LEAVE):
            plays[step] = [name]
            next_ = next_ if op.code == _PLAY else []
        elif op.code in END_OPS:
            next_ = []
        then.append(next_)
    return Flow(then, plays, ())
