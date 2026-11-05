"""`app.engines.archive_swap`: the rules for one archive an engine replaces, shared by Siglus and AdvHD.

Every rule is about one file and the backup beside it: the game's own file is backed up once and never overwritten, a
file that is neither the game's nor our last patch is refused untouched, and an uninstall acts only while the file in
place is still ours. The tests use plain files and a made-up `Rio1.arc`, so they say nothing about any engine.
"""

import hashlib
from pathlib import Path

import pytest

from app.engines.archive_swap import (
    backup_of,
    check_install,
    check_uninstall,
    finish_uninstall,
    make_backup,
    original_for_read,
)
from app.engines.base import ImportFailed, InstallConflict

ORIGINAL = b"the game's own archive"
PATCH = b"our patch"
LABEL = "Rio1.arc"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def target(tmp_path):
    path = tmp_path / LABEL
    path.write_bytes(ORIGINAL)
    return path


def test_first_install_needs_a_backup_and_make_backup_copies_the_original(target):
    assert check_install(target, sha(ORIGINAL), None, None, LABEL) is True
    assert not backup_of(target).exists()  # the check writes nothing
    make_backup(target, sha(ORIGINAL))
    assert backup_of(target).read_bytes() == ORIGINAL
    assert target.read_bytes() == ORIGINAL


def test_reinstall_needs_no_backup(target):
    target.write_bytes(PATCH)
    backup_of(target).write_bytes(ORIGINAL)
    assert check_install(target, sha(ORIGINAL), sha(PATCH), sha(ORIGINAL), LABEL) is False
    assert target.read_bytes() == PATCH
    assert backup_of(target).read_bytes() == ORIGINAL


def test_a_target_that_is_neither_is_refused_and_untouched(target):
    third = b"a third file the game was updated to"
    target.write_bytes(third)
    with pytest.raises(InstallConflict) as refused:
        check_install(target, sha(ORIGINAL), sha(PATCH), sha(ORIGINAL), LABEL)
    assert LABEL in str(refused.value)
    assert target.read_bytes() == third
    assert not backup_of(target).exists()


def test_a_foreign_backup_is_never_overwritten(target):
    foreign = b"somebody else's backup"
    backup_of(target).write_bytes(foreign)
    with pytest.raises(InstallConflict) as refused:
        check_install(target, sha(ORIGINAL), None, None, LABEL)
    assert LABEL in str(refused.value)
    assert backup_of(target).read_bytes() == foreign


def test_a_backup_copy_that_does_not_match_is_deleted_and_refused(target, monkeypatch):
    def copy(src, dst):
        Path(dst).write_bytes(b"half of the file")  # e.g. a full disk: part is written, then the copy stops

    monkeypatch.setattr("app.engines.archive_swap._copy_in_place", copy)
    with pytest.raises(InstallConflict):
        make_backup(target, sha(ORIGINAL))
    assert not backup_of(target).exists()
    assert target.read_bytes() == ORIGINAL


def test_uninstall_restores_and_deletes_the_backup(target):
    target.write_bytes(PATCH)
    backup_of(target).write_bytes(ORIGINAL)
    restore = check_uninstall(target, sha(PATCH), sha(ORIGINAL), LABEL)
    assert restore is True
    finish_uninstall(target, restore, sha(ORIGINAL))
    assert target.read_bytes() == ORIGINAL
    assert not backup_of(target).exists()


def test_uninstall_after_a_hand_restore_deletes_only_our_backup(target):
    backup_of(target).write_bytes(ORIGINAL)  # the owner put the original back by hand
    restore = check_uninstall(target, sha(PATCH), sha(ORIGINAL), LABEL)
    assert restore is False
    finish_uninstall(target, restore, sha(ORIGINAL))
    assert not backup_of(target).exists()
    assert target.read_bytes() == ORIGINAL

    foreign = b"a backup this project never made"
    backup_of(target).write_bytes(foreign)
    finish_uninstall(target, False, sha(ORIGINAL))
    assert backup_of(target).read_bytes() == foreign  # not ours to clear


def test_uninstall_of_a_changed_file_raises_and_changes_nothing(target):
    edited = b"the owner edited our patch"
    target.write_bytes(edited)
    backup_of(target).write_bytes(ORIGINAL)
    with pytest.raises(InstallConflict) as refused:
        check_uninstall(target, sha(PATCH), sha(ORIGINAL), LABEL)
    assert LABEL in str(refused.value)
    assert target.read_bytes() == edited
    assert backup_of(target).read_bytes() == ORIGINAL


def test_uninstall_with_a_missing_backup_raises(target):
    target.write_bytes(PATCH)
    with pytest.raises(InstallConflict):
        check_uninstall(target, sha(PATCH), sha(ORIGINAL), LABEL)
    assert target.read_bytes() == PATCH


def test_original_for_read_is_the_backup_while_ours(target):
    target.write_bytes(PATCH)
    backup_of(target).write_bytes(ORIGINAL)
    assert original_for_read(target, sha(PATCH), LABEL) == backup_of(target)


def test_original_for_read_is_the_file_when_not_installed(target):
    assert original_for_read(target, None, LABEL) == target
    assert original_for_read(target, sha(PATCH), LABEL) == target  # a record that does not match the file in place


def test_original_for_read_refuses_an_unexplained_backup(target):
    target.write_bytes(b"an official update the record does not explain")
    backup_of(target).write_bytes(ORIGINAL)
    with pytest.raises(ImportFailed) as refused:
        original_for_read(target, sha(PATCH), LABEL)
    assert LABEL in str(refused.value)


def test_original_for_read_refuses_a_missing_backup_while_ours(target):
    target.write_bytes(PATCH)
    with pytest.raises(ImportFailed) as refused:
        original_for_read(target, sha(PATCH), LABEL)
    assert LABEL in str(refused.value)
