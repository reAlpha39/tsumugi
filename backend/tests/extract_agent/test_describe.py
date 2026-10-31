from app.extract_agent.describe import describe_call, describe_result, describe_turn


def test_calls_read_like_agy_rows():
    assert describe_call('list_dir', {'path': r'E:\game'}) == (r'list_dir: E:\game', None)
    assert describe_call('read_file', {'path': 'a.ks', 'offset': 10, 'length': 256}) == ('read_file: a.ks (from byte 10, 256 bytes)', None)
    assert describe_call('copy_file', {'src': 'a', 'dest': 'b'}) == ('copy_file: a to b', None)
    assert describe_call('copy_files', {'src_dir': 's', 'pattern': '*.scn', 'dest_dir': 'd'}) == ('copy_files: s\\*.scn to d', None)
    assert describe_call('fetch_url', {'url': 'https://x.test/a'}) == ('fetch_url: https://x.test/a', None)
    assert describe_call('download', {'url': 'https://x.test/a.zip', 'name': 'a.zip'}) == ('download: https://x.test/a.zip as a.zip', None)


def test_run_shows_the_program_name_args_and_reason():
    message, data = describe_call('run', {'program': r'D:\tools\GARbro\GARbro.Console.exe',
                                          'args': [r'E:\g\data.xp3', 'scn/a b.scn'], 'reason': 'list it'})
    assert message == 'run: GARbro.Console.exe E:\\g\\data.xp3 "scn/a b.scn" (list it)'
    assert data == {'detail': r'D:\tools\GARbro\GARbro.Console.exe'}


def test_write_file_folds_the_text():
    message, data = describe_call('write_file', {'path': 'extract-notes.md', 'text': 'line one\nline two'})
    assert message == 'write_file: extract-notes.md (17 characters)'
    assert data == {'detail': 'line one\nline two'}


def test_bad_arguments_still_make_a_row():
    assert describe_call('run', None) == ('run: (invalid arguments)', None)


def test_run_result_shows_exit_code_and_first_line_and_folds_the_rest_without_colour_codes():
    output = '\x1b[32m INFO\x1b[0m start\npanicked at salt pointer pattern not found\n'
    message, data = describe_result('run', {'exit_code': 101, 'output': output, 'timed_out': False, 'stopped': False}, 0.36)
    assert message == 'run done in 0.4 s, exit 101: INFO start'
    assert data == {'detail': 'INFO start\npanicked at salt pointer pattern not found'}


def test_run_result_timed_out_and_stopped():
    assert describe_result('run', {'exit_code': None, 'output': '', 'timed_out': True, 'stopped': False}, 600)[0] == 'run timed out after 600.0 s'
    assert describe_result('run', {'exit_code': None, 'output': '', 'timed_out': False, 'stopped': True}, 1)[0] == 'run stopped after 1.0 s'


def test_errors_read_as_failures():
    assert describe_result('list_dir', {'error': r'Path refused: C:\x'}, 0.01) == (r'list_dir failed: Path refused: C:\x', None)


def test_list_dir_counts_entries_and_folds_the_names():
    result = {'entries': [{'name': 'data.xp3', 'size': 2048, 'type': 'file'}, {'name': 'plugin', 'size': 0, 'type': 'directory'}],
              'remaining': 3}
    message, data = describe_result('list_dir', result, 0.01)
    assert message == 'list_dir done in 0.0 s: 5 entries'
    assert data == {'detail': 'data.xp3  2,048 bytes\nplugin\\\n... and 3 more'}


def test_read_file_text_and_hex():
    message, data = describe_result('read_file', {'text': '# Title\nbody'}, 0.0)
    assert message == 'read_file done in 0.0 s: # Title' and data == {'detail': '# Title\nbody'}
    message, data = describe_result('read_file', {'hex': '50534200' * 2}, 0.0)
    assert message == 'read_file done in 0.0 s: 8 bytes: 50534200 50534200'
    assert data is None


def test_other_results_are_short_key_value_lines():
    assert describe_result('copy_file', {'copied': True}, 0.02)[0] == 'copy_file done in 0.0 s: copied'
    assert describe_result('download', {'name': 'a.zip', 'url': 'u', 'sha256': 'ab'}, 1.25)[0] == 'download done in 1.2 s: a.zip, sha256 ab'
    message, data = describe_result('fetch_url', {'url': 'https://x.test', 'text': 'Hello\nworld'}, 0.5)
    assert message == 'fetch_url done in 0.5 s: 11 characters from https://x.test' and data == {'detail': 'Hello\nworld'}


def test_turn_row_matches_agy():
    assert describe_turn(2.345, 1200, 80) == 'Agent turn, 2.3 s: 1200 tokens in, 80 out'
    assert describe_turn(1.0, None, None) == 'Agent turn, 1.0 s: 0 tokens in, 0 out'
