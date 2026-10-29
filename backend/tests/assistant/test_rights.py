"""The assistant never offers or reaches a host action, and a tool never looks like the host."""
import pytest
from fastapi.routing import APIRoute, iter_route_contexts

from app.assistant.registry import default_registry
from app.assistant.tools import base
from app.assistant.tools.base import AppRequest, ToolResult
from app.core.config import Settings
from app.core.security import is_host, require_host, require_host_action
from app.db.models import JobEvent, Line
from tests.assistant.fakes import calls, invoke, registry_of, text, wait_idle, write_tool
from tests.core.test_security import HOST_ACTION, HOST_ONLY

FORBIDDEN_WORDS = {'install', 'uninstall', 'launch', 'dump', 'extract',
                   'cxdec', 'token', 'lan', 'runners', 'settings', 'verdict', 'template'}
HOST_NAMES = ('install_patch', 'create_project', 'launch')


def url(slug):
    return f'/api/projects/{slug}/assistant'


def all_tools():
    registry = default_registry()
    return registry, list(registry._tools.values())


def routes_of(app):
    return {(method, route.path): route.original_route for route in iter_route_contexts(app.routes)
            if isinstance(route.original_route, APIRoute) for method in route.methods}


def test_registry_offers_no_host_action_tool():
    registry, tools = all_tools()
    names = {tool.name for tool in tools}
    assert names and not names & {'create_project', 'update_game', *FORBIDDEN_WORDS}
    for name in names:
        assert not set(name.split('_')) & FORBIDDEN_WORDS, name
    assert {tool.name for tool in registry.offered(Settings())} == names  # the pin below covers every tool
    assert all(tool.needs is None for tool in tools)
    for tool in tools:
        assert not tool.route[1].startswith('/api/settings') and '/verdict' not in tool.route[1], tool.name


def test_every_tool_route_is_not_host_gated_and_exists(app):
    _, tools = all_tools()
    routes = routes_of(app)
    assert HOST_ONLY and HOST_ACTION
    for tool in tools:
        assert tool.route in routes, tool.name
        assert tool.route not in HOST_ONLY | HOST_ACTION, tool.name
        called = {d.call for d in routes[tool.route].dependant.dependencies}
        assert require_host not in called and require_host_action not in called, tool.name


def host_calls(*names):
    return calls(*[(name, {'reason': 'asked', 'path': 'x'}) for name in names])


def unknown_results(client, slug):
    rows = client.get(url(slug)).json()['messages']
    return [(r['tool'], r['ok'], r['summary']) for r in rows if r['role'] == 'tool']


def snapshot(client, ctx, game):
    with ctx.Session() as db:
        written = (db.query(JobEvent).count(), db.query(Line).filter(Line.translation.isnot(None)).count())
    return [p['id'] for p in client.get('/api/projects').json()], sorted(p.name for p in game.rglob('*')), written


def ask_host_things(client, slug, ready):
    assert client.put(url(slug) + '/mode', json={'mode': 'yolo'}).status_code == 200
    ready.steps = iter([host_calls(*HOST_NAMES), text('done')])
    assert client.post(url(slug) + '/messages', json={'text': 'install and launch'}).status_code == 202
    wait_idle(client, slug)
    return unknown_results(client, slug)


def test_lan_session_cannot_reach_a_host_route_through_the_assistant(lan_client, project_slug, ready, ctx_for, sample_game):
    ctx = ctx_for(project_slug)
    before = snapshot(lan_client, ctx, sample_game)
    results = ask_host_things(lan_client, project_slug, ready)
    assert [(n, ok, r) for n, ok, r in results] == [(n, False, 'Unknown or disabled tool.') for n in HOST_NAMES]
    assert snapshot(lan_client, ctx, sample_game) == before
    assert not any(r['role'] == 'card' for r in lan_client.get(url(project_slug)).json()['messages'])


