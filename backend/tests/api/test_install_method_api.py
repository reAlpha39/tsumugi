import pytest

from app.api.projects import BUSY, _import_lock
from app.db.models import Project
from app.projects import open_project
from app.core.config import load_settings
from tests.api.test_projects_api import session_for


def _patch(client, slug, method):
    return client.patch(f"/api/projects/{slug}", json={"install_method": method})


def _method(slug):
    with session_for(slug) as db:
        return db.get(Project, slug).install_method


def _set(slug, **fields):
    with session_for(slug) as db:
        for key, value in fields.items():
            setattr(db.get(Project, slug), key, value)
        db.commit()


def test_a_project_defaults_to_version_dll(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}").json()["install_method"] == "version_dll"


def test_the_method_can_be_set_and_set_back(client, project_slug):
    r = _patch(client, project_slug, "krkrpatch")
    assert r.status_code == 200 and r.json()["install_method"] == "krkrpatch"
    assert _patch(client, project_slug, "version_dll").json()["install_method"] == "version_dll"


def test_an_unknown_method_is_422(client, project_slug):
    assert _patch(client, project_slug, "proxy").status_code == 422


def test_krkrpatch_is_refused_on_another_engine(client, project_slug):
    _set(project_slug, engine="bgi")
    r = _patch(client, project_slug, "krkrpatch")
    assert r.status_code == 422 and r.json()["detail"] == "KrkrPatch is for Kirikiri games only"
    assert _method(project_slug) == "version_dll"


@pytest.mark.parametrize("record", [{"installed_patch_name": "unencrypted.xp3"}, {"installed_dll": True},
                                    {"installed_patch_name": "krkrpatch"}])
def test_method_change_is_refused_while_a_patch_is_installed(client, project_slug, record):
    _set(project_slug, **record)
    r = _patch(client, project_slug, "krkrpatch")
    assert r.status_code == 409 and r.json()["detail"] == "uninstall the patch before changing the loader"
    assert _method(project_slug) == "version_dll"


def test_method_change_is_refused_during_a_dump(client, project_slug):
    _set(project_slug, dump_state={"started_at": "t", "game_path": "g", "preexisting": [], "folder_existed": True})
    r = _patch(client, project_slug, "krkrpatch")
    assert r.status_code == 409 and r.json()["detail"] == "finish the dump before changing the loader"
    assert _method(project_slug) == "version_dll"


def test_sending_the_current_method_while_installed_is_allowed(client, project_slug):
    _set(project_slug, installed_patch_name="unencrypted.xp3")
    assert _patch(client, project_slug, "version_dll").status_code == 200


def test_method_change_is_refused_while_the_project_lock_is_held(client, project_slug):
    lock = _import_lock(open_project(load_settings(), project_slug).dir)
    with lock:
        r = _patch(client, project_slug, "krkrpatch")
    assert r.status_code == 409 and r.json()["detail"] == BUSY
    assert _method(project_slug) == "version_dll"


def test_a_semantic_parser_change_and_a_method_change_in_one_patch(client, project_slug):
    # Clearing semantic_macros is a semantic change (it takes the project lock) and is valid on a Kirikiri project.
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.parser_config = {**project.parser_config, "semantic_macros": {"一人称": "first_person"}}
        config = {**project.parser_config, "semantic_macros": {}}
        db.commit()
    r = client.patch(f"/api/projects/{project_slug}", json={"parser_config": config, "install_method": "krkrpatch"})
    assert r.status_code == 200, r.text
    assert r.json()["install_method"] == "krkrpatch"
