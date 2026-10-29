from typing import Literal

from fastapi import HTTPException

from app.assistant import events, policy, store
from app.assistant.tools.base import CardText, ToolEnv, ToolError, trim_result
from app.db.models import Line, Project
from app.spot_check import current_sample, live_items

DECLINED = 'The owner declined this action.'
CHANGED = 'The line changed since this card was made. Ask again.'


def build_card(db, tool, call, args, reason, decision):
    description = tool.describe(db, args) if tool.describe else CardText(tool.label)
    notices = [description.notice, decision.notice]
    if tool.ask == 'always':
        notices.append('Line edits always ask, even in Yolo')
    line = db.get(Line, args['line_id']) if 'line_id' in args else None
    snapshot = {'status': line.status, 'translation': line.translation} if line else {}
    if line and (tool.group == 'line_edit' or tool.protects_person_lines):
        sample = current_sample(db)
        if sample and any(item.line_id == line.id for item, _ in live_items(db, sample)):
            notices.append('In a Spot-check sample, editing drops it from the sample')
    return {'tool_call_id': call.id, 'tool': tool.name, 'args': args, 'summary': description.summary,
            'reason': reason, 'ask': decision.ask, 'notice': '\n'.join(n for n in notices if n) or None,
            'diff': description.diff, 'snapshot': snapshot, 'state': 'pending', 'outcome': None}


def _result(db, card, message, state):
    card.card = {**card.card, 'state': state, 'outcome': message}
    store.add_message(db, 'tool', tool_call_id=card.card['tool_call_id'], tool_name=card.card['tool'],
                      result=trim_result({'error': message}), summary=message, ok=False)


def decline_pending(db):
    card = store.pending_card(db)
    if card is None:
        return False
    _result(db, card, DECLINED, 'declined')
    rows = store.history(db)
    step = next(r for r in reversed(rows) if r.role == 'assistant' and r.tool_calls)
    answered = {r.tool_call_id for r in rows if r.role == 'tool' and r.id > step.id}
    for call in step.tool_calls:
        if call['id'] not in answered:
            message = 'Not run: the owner sent a new message.'
            store.add_message(db, 'tool', tool_call_id=call['id'], tool_name=call['name'],
                              result={'error': message}, summary=message, ok=False)
    return True


def answer_card(app, ctx, caller, handle, card_row, answer: Literal['run', 'cancel'], registry):
    from app.assistant.engine import _scrub
    with ctx.Session() as db:
        card = db.get(type(card_row), card_row.id)
        if card is None or card.card['state'] != 'pending':
            return
        data = card.card
        if answer == 'cancel':
            _result(db, card, DECLINED, 'cancelled')
            db.commit()
            return
        try:
            tool = registry.get(data['tool'])
            if tool is None or tool not in registry.offered(app.state.settings):
                raise ToolError('Unknown or disabled tool.')
            policy.authorize(tool, caller, app.state.settings)
            policy.check_args(tool, data['args'])
            decision = policy.decide(tool, data['args'], store.effective_mode(db.get(Project, ctx.slug), app.state.settings), db)
            fresh = build_card(db, tool, type('Call', (), {'id': data['tool_call_id']})(), data['args'], data['reason'], decision)
            if fresh['snapshot'] != data['snapshot'] or any(n not in (data['notice'] or '') for n in (fresh['notice'] or '').splitlines()):
                raise ToolError(CHANGED)
            if handle.stop.is_set():
                raise ToolError('Not run: turn stopped.')
            value = tool.run(ToolEnv(app, ctx, caller, approval_snapshot=data['snapshot']), data['args'])
            secrets = (app.state.settings.access_token, getattr(handle, '_assistant_key', None))
            summary = _scrub(value.summary, secrets)
            card.card = {**data, 'state': 'ran', 'outcome': summary}
            store.add_message(db, 'tool', tool_call_id=data['tool_call_id'], tool_name=data['tool'],
                              result=trim_result(_scrub(value.data, secrets)), summary=summary, ok=True)
            if tool.writes:
                events.record_action(db, tool, data['args'], data['reason'], value, 'approved')
        except (ToolError, HTTPException) as exc:
            message = str(exc.detail) if isinstance(exc, HTTPException) else str(exc)
            message = _scrub(message, (app.state.settings.access_token, getattr(handle, '_assistant_key', None)))
            _result(db, card, message, 'failed')
        db.commit()