def test_host_actions_switch_does_not_add_tools(lan_client, project_slug, ready, app, ctx_for, sample_game):
    app.state.settings.lan_host_actions = True
    ctx = ctx_for(project_slug)
    before = snapshot(lan_client, ctx, sample_game)
    results = ask_host_things(lan_client, project_slug, ready)
    assert [(n, ok, r) for n, ok, r in results] == [(n, False, 'Unknown or disabled tool.') for n in HOST_NAMES]
    assert snapshot(lan_client, ctx, sample_game) == before
    sent = {t['function']['name'] for t in ready.requests[0].tools}
    assert sent == {tool.name for tool in all_tools()[1]}


def test_tools_never_see_a_loopback_address(app, project_slug, ctx_for, monkeypatch):
    seen = []

    def spy(fn, **kwargs):
        seen.append((fn.__name__, kwargs))
        return base.call_route(fn, **kwargs)

    for module in ('line_edit', 'line_repair', 'read', 'run_control', 'setup_names', 'spot_check', 'try_prompt'):
        monkeypatch.setattr(f'app.assistant.tools.{module}.call_route', spy)
    ctx = ctx_for(project_slug)
    with ctx.Session() as db:
        line_id = db.query(Line).order_by(Line.id).first().id
    shapes = {'start_run': {}, 'start_prepare': {}, 'name_speakers': {},
              'try_prompt': {'stage': 'draft', 'line_ids': [line_id], 'runner': 'nope'},
              'explain_line': {'line_id': line_id}, 'project_status': {}}
    for name, args in shapes.items():
        tool = default_registry().get(name)
        invoke(app, ctx, name, {**({'reason': 'x'} if tool.writes else {}), **args})
    assert {fn for fn, _ in seen} >= {'start_pipeline', 'start_prepare', 'start_name_speakers', 'create_try'}
    requests = [kwargs['request'] for _, kwargs in seen if 'request' in kwargs]
    assert len(requests) >= 4 and all(type(r) is AppRequest for r in requests)
    assert not any(name in kwargs for _, kwargs in seen for name in ('client', 'headers', 'scope'))
    request = AppRequest(app)
    with pytest.raises(AttributeError):  # reading the address fails, so a host check fails closed
        request.client
    with pytest.raises(AttributeError):
        is_host(request)
    with pytest.raises(AttributeError):
        require_host(request)


@pytest.fixture
def needs_registry(monkeypatch):
    ran = []
    tool = write_tool(needs='host_action', run=lambda env, args: (ran.append(env.caller) or ToolResult('did it', {})))
    monkeypatch.setattr('app.assistant.engine.default_registry', lambda: registry_of(tool))
    return ran


def pending(client, slug, ready):
    ready.steps = iter([calls(('write', {'reason': 'try'})), text('finished')])
    assert client.post(url(slug) + '/messages', json={'text': 'go'}).status_code == 202
    return wait_idle(client, slug)['card']


def last_tool(client, slug):
    return [r for r in client.get(url(slug)).json()['messages'] if r['role'] == 'tool'][-1]


def test_card_run_by_lan_session_runs_with_lan_rights(lan_client, client, project_slug, ready, app, needs_registry):
    # switch on: the LAN session may ask and, with it still on, run
    app.state.settings.lan_host_actions = True
    card = pending(lan_client, project_slug, ready)
    assert lan_client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    wait_idle(lan_client, project_slug)
    assert [c.is_host for c in needs_registry] == [False] and last_tool(lan_client, project_slug)['ok']
    # switched off after the card was made: the LAN click runs nothing, the live switch decides
    card = pending(lan_client, project_slug, ready)
    app.state.settings.lan_host_actions = False
    assert lan_client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    wait_idle(lan_client, project_slug)
    assert len(needs_registry) == 1
    assert last_tool(lan_client, project_slug)['summary'] == 'host only'
    # the same card clicked at the host runs with the host's rights
    app.state.settings.lan_host_actions = True
    card = pending(lan_client, project_slug, ready)
    app.state.settings.lan_host_actions = False
    assert client.post(url(project_slug) + f"/cards/{card['id']}", json={'answer': 'run'}).status_code == 202
    wait_idle(client, project_slug)
    assert [c.is_host for c in needs_registry] == [False, True]
