from app.api import lines
from app.assistant.tools.base import CardText, ToolError, ToolResult, action_tool, bounded_id as _id, build_body, call_route, checked_snapshot
from app.db.models import Line, Project
from app.projects import parser_config

ASSISTANT_EDIT_NOTE = "Edited with the assistant. Reason: {reason}"
_BASE = '/api/projects/{slug}'
_LINE_ID = {'line_id': {'type': 'integer', 'description': 'The line id'}}
_TEXT = {'translation': {'type': 'string', 'description': 'The new English text; an empty text clears the translation'}}


def _expect(env):
    """The state the owner saw on the card; the route refuses the write if the line moved since."""
    return checked_snapshot(env.approval_snapshot)


def _outcome(line):
    return {'line_id': line['id'], 'status': line['status'], 'qc_status': line['qc_status'],
            'translation': (line['translation'] or '')[:400]}


def _edit(env, args):
    line_id = _id(args['line_id'], 'line_id')
    body = build_body(lines.LineEdit, {'translation': args['translation']})
    note = ASSISTANT_EDIT_NOTE.format(reason=args['reason'])
    line = call_route(lines.edit_line_text, ctx=env.ctx, line_id=line_id, translation=body.translation, note=note, expect=_expect(env))
    return ToolResult(f'Edited line #{line_id}', _outcome(line), line_ids=(line_id,))


def _approve(env, args):
    line_id = _id(args['line_id'], 'line_id')
    line = call_route(lines.approve_line, ctx=env.ctx, line_id=line_id, expect=_expect(env))
    return ToolResult(f'Approved line #{line_id}', _outcome(line), line_ids=(line_id,))


def _describe_edit(db, args):
    line_id = _id(args['line_id'], 'line_id')
    proposed = build_body(lines.LineEdit, {'translation': args['translation']}).translation
    line = db.get(Line, line_id)
    if line is None:
        raise ToolError('404: line not found')
    project = db.query(Project).one()  # one project per database
    source, current = lines._views(line, parser_config(project), project.engine)
    return CardText(f'Edit line #{line.id} (now {line.status})', diff={'japanese': source, 'current': current, 'proposed': proposed})


def _describe_approve(db, args):
    line = db.get(Line, _id(args['line_id'], 'line_id'))
    if line is None:
        raise ToolError('404: line not found')
    return CardText(f'Approve line #{line.id} (now {line.status}): {line.translation or "no translation"}'[:400])


def line_edit_tools():
    return [
        action_tool('line_edit', 'edit_line', 'Edit line', 'Write the owner\'s final English text for one line; it counts as a human edit and the line is marked Edited',
                    _edit, ('PATCH', f'{_BASE}/lines/{{line_id}}'), {**_LINE_ID, **_TEXT}, ('line_id', 'translation'),
                    describe=_describe_edit, ask='always'),
        action_tool('line_edit', 'approve_line', 'Approve line', 'Mark one translated line approved',
                    _approve, ('POST', f'{_BASE}/lines/{{line_id}}/approve'), _LINE_ID, ('line_id',),
                    describe=_describe_approve, ask='always'),
    ]
