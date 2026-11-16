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
