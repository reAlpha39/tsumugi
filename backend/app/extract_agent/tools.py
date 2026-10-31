"""File and public web tools for the extraction agent."""

import codecs
import fnmatch
import hashlib
import os
import heapq
import sqlite3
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
PAGE_MAX_BYTES = 10 * 1024 * 1024


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    roots: Roots
    downloads: dict[str, dict]
    log: Callable[[str, str, dict | None], None]
    fetch_transport: httpx.BaseTransport | None = None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _path(ctx, raw, write=False):
    return resolve(ctx.roots, str(raw), write=write)


def _downloads_path(ctx, raw, write=False):
    path = _path(ctx, raw, write)
    if not path.is_relative_to(ctx.roots.downloads.resolve()):
        raise ToolError('Path must be under downloads')
    return path


def _copy(ctx, src, dest):
    src = _path(ctx, src)
    dest = _path(ctx, dest, True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def list_dir(ctx, args):
    count = 0
    def entries():
        nonlocal count
        with os.scandir(_path(ctx, args['path'])) as scan:
            for entry in scan:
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
            chunk = f.read(min(left, 8192))
            if not chunk:
                return {'text': ''}
            left -= len(chunk)
        return {'text': f.read(min(length, 20000))}


def file_info(ctx, args):
    path = _path(ctx, args['path'])
    stat = path.stat()
    return {'size': stat.st_size, 'mtime': stat.st_mtime, 'sha256': sha256_file(path)}


def copy_file(ctx, args):
    _copy(ctx, args['src'], args['dest'])
    return {'copied': True}


def _glob_files(root, pattern):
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
            db.executemany('INSERT OR IGNORE INTO matches VALUES (?)', ((str(p),) for p in _glob_files(source, args['pattern'])))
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


def fetch_url(ctx, args):
    url, body, content_type = fetch(args['url'], max_bytes=PAGE_MAX_BYTES, transport=ctx.fetch_transport)
    return {'url': url, 'text': page_text(body, content_type)[:20000]}


def download(ctx, args):
    path = _downloads_path(ctx, ctx.roots.downloads / args['name'], True)
    url, body, _ = fetch(args['url'], max_bytes=DOWNLOAD_MAX_BYTES, transport=ctx.fetch_transport)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    digest = sha256_file(path)
    name = str(path.relative_to(ctx.roots.downloads.resolve()))
    ctx.downloads[name] = {'url': url, 'sha256': digest}
    ctx.log('download', f'Downloaded {name} from {url} (SHA-256: {digest})', {'url': url, 'name': name, 'sha256': digest})
    return {'name': name, 'url': url, 'sha256': digest}


def unzip(ctx, args):
    source = _downloads_path(ctx, args['path'])
    dest = _downloads_path(ctx, args['dest'], True)
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        for member in members:
            target = _path(ctx, dest / member.filename, True)
            if not target.is_relative_to(dest):
                raise ToolError('Zip entry escapes destination')
        for member in members:
            target = _path(ctx, dest / member.filename, True)
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, target.open('wb') as out:
                    shutil.copyfileobj(src, out)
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
