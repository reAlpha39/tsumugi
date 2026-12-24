import pytest

from app.api.lines import REIMPORT_DETAIL
from app.db.models import Line, Project, Revision


def test_preview_wraps_typed_text_without_saving(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 46, 3
        line = db.query(Line).first()
        line.translation, line.status = 'Saved', 'approved'
        line.flags = [{'stage': 'review', 'author': 'human', 'note': 'keep'}]
        db.add(Revision(line_id=line.id, stage='human', author='human', text='Saved'))
        db.commit()
        line_id = line.id
    url = f'/api/projects/{project_slug}/lines/{line_id}/preview'
    response = client.post(url, json={'translation': 'word ' * 40})
    assert response.status_code == 200
    body = response.json()
    assert body['fits'] is False and len(body['lines']) > 3
    assert (body['chars_per_line'], body['lines_per_box']) == (46, 3)
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert (line.translation, line.status, line.flags) == ('Saved', 'approved', [{'stage': 'review', 'author': 'human', 'note': 'keep'}])
        assert [r.text for r in db.query(Revision).filter_by(line_id=line_id)] == ['Saved']


def test_preview_unmasks_tags_with_zero_width(client, project_slug):
    line_id = client.get(f'/api/projects/{project_slug}/lines').json()['items'][0]['id']
    url = f'/api/projects/{project_slug}/lines/{line_id}/preview'
    text = 'word ' * 20
    tagged = client.post(url, json={'translation': '[[T0]]' + text})
    plain = client.post(url, json={'translation': text})
    assert tagged.status_code == plain.status_code == 200
    assert tagged.json() == plain.json()


def test_preview_unparseable_source_requires_reimport(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.source_raw = '[unclosed'
        db.commit()
        line_id = line.id
    response = client.post(f'/api/projects/{project_slug}/lines/{line_id}/preview', json={'translation': 'text'})
    assert response.status_code == 409
    assert response.json()['detail'] == REIMPORT_DETAIL


def test_preview_missing_line_and_invalid_body(client, project_slug):
    url = f'/api/projects/{project_slug}/lines/999999/preview'
    assert client.post(url, json={'translation': 'text'}).status_code == 404
    assert client.post(url, json={}).status_code == 422


def test_preview_semantic_markers_are_not_saved(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.engine = "hibiki"
        project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
        line = db.query(Line).first()
        line.line_type, line.source_raw, line.translation = "dialogue", "[narrator][name]", "I [name]"
        db.commit()
        line_id = line.id
    url = f"/api/projects/{project_slug}/lines/{line_id}/preview"
    result = client.post(url, json={"translation": "I [[T1]]"})
    assert result.status_code == 200
    assert result.json()["lines"] == ["I"]
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).translation == "I [name]"


def test_preview_of_a_sized_line_uses_its_box(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line, project.lines_per_box = 48, 3
        project.parser_config = {"bgi_default_font_size": 36}
        line = db.query(Line).first()
        line.font_size = 45
        db.commit()
        line_id = line.id
    body = client.post(f'/api/projects/{project_slug}/lines/{line_id}/preview', json={'translation': 'word ' * 20}).json()
    assert (body['chars_per_line'], body['lines_per_box']) == (38, 2)
    item = next(i for i in client.get(f'/api/projects/{project_slug}/lines').json()['items'] if i['id'] == line_id)
    assert (item['preview']['chars_per_line'], item['preview']['lines_per_box']) == (38, 2)


def _preview(client, project_slug, db_for, typed, *, engine="kirikiri", box=(46, 3), line_type="narration"):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.engine = engine
        project.chars_per_line, project.lines_per_box = box
        line = db.query(Line).first()
        line.line_type = line_type
        db.commit()
        line_id = line.id
    body = client.post(f'/api/projects/{project_slug}/lines/{line_id}/preview', json={'translation': typed}).json()
    return body['lines'], body['fits'], body['longest_row']


@pytest.mark.parametrize(('line_type', 'typed', 'expected'), [
    ('narration', 'Q&A ♥', (['Q＆A ♥'], True, 7)),
    ('narration', 'extraordinarily', (['extraordinarily'], False, 15)),
    ('choice', 'aaaa bbbb "cccc"', (['aaaa bbbb ”cccc”'], True, 18)),
    ('choice', '♥', ([], True, 0)),
])
def test_preview_of_an_nscripter2_line_counts_cells(client, project_slug, db_for, line_type, typed, expected):
    shown = _preview(client, project_slug, db_for, typed, engine='nscripter2', box=(9, 1), line_type=line_type)
    assert shown == expected


def test_preview_of_another_engine_counts_characters(client, project_slug, db_for):
    assert _preview(client, project_slug, db_for, '[note] é') == (['[note] é'], True, 8)
