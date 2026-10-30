"""The Setup page's selected proposal reaches the model with what it proposes."""
from app.assistant.prompt import render_context
from app.db.models import AssistantMessage, Proposal
from tests.assistant.fakes import text, wait_idle


def test_render_context_names_the_proposal_and_its_content():
    rendered = render_context({'page': 'Setup', 'proposal_id': 12, 'proposal': {
        'kind': 'glossary', 'key': '秤事', 'status': 'pending', 'note': 'a family rite', 'english': 'Hakarigoto'}})
    assert rendered.startswith('Looking at: Setup, glossary proposal 12: 秤事 (pending)')
    assert 'Hakarigoto' in rendered and 'a family rite' in rendered


def test_render_context_cuts_a_long_proposal():
    rendered = render_context({'proposal_id': 1, 'proposal': {'kind': 'style_guide', 'key': 'style_guide',
                                                               'status': 'pending', 'text': 'x' * 5000}})
    assert len(rendered) < 1200


def test_render_context_keeps_a_bare_proposal_id():
    assert render_context({'proposal_id': 4}) == 'Looking at: proposal 4'


def test_post_stores_the_selected_proposal(client, project_slug, ready, ctx_for):
    ctx = ctx_for(project_slug)
    with ctx.Session() as db:
        proposal = Proposal(kind='glossary', key='秤事', status='pending', note='a family rite',
                            payload={'english': 'Hakarigoto', 'sample_line_ids': [1, 2]})
        db.add(proposal)
        db.commit()
        pid = proposal.id
    ready.steps = iter([text('ok')])
    body = {'text': 'is this right?', 'context': {'page': 'Setup', 'proposal_id': pid}}
    assert client.post(f'/api/projects/{project_slug}/assistant/messages', json=body).status_code == 202
    wait_idle(client, project_slug)
    with ctx.Session() as db:
        stored = db.query(AssistantMessage).filter(AssistantMessage.role == 'user').one().context
    assert stored['proposal_id'] == pid
    assert stored['proposal'] == {'kind': 'glossary', 'key': '秤事', 'status': 'pending',
                                  'note': 'a family rite', 'english': 'Hakarigoto'}


def test_post_keeps_an_unknown_proposal_id_bare(client, project_slug, ready, ctx_for):
    ready.steps = iter([text('ok')])
    body = {'text': 'hi', 'context': {'page': 'Setup', 'proposal_id': 999999}}
    assert client.post(f'/api/projects/{project_slug}/assistant/messages', json=body).status_code == 202
    wait_idle(client, project_slug)
    with ctx_for(project_slug).Session() as db:
        stored = db.query(AssistantMessage).filter(AssistantMessage.role == 'user').one().context
    assert stored == {'page': 'Setup', 'proposal_id': 999999}
