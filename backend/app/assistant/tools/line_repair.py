from app.api import lines, qc
from app.assistant.tools.base import CardText, ToolError, ToolResult, action_tool, bounded_id as _id, build_body, call_route, checked_snapshot, line_snapshot
from app.db.models import Line
from app.qc.punctuation import to_ascii

_BASE = '/api/projects/{slug}'
_LINE_ID = {'line_id': {'type': 'integer', 'description': 'The line id'}}


def _shown(text):
    return 'no translation' if not text else repr(text if len(text) <= 160 else text[:160] + '...')


def _current(db, args):
    line_id = _id(args['line_id'], 'line_id')
    line = db.get(Line, line_id)
    if line is None:
        raise ToolError('404: line not found')
    return line


def _expect(env, line_id):
    """The line's state the write must still find. The engine and the card hand over a server-taken snapshot; if
    there is none, take it here, before any runner call."""
    if env.approval_snapshot is not None:
        return checked_snapshot(env.approval_snapshot)
    with env.ctx.Session() as db:
        line = db.get(Line, line_id)
        return None if line is None else line_snapshot(line)


def _outcome(line, **extra):
    return {'line_id': line['id'], 'status': line['status'], 'qc_status': line['qc_status'],
            'translation': (line['translation'] or '')[:400], **extra}


def _retranslate(env, args):
    line_id = _id(args['line_id'], 'line_id')
    line = call_route(lines.retranslate_line, line_id=line_id, app=env.app, ctx=env.ctx, expect=_expect(env, line_id))
    return ToolResult(f'Re-translated line #{line_id}', _outcome(line), line_ids=(line_id,))


def _autofix(env, args):
    line_id = _id(args['line_id'], 'line_id')
    data = call_route(lines.autofix_line, line_id=line_id, app=env.app, ctx=env.ctx, expect=_expect(env, line_id))
    return ToolResult(f"Auto-fix of line #{line_id}: {data['outcome']}. {data['note']}",
                      _outcome(data['line'], outcome=data['outcome'], note=(data['note'] or '')[:400]), line_ids=(line_id,))


def _fix_punctuation(env, args):
    line_id = _id(args['line_id'], 'line_id')
    line = call_route(qc.fix_punctuation_line, line_id=line_id, ctx=env.ctx, expect=_expect(env, line_id))
    return ToolResult(f'Fixed punctuation on line #{line_id}', _outcome(line), line_ids=(line_id,))


def _dismiss_body(args):
    return build_body(qc.QCIssueDismiss, {key: value for key, value in args.items() if key in ('rule', 'key')})


def _dismiss(env, args):
    line_id = _id(args['line_id'], 'line_id')
    line = call_route(qc.dismiss_issue, line_id=line_id, body=_dismiss_body(args), ctx=env.ctx)
    return ToolResult(f'Dismissed QC issue on line #{line_id}', _outcome(line), line_ids=(line_id,))


def _describe_retranslate(db, args):
    line = _current(db, args)
    return CardText(f'Re-translate line #{line.id} (now {line.status}: {_shown(line.translation)})')


def _describe_autofix(db, args):
    line = _current(db, args)
    return CardText(f'Auto-fix line #{line.id} (now {line.status}: {_shown(line.translation)})')


def _describe_punctuation(db, args):
    line = _current(db, args)
    fixed = to_ascii(line.translation)[1] if line.translation else []
    return CardText(f"Fix punctuation on line #{line.id} (now {line.status}: {_shown(line.translation)}); changes: {', '.join(fixed) or 'none'}"[:400])


def _describe_dismiss(db, args):
    line = _current(db, args)
    body = _dismiss_body(args)
    what = f'{body.rule}:{body.key}' if body.key else body.rule
    return CardText(f'Dismiss QC issue {what[:80]} on line #{line.id} (now {line.status}: {_shown(line.translation)})')


def _tool(*args, **kwargs):
    return action_tool('line_repair', *args, **kwargs)


def line_repair_tools():
    return [
        _tool('retranslate_line', 'Re-translate line', 'Send one line through the draft runner again and replace its translation; waits for the runner',
              _retranslate, ('POST', f'{_BASE}/lines/{{line_id}}/retranslate'), _LINE_ID, ('line_id',), describe=_describe_retranslate, protects_person_lines=True),
        _tool('autofix_line', 'Auto-fix line', 'Send one line with an open QC issue through the auto-fix runner; the result says whether it was fixed or kept',
              _autofix, ('POST', f'{_BASE}/lines/{{line_id}}/autofix'), _LINE_ID, ('line_id',), describe=_describe_autofix, protects_person_lines=True),
        _tool('fix_punctuation', 'Fix punctuation', 'Replace full-width punctuation in one line with ASCII',
              _fix_punctuation, ('POST', f'{_BASE}/lines/{{line_id}}/qc/fix-punctuation'), _LINE_ID, ('line_id',), describe=_describe_punctuation, protects_person_lines=True),
        _tool('dismiss_qc_issue', 'Dismiss QC issue', 'Dismiss one warning on a line (an error cannot be dismissed); the text is unchanged',
              _dismiss, ('POST', f'{_BASE}/lines/{{line_id}}/qc/dismiss'),
              {**_LINE_ID, 'rule': {'type': 'string'}, 'key': {'type': 'string', 'description': 'Needed for a glossary issue: the entry key'}},
              ('line_id', 'rule'), describe=_describe_dismiss),
    ]
