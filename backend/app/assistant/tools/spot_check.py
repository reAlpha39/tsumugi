from app.api import spot_check
from app.assistant.tools.base import CardText, ToolResult, action_tool, call_route

_BASE = '/api/projects/{slug}/spot-check'
MAX_ITEMS = 50  # the sample size


def _summary(data):
    sample = data['sample']
    if sample is None:
        return {'pool': data['pool'], 'sample': None}
    items = [{'line_id': item['line']['id'], 'verdict': item['verdict'], 'reason': (item['reason'] or '')[:200],
              'status': item['line']['status']} for item in sample['items'][:MAX_ITEMS]]
    return {'pool': data['pool'], 'sample': {'id': sample['id'], 'created_at': str(sample['created_at']), 'counts': sample['counts'], 'items': items}}


def _status(env, args):
    data = _summary(call_route(spot_check.get_spot_check, ctx=env.ctx))
    sample = data['sample']
    text = 'No sample drawn' if sample is None else f"Sample #{sample['id']}: {sample['counts']}"
    return ToolResult(f"{text} (pool {data['pool']})", data)


def _draw(env, args):
    data = _summary(call_route(spot_check.start_sample, ctx=env.ctx))
    return ToolResult(f"Drew sample #{data['sample']['id']} of {len(data['sample']['items'])} lines from {data['pool']}", data)


def spot_check_tools():
    return [
        action_tool('spot_check', 'spot_check_status', 'Spot-check status', 'The size of the pool of accepted lines and the current sample with its verdicts',
                    _status, ('GET', _BASE), writes=False),
        action_tool('spot_check', 'draw_spot_check_sample', 'Draw Spot-check sample', 'Draw a new sample of accepted lines for the owner to judge; it replaces the current one',
                    _draw, ('POST', f'{_BASE}/sample'),
                    describe=lambda db, args: CardText('Draw a new Spot-check sample of accepted lines')),
    ]
