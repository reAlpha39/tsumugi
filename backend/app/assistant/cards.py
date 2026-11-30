import logging
from typing import Literal

from app.assistant import events, policy, store
from app.assistant.scrub import scrub, scrubbed_traceback, tool_error_text
from app.assistant.tools.base import CardText, ToolEnv, ToolError, line_snapshot, trim_result
from app.db.models import AssistantMessage, Line, Project
from app.spot_check import current_sample, live_items

DECLINED = 'The owner declined this action.'
CHANGED = 'The line changed since this card was made. Ask again.'
RECORD_FAILED = 'The action ran, but could not be recorded in full ({kind}). Check its result before trying again.'
logger = logging.getLogger(__name__)


def build_card(db, tool, call, args, reason, decision):
    description = tool.describe(db, args) if tool.describe else CardText(tool.label)
    notices = [description.notice, decision.notice]
    if tool.ask == 'always':
        notices.append('Line edits always ask, even in Yolo')
    line = db.get(Line, args['line_id']) if 'line_id' in args else None
    snapshot = line_snapshot(line) if line else {}
    if line and (tool.group == 'line_edit' or tool.protects_person_lines):
        sample = current_sample(db)
        if sample and any(item.line_id == line.id for item, _ in live_items(db, sample)):
            notices.append('In a Spot-check sample, editing drops it from the sample')
    return {'tool_call_id': call.id, 'tool': tool.name, 'args': args, 'summary': description.summary,
            'reason': reason, 'ask': decision.ask, 'notice': '\n'.join(n for n in notices if n) or None,
            'diff': description.diff, 'snapshot': snapshot, 'state': 'pending', 'outcome': None}


def _result(db, card, message, state, kind='text'):
    card.card = {**card.card, 'state': state, 'outcome': message}
    store.add_message(db, 'tool', kind=kind, tool_call_id=card.card['tool_call_id'], tool_name=card.card['tool'],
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
    secrets = (app.state.settings.access_token, getattr(handle, '_assistant_key', None))
    with ctx.Session() as db:
        card = db.get(type(card_row), card_row.id)
        if card is None or card.card['state'] != 'pending':
            return
        data = card.card
        error = None
        if answer == 'cancel':
            with handle.lock:
                if not handle.stop.is_set():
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
        except Exception as exc:
            error = tool_error_text(exc, secrets)
        with handle.lock:
            if handle.stop.is_set():
                return
            if error is not None:
                _result(db, card, error, 'failed')
            else:
                # Not pending any more: a Stop or a new message no longer declines it, and it cannot be answered twice.
                card.card = {**data, 'state': 'running'}
            db.commit()
        if error is not None:
            return
    value = None
    try:
        value = tool.run(ToolEnv(app, ctx, caller, approval_snapshot=data['snapshot']), data['args'])
    except Exception as exc:
        error = tool_error_text(exc, secrets)
    try:
        _finish(ctx, handle, card_row.id, data, tool, value, error, secrets)
    except Exception as exc:
        logger.error('assistant could not record a card run: %s', scrubbed_traceback(exc, secrets))
        _finish_unrecorded(ctx, handle, card_row.id, data, tool, value, error, secrets, exc)


def _finish(ctx, handle, card_id, data, tool, value, error, secrets):
    # After a Stop the action has still run: its trace is kept and its result row is marked late (to_wire pairs it
    # with its call). A Clear leaves no card, so only the trace remains.
    with handle.lock, ctx.Session() as db:
        card = db.get(AssistantMessage, card_id)
        late = handle.stop.is_set()
        if error is not None:
            if card is not None:
                _result(db, card, error, 'failed', kind='late' if late else 'text')
        else:
            summary = scrub(value.summary, secrets)
            if card is not None:
                card.card = {**data, 'state': 'ran', 'outcome': summary}
                store.add_message(db, 'tool', kind='late' if late else 'text', tool_call_id=data['tool_call_id'],
                                  tool_name=data['tool'], result=trim_result(scrub(value.data, secrets), tool.result_limit),
                                  summary=summary, ok=True)
            if tool.writes:
                events.record_action(db, tool, data['args'], data['reason'], value, 'approved')
        db.commit()


def _finish_unrecorded(ctx, handle, card_id, data, tool, value, error, secrets, exc):
    """_finish failed after the tool ran (or failed): never leave the card running. The card and its paired tool row
    say what happened; the action's trace is tried on its own."""
    late = handle.stop.is_set()
    try:
        with handle.lock, ctx.Session() as db:
            card = db.get(AssistantMessage, card_id)
            if card is not None:
                if error is not None:
                    _result(db, card, error, 'failed', kind='late' if late else 'text')
                else:
                    _result(db, card, scrub(RECORD_FAILED.format(kind=type(exc).__name__), secrets), 'ran', kind='late' if late else 'text')
            db.commit()
        if error is None and tool.writes:
            with handle.lock, ctx.Session() as db:
                events.record_action(db, tool, data['args'], data['reason'], value, 'approved')
                db.commit()
    except Exception as again:
        logger.error('assistant could not settle a card run: %s', scrubbed_traceback(again, secrets))
