import hashlib
import zipfile
import httpx
import pytest
from app.extract_agent.paths import Roots
from app.extract_agent.tools import FILE_TOOLS, ToolContext, ToolError

@pytest.fixture
def ctx(tmp_path):
    roots = Roots(*(tmp_path / n for n in ('work', 'dump', 'game', 'tools')), None)
    for p in roots.readable: p.mkdir()
    return ToolContext(roots, {}, lambda *args: None)

def call(ctx, tool, **args): return FILE_TOOLS[tool](ctx, args)

def test_list_dir_caps_at_500_and_counts_the_rest(ctx):
    for i in range(503): (ctx.roots.work / str(i)).touch()
    result = call(ctx, 'list_dir', path='.')
    assert len(result['entries']) == 500 and result['remaining'] == 3

def test_read_file_text_is_capped_at_20000(ctx):
    (ctx.roots.work / 'a').write_text('a' * 21000)
    assert len(call(ctx, 'read_file', path='a')['text']) == 20000

def test_read_file_binary_returns_hex_of_at_most_4096_bytes(ctx):
    (ctx.roots.work / 'a').write_bytes(b'\x00' * 5000)
    assert len(call(ctx, 'read_file', path='a')['hex']) == 8192

def test_file_info_gives_size_and_sha256(ctx):
    (ctx.roots.work / 'a').write_bytes(b'hello')
    result = call(ctx, 'file_info', path='a')
    assert result['size'] == 5 and result['sha256'] == hashlib.sha256(b'hello').hexdigest()

def test_copy_file_into_the_game_folder_is_refused(ctx):
    (ctx.roots.work / 'a').touch()
    with pytest.raises(ToolError): call(ctx, 'copy_file', src='a', dest=str(ctx.roots.game / 'a'))

def test_copy_files_flat_copies_a_glob_in_one_call_and_later_name_wins(ctx):
    for name in ('a', 'b'):
        d = ctx.roots.work / name
        d.mkdir()
        (d / 'scene.scn').write_text(name)
    result = call(ctx, 'copy_files', src_dir='.', pattern='**/*.scn', dest_dir=str(ctx.roots.dump), flat=True)
    assert result['count'] == 2 and len(result['names']) <= 50
    assert (ctx.roots.dump / 'scene.scn').read_text() == 'b'

def test_write_file_over_200000_characters_is_refused(ctx):
    with pytest.raises(ToolError): call(ctx, 'write_file', path='a', text='x' * 200001)

def test_download_saves_logs_url_and_sha256_and_records_it(ctx):
    events = []
    ctx.log = lambda *args: events.append(args)
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'hello')))
    url = 'https://8.8.8.8/a'
    result = call(ctx, 'download', url=url, name='a')
    digest = hashlib.sha256(b'hello').hexdigest()
    assert (ctx.roots.downloads / 'a').read_bytes() == b'hello'
    assert ctx.downloads['a'] == {'url': url, 'sha256': digest}
    assert result['sha256'] == digest and url in str(events) and digest in str(events)

def test_download_over_500_mb_is_refused(ctx, monkeypatch):
    monkeypatch.setattr('app.extract_agent.tools.DOWNLOAD_MAX_BYTES', 4)
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'hello')))
    with pytest.raises(ToolError): call(ctx, 'download', url='https://8.8.8.8/a', name='a')

def test_unzip_refuses_an_entry_that_escapes_and_a_destination_outside_downloads(ctx):
    ctx.roots.downloads.mkdir()
    with zipfile.ZipFile(ctx.roots.downloads / 'a.zip', 'w') as z: z.writestr('../escape', 'bad')
    with pytest.raises(ToolError): call(ctx, 'unzip', path='downloads/a.zip', dest='downloads/out')
    with pytest.raises(ToolError): call(ctx, 'unzip', path='downloads/a.zip', dest='outside')

def test_fetch_url_returns_page_text_capped(ctx):
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'<p>' + b'x' * 21000 + b'</p>'), headers={'content-type': 'text/html'}))
    assert call(ctx, 'fetch_url', url='https://8.8.8.8/a')['text'] == 'x' * 20000


def test_read_file_does_not_read_entire_large_file(ctx, monkeypatch):
    path = ctx.roots.work / 'large'
    path.write_text('あ' * 100000, encoding='utf-8')
    monkeypatch.setattr(type(path), 'read_bytes', lambda self: pytest.fail('unbounded read'))
    assert call(ctx, 'read_file', path='large', offset=50000, length=3)['text'] == 'あああ'


def test_list_dir_and_copy_files_keep_sorted_results(ctx):
    for name in ('z.scn', 'a.scn', 'm.scn'):
        (ctx.roots.work / name).write_text(name)
    assert [entry['name'] for entry in call(ctx, 'list_dir', path='.')['entries']] == ['a.scn', 'm.scn', 'z.scn']
    assert call(ctx, 'copy_files', src_dir='.', pattern='*.scn', dest_dir=str(ctx.roots.dump))['names'] == ['a.scn', 'm.scn', 'z.scn']


