"""File and public web tools for the extraction agent."""

import codecs
import fnmatch
import hashlib
import os
import heapq
import sqlite3
import queue
import threading
import tempfile
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from .net import FetchRefused, fetch, page_text
from .paths import PathRefused, Roots, resolve

DOWNLOAD_MAX_BYTES = 500 * 1024 * 1024
ZIP_MAX_BYTES = 500 * 1024 * 1024
ZIP_MAX_ENTRIES = 20000
PAGE_MAX_BYTES = 10 * 1024 * 1024


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    roots: Roots
    downloads: dict[str, dict]
    log: Callable[[str, str, dict | None], None]
    fetch_transport: httpx.BaseTransport | None = None
    should_stop: Callable[[], bool] = lambda: False

    def check(self):
        if self.should_stop():
            raise ToolError("Extract stopped or deadline exceeded")


def sha256_file(path: Path, check=lambda: None) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            check()
            digest.update(chunk)
    return digest.hexdigest()


def _path(ctx, raw, write=False):
    return resolve(ctx.roots, str(raw), write=write)


def _downloads_path(ctx, raw, write=False):
    path = _path(ctx, raw, write)
    if not path.is_relative_to(ctx.roots.downloads.resolve()):
        raise ToolError('Path must be under downloads')
    return path


def _write_chunks(ctx, dest, chunks, *, hash_file=False):
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
            temp = Path(out.name)
            for chunk in chunks:
                ctx.check()
                out.write(chunk)
        digest = sha256_file(temp, ctx.check) if hash_file else None
        ctx.check()
        os.replace(temp, dest)
        return digest
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _copy(ctx, src, dest):
    src = _path(ctx, src)
    dest = _path(ctx, dest, True)
    with src.open('rb') as source:
        _write_chunks(ctx, dest, iter(lambda: source.read(1024 * 1024), b''))


def list_dir(ctx, args):
    count = 0
    def entries():
        nonlocal count
        with os.scandir(_path(ctx, args['path'])) as scan:
            for entry in scan:
                ctx.check()
                count += 1
                yield Path(entry.path)
    first = heapq.nsmallest(500, entries(), key=lambda p: p.name)
    result = []
    for entry in first:
        entry = _path(ctx, entry)
        result.append({'name': entry.name, 'size': entry.stat().st_size, 'type': 'directory' if entry.is_dir() else 'file'})
    return {'entries': result, 'remaining': max(0, count - 500)}


