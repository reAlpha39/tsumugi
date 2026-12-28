"""The first step of the Kirikiri chain: our own reader, when the exe holds the key of its archives (spec 2026-12-28)."""
import pytest

from app.dumping import dump_dir
from tests.fakes import fake_scn
from tests.helpers.cx import key_record, packed_exe, write_protected_game
from tests.helpers.xp3 import write_xp3
from tests.test_cxdec_extract import SCN, fake_tools, messages, worker  # noqa: F401

SCENE = fake_scn([{'message': 'あ'}])
CXDEC = {'files': {'data.xp3/from_cxdec.ks.scn': SCN}, 'restored_files': 1}
LABEL = 'Our own reader'


def dumped(ctx) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in dump_dir(ctx).iterdir()}


def went_on(ctx, events) -> bool:
    """The step took nothing, and the tools ran as they do without it."""
    return bool(messages(events, 'Trying GARbro')) and list(dumped(ctx)) == ['from_cxdec.ks.scn']


def test_a_game_with_its_key_in_the_exe_needs_no_tool(worker, sample_game):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'scn/a.ks.scn': SCENE, 'scn/b.ks.scn': SCENE, 'main/menu.ks': b'[s]', 'x.png': b'p'}})
    before = {p.name: p.read_bytes() for p in sample_game.iterdir() if p.is_file()}
    run(**CXDEC)
    job, events = result()
    assert job.status == 'done' and dumped(ctx) == {'a.ks.scn': SCENE, 'b.ks.scn': SCENE}
    assert f'{LABEL} passed: 2 .scn' in messages(events)
    assert not messages(events, 'Trying') and not messages(events, 'Copied')
    assert before == {p.name: p.read_bytes() for p in sample_game.iterdir() if p.is_file()}
    assert not (ctx.dir / 'cxdec-work').exists()


def test_every_archive_with_scripts_is_read_and_the_later_one_wins(worker, sample_game):
    ctx, _, run, result = worker
    other = fake_scn([{'message': 'い'}])
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE, 'b.scn': SCENE}, 'scenario.xp3': {'b.scn': other}})
    run(**CXDEC)
    assert dumped(ctx) == {'a.scn': SCENE, 'b.scn': other}


def test_a_game_without_the_key_goes_on_without_a_word(worker, sample_game):
    ctx, _, run, result = worker
    run(**CXDEC)
    _, events = result()
    assert went_on(ctx, events) and not messages(events, LABEL)


def test_a_script_that_does_not_match_its_checksum_goes_on(worker, sample_game):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE}})
    (sample_game / 'game.exe').write_bytes(packed_exe(key_record(offset=0, mask=0)))  # not the key the archive has
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: a.scn in data.xp3 does not match its checksum') and went_on(ctx, events)


def test_a_script_without_a_checksum_goes_on(worker, sample_game, monkeypatch):
    from dataclasses import replace
    from app import extract_attempts
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE}})
    real = extract_attempts.read_index
    monkeypatch.setattr(extract_attempts, 'read_index', lambda p: [replace(e, checksum=None) for e in real(p)])
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: a.scn in data.xp3 does not match its checksum') and went_on(ctx, events)


def test_a_key_of_an_unknown_kind_goes_on(worker, sample_game):
    ctx, _, run, result = worker
    (sample_game / 'game.exe').write_bytes(packed_exe(key_record(generator=1)))
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: the key uses random generator 1') and went_on(ctx, events)


def test_an_archive_that_hides_its_names_goes_on(worker, sample_game):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {chr(0x5000 + n): SCENE for n in range(3)}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: data.xp3 hides its file names') and went_on(ctx, events)


def test_an_archive_it_cannot_read_goes_on(worker, sample_game):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {})
    (sample_game / 'data.xp3').write_bytes(b'not an archive')
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL} could not read data.xp3: not an XP3 archive') and went_on(ctx, events)


@pytest.mark.parametrize('name', ['../out.scn', 'C:/out.scn', '/out.scn'])
def test_a_name_that_leaves_the_folder_is_refused(worker, sample_game, name):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE, name: SCENE}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: unsafe entry name {name}') and went_on(ctx, events)


def test_an_exe_it_cannot_open_goes_on(worker, sample_game):
    ctx, _, run, result = worker
    (sample_game / 'game.exe').chmod(0)
    try:
        run(**CXDEC)
    finally:
        (sample_game / 'game.exe').chmod(0o644)
    _, events = result()
    assert messages(events, f'{LABEL} could not run: ') and messages(events, 'Trying GARbro')


def test_a_very_large_exe_is_not_searched(worker, sample_game, monkeypatch):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE}})
    monkeypatch.setattr('app.extract_attempts.EXE_LIMIT', 100)
    run(**CXDEC)
    _, events = result()
    assert went_on(ctx, events) and not messages(events, LABEL)


def test_stop_ends_it(worker, sample_game, monkeypatch):
    import app.cxdec_extract as cx
    from app import extract_attempts
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': SCENE, 'b.scn': SCENE}})
    stopped, status, read = False, cx._status, extract_attempts.read_entry

    def reads(*args):
        nonlocal stopped
        stopped = True
        return read(*args)

    monkeypatch.setattr(extract_attempts, 'read_entry', reads)
    monkeypatch.setattr(cx, '_status', lambda *a: 'cancelled' if stopped else status(*a))
    run(**CXDEC)
    job, events = result()
    assert job.status == 'cancelled' and not messages(events, 'Trying') and not messages(events, f'{LABEL} passed')
    assert not dump_dir(ctx).exists() or not list(dump_dir(ctx).iterdir())


def test_scripts_that_match_but_do_not_read_go_on(worker, sample_game):
    ctx, _, run, result = worker
    write_protected_game(sample_game, {'data.xp3': {'a.scn': b'no scene at all'}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, f'{LABEL}: 1 .scn, 0 start with PSB') and went_on(ctx, events)
