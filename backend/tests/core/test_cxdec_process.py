from types import SimpleNamespace

import pytest


def test_windows_launch_is_suspended_assigned_and_resumed_before_return(monkeypatch):
    from app import cxdec_process
    calls = []
    process = SimpleNamespace(_handle=42, pid=1, kill=lambda: calls.append('kill'), wait=lambda **kw: calls.append('wait'))
    class Job:
        def __init__(self): calls.append('job')
        def assign(self, proc): calls.append(('assign', proc))
        def resume(self, pid): calls.append(('resume', pid))
        def terminate(self): calls.append('terminate')
        def close(self): calls.append('close')
    def popen(command, **kwargs):
        calls.append(('popen', command, kwargs))
        return process
    monkeypatch.setattr(cxdec_process, 'WINDOWS', True)
    monkeypatch.setattr(cxdec_process, '_WindowsJob', Job)
    monkeypatch.setattr(cxdec_process.subprocess, 'Popen', popen)
    monkeypatch.setattr(cxdec_process.procs, 'NEW_GROUP', {'creationflags': 512})
    proc, job = cxdec_process.start(['fake', 'recover'])
    assert proc is process
    assert calls[0] == 'job' and calls[1][1] == ['fake', 'recover']
    assert calls[1][2]['creationflags'] == 512 | 4
    assert calls[2:] == [('assign', process), ('resume', 1)]
    cxdec_process.kill(proc, job)
    cxdec_process.close(job)
    assert calls[-2:] == ['terminate', 'close']


def test_windows_failed_assignment_kills_suspended_process_and_closes_job(monkeypatch):
    from app import cxdec_process
    calls = []
    process = SimpleNamespace(_handle=42, pid=1, kill=lambda: calls.append('kill'), wait=lambda **kw: calls.append('wait'))
    class Job:
        def assign(self, proc): raise OSError('assign failed')
        def close(self): calls.append('close')
    monkeypatch.setattr(cxdec_process, 'WINDOWS', True)
    monkeypatch.setattr(cxdec_process, '_WindowsJob', Job)
    monkeypatch.setattr(cxdec_process.procs, 'NEW_GROUP', {'creationflags': 512})
    monkeypatch.setattr(cxdec_process.subprocess, 'Popen', lambda *a, **k: process)
    with pytest.raises(OSError, match='assign failed'):
        cxdec_process.start(['fake'])
    assert calls == ['kill', 'wait', 'close']


def test_windows_failed_resume_kills_suspended_process_and_closes_job(monkeypatch):
    from app import cxdec_process
    calls = []
    process = SimpleNamespace(_handle=42, pid=1, kill=lambda: calls.append('kill'), wait=lambda **kw: calls.append('wait'))
    class Job:
        def assign(self, proc): calls.append('assign')
        def resume(self, pid): raise OSError('resume failed')
        def close(self): calls.append('close')
    monkeypatch.setattr(cxdec_process, 'WINDOWS', True)
    monkeypatch.setattr(cxdec_process, '_WindowsJob', Job)
    monkeypatch.setattr(cxdec_process.procs, 'NEW_GROUP', {'creationflags': 512})
    monkeypatch.setattr(cxdec_process.subprocess, 'Popen', lambda *a, **k: process)
    with pytest.raises(OSError, match='resume failed'):
        cxdec_process.start(['fake'])
    assert calls == ['assign', 'kill', 'wait', 'close']


def test_windows_job_native_calls_keep_and_terminate_descendants(monkeypatch):
    import ctypes
    from app import cxdec_process as cp
    calls = []
    class Function:
        def __init__(self, fn): self.fn = fn
        def __call__(self, *args): return self.fn(*args)
    def limits(handle, kind, ptr, size):
        value = ctypes.cast(ptr, ctypes.POINTER(cp._ExtendedLimit)).contents
        calls.append(('limits', handle, kind, value.basic.flags, size))
        return 1
    def first(snapshot, ptr):
        entry = ctypes.cast(ptr, ctypes.POINTER(cp._ThreadEntry)).contents
        entry.owner_pid, entry.thread_id = 123, 456
        return 1
    api = SimpleNamespace(**{name: Function(fn) for name, fn in {
        'CreateJobObjectW': lambda *a: 11,
        'SetInformationJobObject': limits,
        'AssignProcessToJobObject': lambda *a: calls.append(('assign', *a)) or 1,
        'TerminateJobObject': lambda *a: calls.append(('terminate', *a)) or 1,
        'CreateToolhelp32Snapshot': lambda *a: 12,
        'Thread32First': first,
        'Thread32Next': lambda *a: 0,
        'OpenThread': lambda *a: calls.append(('open_thread', *a)) or 13,
        'ResumeThread': lambda *a: calls.append(('resume_thread', *a)) or 1,
        'CloseHandle': lambda *a: calls.append(('close', *a)) or 1,
    }.items()})
    monkeypatch.setattr(ctypes, 'WinDLL', lambda *a, **k: api, raising=False)
    job = cp._WindowsJob()
    job.assign(SimpleNamespace(_handle=42))
    job.resume(123)
    job.terminate()
    job.close()
    assert calls == [('limits', 11, 9, 0x2000, ctypes.sizeof(cp._ExtendedLimit)),
                     ('assign', 11, 42), ('open_thread', 2, False, 456),
                     ('resume_thread', 13), ('close', 13), ('close', 12),
                     ('terminate', 11, 1), ('close', 11)]