def read_file(ctx, args):
    path = _path(ctx, args['path'])
    offset = max(0, int(args.get('offset', 0)))
    length = max(0, int(args.get('length', 20000)))
    binary = False
    decoder = codecs.getincrementaldecoder('utf-8')()
    try:
        with path.open('rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                ctx.check()
                if b'\x00' in chunk:
                    binary = True
                    break
                decoder.decode(chunk)
            if not binary:
                decoder.decode(b'', final=True)
    except UnicodeDecodeError:
        binary = True
    if binary:
        with path.open('rb') as f:
            f.seek(offset)
            return {'hex': f.read(min(length, 4096)).hex()}
    with path.open('r', encoding='utf-8', newline='') as f:
        left = offset
        while left:
            ctx.check()
            chunk = f.read(min(left, 8192))
            if not chunk:
                return {'text': ''}
            left -= len(chunk)
        return {'text': f.read(min(length, 20000))}


def file_info(ctx, args):
    path = _path(ctx, args['path'])
    stat = path.stat()
    return {'size': stat.st_size, 'mtime': stat.st_mtime, 'sha256': sha256_file(path, ctx.check)}


def copy_file(ctx, args):
    _copy(ctx, args['src'], args['dest'])
    return {'copied': True}


def _glob_files(root, pattern, check=lambda: None):
    parts = Path(pattern).parts
    if not parts or Path(pattern).is_absolute() or '..' in parts:
        raise ToolError('Invalid glob pattern')

    def walk(directory, index):
        if index == len(parts):
            yield directory
            return
        part = parts[index]
        if part == '**':
            yield from walk(directory, index + 1)
        with os.scandir(directory) as scan:
            for entry in scan:
                check()
                path = Path(entry.path)
                if part == '**':
                    if entry.is_dir(follow_symlinks=False):
                        yield from walk(path, index)
                elif fnmatch.fnmatch(entry.name, part):
                    if index == len(parts) - 1:
                        yield path
                    elif entry.is_dir(follow_symlinks=False):
                        yield from walk(path, index + 1)
    yield from walk(root, 0)


def copy_files(ctx, args):
    source = _path(ctx, args['src_dir'])
    dest = _path(ctx, args['dest_dir'], True)
    names = []
    count = 0
    # SQLite sorts on disk, keeping large matching trees out of process memory.
    with tempfile.TemporaryDirectory() as temp:
        with sqlite3.connect(str(Path(temp) / 'matches.db')) as db:
            db.execute('CREATE TABLE matches (path TEXT PRIMARY KEY)')
            db.executemany('INSERT OR IGNORE INTO matches VALUES (?)', ((str(p),) for p in _glob_files(source, args['pattern'], ctx.check)))
            for (raw,) in db.execute('SELECT path FROM matches ORDER BY path COLLATE BINARY'):
                path = _path(ctx, raw)
                if path.is_file():
                    relative = Path(path.name) if args.get('flat', False) else path.relative_to(source)
                    _copy(ctx, path, dest / relative)
                    count += 1
                    if len(names) < 50:
                        names.append(str(relative))
    return {'count': count, 'names': names}


def write_file(ctx, args):
    text = args['text']
    if len(text) > 200000:
        raise ToolError('Text exceeds 200000 characters')
    path = _path(ctx, args['path'], True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return {'written': len(text)}


def _fetch(ctx, url, max_bytes):
    # DNS and socket calls can block; the worker has no access to output files.
    answers = queue.Queue(maxsize=1)
    check = ctx.check
    def worker():
        try:
            answers.put((fetch(url, max_bytes=max_bytes, transport=ctx.fetch_transport, check=check), None))
        except Exception as exc:
            answers.put((None, exc))
    threading.Thread(target=worker, daemon=True).start()
    while True:
        ctx.check()
        try:
            result, error = answers.get(timeout=.1)
            if error:
                raise error
            return result
        except queue.Empty:
            pass


def fetch_url(ctx, args):
    url, body, content_type = _fetch(ctx, args['url'], PAGE_MAX_BYTES)
    return {'url': url, 'text': page_text(body, content_type)[:20000]}


def download(ctx, args):
    path = _downloads_path(ctx, ctx.roots.downloads / args['name'], True)
    url, body, _ = _fetch(ctx, args['url'], DOWNLOAD_MAX_BYTES)
    ctx.check()
    name = str(path.relative_to(ctx.roots.downloads.resolve()))
    digest = _write_chunks(ctx, path, (body[i:i + 1024 * 1024] for i in range(0, len(body), 1024 * 1024)), hash_file=True)
    ctx.downloads[name] = {'url': url, 'sha256': digest}
    ctx.log('download', f'Downloaded {name} from {url} (SHA-256: {digest})', {'url': url, 'name': name, 'sha256': digest})
    return {'name': name, 'url': url, 'sha256': digest}


def unzip(ctx, args):
    source = _downloads_path(ctx, args['path'])
    dest = _downloads_path(ctx, args['dest'], True)
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        if len(members) > ZIP_MAX_ENTRIES or sum(m.file_size for m in members) > ZIP_MAX_BYTES:
            raise ToolError("Zip exceeds extraction limits")
        for member in members:
            ctx.check()
            if Path(member.filename).is_absolute() or ".." in Path(member.filename).parts:
                raise ToolError("Zip entry escapes destination")
            target = _path(ctx, dest / member.filename, True)
            if not target.is_relative_to(dest):
                raise ToolError('Zip entry escapes destination')
        # Stage the archive so a limit refusal never leaves partial output behind.
        with tempfile.TemporaryDirectory(dir=ctx.roots.downloads) as temp:
            staging = Path(temp)
            total = 0
            for member in members:
                ctx.check()
                target = staging / member.filename
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as src, target.open('wb') as out:
                        while chunk := src.read(65536):
                            ctx.check()
                            total += len(chunk)
                            if total > ZIP_MAX_BYTES:
                                raise ToolError("Zip exceeds extraction limits")
                            out.write(chunk)
            for member in members:
                ctx.check()
                target = _path(ctx, dest / member.filename, True)
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    _copy(ctx, staging / member.filename, target)
    return {'count': len(members)}


def _wrapped(fn):
    def call(ctx, args):
        try:
            return fn(ctx, args)
        except (PathRefused, FetchRefused, OSError, ValueError, KeyError, zipfile.BadZipFile, httpx.HTTPError) as exc:
            raise ToolError(str(exc)) from exc
    return call


FILE_TOOLS = {fn.__name__: _wrapped(fn) for fn in (list_dir, read_file, file_info, copy_file, copy_files, write_file, fetch_url, download, unzip)}


def _schema(name, description, properties, required):
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {'type': 'object', 'properties': {key: {'type': kind} for key, kind in properties.items()}, 'required': required}}}


TOOL_SCHEMAS = [
    _schema('list_dir', 'List a directory.', {'path': 'string'}, ['path']),
    _schema('read_file', 'Read text or binary file.', {'path': 'string', 'offset': 'integer', 'length': 'integer'}, ['path']),
    _schema('file_info', 'Get file size, modification time and SHA-256.', {'path': 'string'}, ['path']),
    _schema('copy_file', 'Copy a file.', {'src': 'string', 'dest': 'string'}, ['src', 'dest']),
    _schema('copy_files', 'Copy files matching a glob.', {'src_dir': 'string', 'pattern': 'string', 'dest_dir': 'string', 'flat': 'boolean'}, ['src_dir', 'pattern', 'dest_dir']),
    _schema('write_file', 'Write text to a file.', {'path': 'string', 'text': 'string'}, ['path', 'text']),
    _schema('fetch_url', 'Fetch a public web page.', {'url': 'string'}, ['url']),
    _schema('download', 'Download a public URL.', {'url': 'string', 'name': 'string'}, ['url', 'name']),
    _schema('unzip', 'Unpack a zip under downloads.', {'path': 'string', 'dest': 'string'}, ['path', 'dest']),
    _schema('run', 'Run a program without a shell.', {'program': 'string', 'args': 'array', 'reason': 'string', 'cwd': 'string', 'timeout_s': 'integer'}, ['program', 'args', 'reason']),
]
TOOL_SCHEMAS[-1]['function']['parameters']['properties']['args']['items'] = {'type': 'string'}