def test_read_file_detects_binary_after_text_limit(ctx):
    (ctx.roots.work / 'mixed').write_bytes(b'a' * 20000 + b'\0')
    assert call(ctx, 'read_file', path='mixed')['hex'] == (b'a' * 4096).hex()


def test_directory_tools_do_not_use_eager_path_iteration(ctx, monkeypatch):
    (ctx.roots.work / 'a.scn').write_text('a')
    def refused(*args, **kwargs):
        pytest.fail('eager pathlib iteration')
    monkeypatch.setattr(type(ctx.roots.work), 'iterdir', refused)
    monkeypatch.setattr(type(ctx.roots.work), 'glob', refused)
    assert call(ctx, 'list_dir', path='.')['entries'][0]['name'] == 'a.scn'
    assert call(ctx, 'copy_files', src_dir='.', pattern='**/*.scn', dest_dir=str(ctx.roots.dump))['count'] == 1


def test_unzip_refuses_expanded_size_and_entry_count_without_partial_output(ctx, monkeypatch):
    ctx.roots.downloads.mkdir()
    with zipfile.ZipFile(ctx.roots.downloads / 'a.zip', 'w') as z:
        z.writestr('one', '1234')
        z.writestr('two', '5678')
    monkeypatch.setattr('app.extract_agent.tools.ZIP_MAX_BYTES', 7, raising=False)
    with pytest.raises(ToolError):
        call(ctx, 'unzip', path='downloads/a.zip', dest='downloads/out')
    assert not (ctx.roots.downloads / 'out').exists()
    monkeypatch.setattr('app.extract_agent.tools.ZIP_MAX_BYTES', 100, raising=False)
    monkeypatch.setattr('app.extract_agent.tools.ZIP_MAX_ENTRIES', 1, raising=False)
    with pytest.raises(ToolError):
        call(ctx, 'unzip', path='downloads/a.zip', dest='downloads/out')


def test_download_stop_during_stream_does_not_write_or_log(ctx):
    class SlowStream(httpx.SyncByteStream):
        def __iter__(self):
            yield b'first'
            ctx.should_stop = lambda: True
            yield b'second'
    events = []
    ctx.log = lambda *args: events.append(args)
    ctx.should_stop = lambda: False
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=SlowStream()))
    with pytest.raises(ToolError):
        call(ctx, 'download', url='https://8.8.8.8/a', name='a')
    assert not (ctx.roots.downloads / 'a').exists()
    assert not events and not ctx.downloads


def test_download_stop_while_network_is_blocked_returns_without_late_write(ctx):
    import threading
    started, release = threading.Event(), threading.Event()
    class BlockedStream(httpx.SyncByteStream):
        def __iter__(self):
            started.set()
            release.wait(5)
            yield b'late'
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=BlockedStream()))
    stopped = threading.Event()
    ctx.should_stop = stopped.is_set
    errors = []
    def run():
        try:
            call(ctx, 'download', url='https://8.8.8.8/a', name='a')
        except ToolError as exc:
            errors.append(exc)
    thread = threading.Thread(target=run)
    thread.start()
    assert started.wait(2)
    stopped.set()
    thread.join(2)
    assert not thread.is_alive() and errors
    release.set()
    assert not (ctx.roots.downloads / 'a').exists()


def test_cancelled_copy_preserves_existing_destination(ctx):
    (ctx.roots.work / 'src').write_bytes(b'x' * (2 * 1024 * 1024))
    (ctx.roots.work / 'dest').write_bytes(b'original')
    checks = iter((False, True))
    ctx.should_stop = lambda: next(checks, True)
    with pytest.raises(ToolError):
        call(ctx, 'copy_file', src='src', dest='dest')
    assert (ctx.roots.work / 'dest').read_bytes() == b'original'


def test_unzip_refuses_parent_entry_even_if_it_resolves_back_inside_destination(ctx):
    ctx.roots.downloads.mkdir()
    with zipfile.ZipFile(ctx.roots.downloads / 'a.zip', 'w') as z:
        z.writestr('../out/first', 'bad')
    with pytest.raises(ToolError):
        call(ctx, 'unzip', path='downloads/a.zip', dest='downloads/out')
    assert not (ctx.roots.downloads / 'out').exists()


def test_cancelled_download_hash_preserves_existing_destination(ctx, monkeypatch):
    ctx.roots.downloads.mkdir()
    target = ctx.roots.downloads / 'a'
    target.write_bytes(b'original')
    events = []
    ctx.log = lambda *args: events.append(args)
    ctx.fetch_transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(b'new')))
    def interrupted_hash(path, check):
        ctx.should_stop = lambda: True
        check()
    monkeypatch.setattr('app.extract_agent.tools.sha256_file', interrupted_hash)
    with pytest.raises(ToolError):
        call(ctx, 'download', url='https://8.8.8.8/a', name='a')
    assert target.read_bytes() == b'original'
    assert not ctx.downloads and not events
