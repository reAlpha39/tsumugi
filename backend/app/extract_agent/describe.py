"""The API extract agent's tool calls and results as log rows that read like agy's (`app/agy_stream.py`): one short
line, with the long part folded into `detail`. The model still gets the full JSON result; only the log changes."""

import re
import subprocess
from pathlib import PureWindowsPath

DETAIL_MAX = 4000
HEX_SHOWN = 16  # bytes of a binary read shown in the row itself
_COLOUR = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def describe_turn(seconds: float, tokens_in: int | None, tokens_out: int | None) -> str:
    return f"Agent turn, {seconds:.1f} s: {tokens_in or 0} tokens in, {tokens_out or 0} out"


def describe_call(name: str, args: dict | None) -> tuple[str, dict | None]:
    if not isinstance(args, dict):
        return f"{name}: (invalid arguments)", None
    if name == "run":
        return _run_call(args)
    if name == "write_file":
        text = str(args.get("text", ""))
        return f"write_file: {args.get('path')} ({len(text)} characters)", _detail(text)
    if name == "read_file" and ("offset" in args or "length" in args):
        return f"read_file: {args.get('path')} (from byte {args.get('offset', 0)}, {args.get('length')} bytes)", None
    if name == "copy_file":
        return f"copy_file: {args.get('src')} to {args.get('dest')}", None
    if name == "copy_files":
        return f"copy_files: {args.get('src_dir')}\\{args.get('pattern')} to {args.get('dest_dir')}", None
    if name == "download":
        return f"download: {args.get('url')} as {args.get('name')}", None
    if name == "unzip":
        return f"unzip: {args.get('path')} to {args.get('dest')}", None
    arg = args.get("path") or args.get("url")
    if arg is None:
        arg = ", ".join(f"{key}={value}" for key, value in args.items())
    return f"{name}: {arg}", None


def describe_result(name: str, result: dict, seconds: float) -> tuple[str, dict | None]:
    if "error" in result:
        return f"{name} failed: {result['error']}", None
    if name == "run":
        return _run_result(result, seconds)
    head = f"{name} done in {seconds:.1f} s"
    if "entries" in result:
        return _entries(head, result)
    if "hex" in result:
        return _hex(head, result["hex"])
    if "text" in result and "url" in result:
        text = result["text"]
        return f"{head}: {len(text)} characters from {result['url']}", _detail(text)
    if "text" in result:
        return _first_line(head, result["text"])
    if "names" in result:
        return f"{head}: {result['count']} files copied", _detail("\n".join(result["names"]))
    return f"{head}: {_summary(name, result)}", None


def _run_call(args: dict) -> tuple[str, dict | None]:
    program = str(args.get("program", ""))
    line = subprocess.list2cmdline([PureWindowsPath(program).name, *map(str, args.get("args") or [])])
    reason = f" ({args['reason']})" if args.get("reason") else ""
    return f"run: {line}{reason}", {"detail": program}


def _run_result(result: dict, seconds: float) -> tuple[str, dict | None]:
    if result.get("timed_out"):
        head = f"run timed out after {seconds:.1f} s"
    elif result.get("stopped"):
        head = f"run stopped after {seconds:.1f} s"
    else:
        head = f"run done in {seconds:.1f} s, exit {result.get('exit_code')}"
    return _first_line(head, _COLOUR.sub("", str(result.get("output", ""))))


def _entries(head: str, result: dict) -> tuple[str, dict | None]:
    rows = [f"{e['name']}\\" if e.get("type") == "directory" else f"{e['name']}  {e.get('size', 0):,} bytes"
            for e in result["entries"]]
    if result.get("remaining"):
        rows.append(f"... and {result['remaining']} more")
    return f"{head}: {len(result['entries']) + result.get('remaining', 0)} entries", _detail("\n".join(rows))


def _hex(head: str, hex_text: str) -> tuple[str, dict | None]:
    words = [hex_text[i:i + 8] for i in range(0, len(hex_text), 8)]
    shown = " ".join(words[:HEX_SHOWN // 4])
    message = f"{head}: {len(hex_text) // 2} bytes: {shown}"
    return message, (_detail(" ".join(words)) if len(words) > HEX_SHOWN // 4 else None)


def _summary(name: str, result: dict) -> str:
    if name == "copy_file":
        return "copied"
    if name == "download":
        return f"{result.get('name')}, sha256 {result.get('sha256')}"
    if name == "unzip":
        return f"{result.get('count')} files unpacked"
    if name == "write_file":
        return f"{result.get('written')} characters written"
    if name == "file_info":
        return f"{result.get('size', 0):,} bytes, sha256 {result.get('sha256')}"
    return ", ".join(f"{key} {value}" for key, value in result.items())


def _first_line(head: str, text: str) -> tuple[str, dict | None]:
    lines = [row.strip() for row in text.strip().splitlines()]
    first = next((row for row in lines if row), "")
    body = "\n".join(lines).strip()
    return (f"{head}: {first}" if first else head), (_detail(body) if body != first else None)


def _detail(text: str) -> dict | None:
    return {"detail": text[:DETAIL_MAX]} if text else None
