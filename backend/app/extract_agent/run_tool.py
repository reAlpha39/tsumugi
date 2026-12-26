"""Validate and run extraction programs without a shell."""

import math
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app import cxdec_process
from app.core import proc as procs
from .launch_lock import launch_lock
from .paths import PathRefused, check_args, resolve, runnable
from .tools import ToolContext, ToolError, sha256_file

RUN_TIMEOUT_S = 600
OUTPUT_TAIL = 20_000
POLL_S = 0.1


@dataclass(frozen=True)
class Prepared:
    command: list[str]
    cwd: Path
    timeout_s: float
    program: Path
    sha256: str | None
    asks: bool
    source_url: str | None
    reason: str


def _check_msg_tool(ctx: ToolContext, arguments: list[str]) -> None:
    """`pack` could write over a game file. `unpack` writes beside the archive when it is given no output, and drops the
    last extension of the one it is given, so an output that is an existing file is a folder beside that file."""
    if arguments[:1] != ['unpack']:
        raise ToolError('msg_tool.exe may only unpack')
    if arguments == ['unpack', '--help']:
        return
    try:
        if len(arguments) < 3 or any(a.startswith('-') for a in arguments[-2:]):
            raise PathRefused('The archive and the output folder must come last')
        resolve(ctx.roots, arguments[-1], write=True)
    except PathRefused as exc:
        raise ToolError(f'msg_tool.exe unpack needs an output folder under the working folder as its last argument: {exc}') from exc


def prepare_run(ctx: ToolContext, args: dict) -> Prepared:
    try:
        program = args['program']
        arguments = args['args']
        reason = args['reason']
        if not isinstance(program, str) or not isinstance(arguments, list) or any(not isinstance(a, str) for a in arguments):
            raise ToolError('Program and arguments must be strings')
        if not isinstance(reason, str) or not reason.strip():
            raise ToolError('A reason is required')
        timeout = args.get('timeout_s', RUN_TIMEOUT_S)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 1 <= timeout <= RUN_TIMEOUT_S:
            raise ToolError('Timeout must be between 1 and 600 seconds')
        path, asks = runnable(ctx.roots, program)
        if path.suffix.lower() in {'.bat', '.cmd'}:
            raise ToolError('Windows batch files cannot be run without a shell')
        if path.name.lower() == 'msg_tool.exe':
            _check_msg_tool(ctx, arguments)
        check_args(ctx.roots, arguments)
        raw_cwd = args.get('cwd', str(ctx.roots.work))
        if not isinstance(raw_cwd, str):
            raise ToolError('Invalid working directory')
        cwd = resolve(ctx.roots, raw_cwd)
        if not cwd.is_relative_to(ctx.roots.work.resolve()) or not cwd.is_dir():
            raise ToolError('Working directory must be under agent-extract')
        name = str(path.relative_to(ctx.roots.downloads.resolve())) if asks else None
        source = ctx.downloads.get(name, {}).get('url') if asks else None
        return Prepared([str(path), *arguments], cwd, float(timeout), path, sha256_file(path, ctx.check) if asks else None, asks, source, reason.strip())
    except (KeyError, PathRefused, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


def execute_run(prepared: Prepared, should_stop: Callable[[], bool], deadline: float) -> dict:
    output = ''
    end = min(deadline, time.monotonic() + prepared.timeout_s)
    stopped = timed_out = False
    with ExitStack() as stack:
        with launch_lock:
            if should_stop():
                return {'exit_code': None, 'output': '', 'timed_out': False, 'stopped': True}
            if time.monotonic() >= end:
                return {'exit_code': None, 'output': '', 'timed_out': True, 'stopped': False}
            proc, job = stack.enter_context(cxdec_process.launched(prepared.command, cwd=prepared.cwd))
        def read():
            nonlocal output
            while chunk := proc.stdout.read(4096):
                output = (output + chunk)[-OUTPUT_TAIL:]

        with procs.tracked(proc):
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            try:
                while proc.poll() is None or reader.is_alive():
                    stopped = should_stop()
                    timed_out = not stopped and time.monotonic() >= end
                    if stopped or timed_out:
                        cxdec_process.kill(proc, job)
                        break
                    time.sleep(min(POLL_S, max(0, end - time.monotonic())))
                proc.wait(timeout=10)
                reader.join(timeout=10)
                if reader.is_alive():
                    raise RuntimeError('Process output remains open after stopping')
            except BaseException:
                cxdec_process.kill(proc, job)
                proc.wait(timeout=10)
                raise
    return {'exit_code': proc.returncode, 'output': output, 'timed_out': timed_out, 'stopped': stopped}
