from sqlalchemy import func

from app.api import characters, glossary, projects, setup, vndb
from app.assistant.tools.base import AppRequest, CardText, ToolError, ToolResult, action_tool, bounded_id as _id, build_body, call_route, started
from app.db.models import Character, GlossaryEntry, Project, Proposal
from app.proposals import OPEN_STATUSES

_BASE = '/api/projects/{slug}'


def _properties(model):
    """A model's JSON schema properties without the optional-null variant, title and default, so a patch tool's
    arguments are the route's own fields and cannot drift from them."""
    out = {}
    for name, prop in model.model_json_schema()['properties'].items():
        variant = next(v for v in prop.get('anyOf', [prop]) if v.get('type') != 'null')
        out[name] = {key: value for key, value in variant.items() if key not in ('title', 'default')}
    return out


def _fields_text(body):
    return ', '.join(f'{key}={value!r}'[:80] for key, value in body.model_dump(exclude_unset=True).items())


def _patch(model, args, id_key):
    fields = {key: value for key, value in args.items() if key not in ('reason', id_key)}
    if not fields:
        raise ToolError('422: nothing to change')
    return _id(args[id_key], id_key), build_body(model, fields)


def _found(db, model, row_id, what):
    row = db.get(model, row_id)
    if row is None:
        raise ToolError(f'404: {what} not found')
    return row


def _not_family_name(db, proposal_id):
    """Family names are settled by the owner on the Characters tab; a missing proposal is left to the route's 404."""
    proposal = db.get(Proposal, proposal_id)
    if proposal is not None and proposal.kind == 'family_name':
        raise ToolError('family name proposals are settled on the Characters tab')


def _checked_id(env, args):
    proposal_id = _id(args['proposal_id'], 'proposal_id')
    with env.ctx.Session() as db:
        _not_family_name(db, proposal_id)
    return proposal_id


def _proposal_body(args):
    return build_body(setup.ProposalEditIn, args['edits']) if 'edits' in args else None


def _proposal_label(db, args):
    proposal = _found(db, Proposal, _id(args['proposal_id'], 'proposal_id'), 'proposal')
    _not_family_name(db, proposal.id)  # no approval card for what the tool would refuse
    return f'{proposal.kind} proposal {proposal.id}: {proposal.key}'


def _proposal_result(data, past):
    return ToolResult(f"{past} {data['kind']} proposal {data['id']}: {data['key']}",
                      {key: data[key] for key in ('id', 'kind', 'key', 'status')})


def _name_speakers(env, args):
    return started('name speakers', call_route(setup.start_name_speakers, request=AppRequest(env.app), ctx=env.ctx))


def _accept(env, args):
    proposal_id = _checked_id(env, args)
    data = call_route(setup.accept_proposal, proposal_id=proposal_id, body=_proposal_body(args), ctx=env.ctx)
    return _proposal_result(data, 'Accepted')


def _describe_accept(db, args):
    body = _proposal_body(args)
    edits = _fields_text(body) if body else ''
    return CardText(f'Accept {_proposal_label(db, args)}' + (f', with edits: {edits}' if edits else ''))


def _reject(env, args):
    proposal_id = _checked_id(env, args)
    return _proposal_result(call_route(setup.reject_proposal, proposal_id=proposal_id, ctx=env.ctx), 'Rejected')


def _restore(env, args):
    proposal_id = _checked_id(env, args)
    return _proposal_result(call_route(setup.restore_proposal, proposal_id=proposal_id, ctx=env.ctx), 'Restored')


def _rollback(env, args):
    return _proposal_result(call_route(setup.rollback_proposal, proposal_id=_checked_id(env, args), ctx=env.ctx), 'Rolled back')


def _pending(db, *kinds, statuses=('pending',)):
    count = db.query(func.count(Proposal.id)).filter(Proposal.status.in_(statuses))
    return (count.filter(Proposal.kind.in_(kinds)) if kinds else count).scalar()


def _accept_all(env, args):
    data = call_route(setup.accept_all_proposals, ctx=env.ctx)
    return ToolResult(f"Accepted {data['accepted']} proposals, skipped {data['skipped']}", data)


def _reject_remaining(env, args):
    data = call_route(setup.reject_remaining_proposals, ctx=env.ctx)
    return ToolResult(f"Rejected {data['rejected']} proposals", data)


def _add_entry(env, args):
    body = build_body(glossary.GlossaryBody, {key: value for key, value in args.items() if key != 'reason'})
    data = call_route(glossary.create_entry, body=body, ctx=env.ctx)
    return ToolResult(f"Added glossary entry {data['id']}: {data['source_term']} -> {data['target_term']}", data)


def _describe_add(db, args):
    body = build_body(glossary.GlossaryBody, {key: value for key, value in args.items() if key != 'reason'})
    return CardText(f'Add glossary entry: {body.source_term} -> {body.target_term} ({body.category})')


def _entry_label(entry):
    return f'{entry.id}: {entry.source_term} -> {entry.target_term}'


def _edit_entry(env, args):
    entry_id, body = _patch(glossary.GlossaryPatch, args, 'entry_id')
    data = call_route(glossary.edit_entry, entry_id=entry_id, body=body, ctx=env.ctx)
    return ToolResult(f"Edited glossary entry {entry_id}: {data['source_term']} -> {data['target_term']}", data)


def _describe_edit_entry(db, args):
    entry_id, body = _patch(glossary.GlossaryPatch, args, 'entry_id')
    entry = _found(db, GlossaryEntry, entry_id, 'glossary entry')
    return CardText(f'Edit glossary entry {entry.id} ({entry.source_term} -> {entry.target_term}): {_fields_text(body)}')


def _delete_entry(env, args):
    entry_id = _id(args['entry_id'], 'entry_id')
    call_route(glossary.delete_entry, entry_id=entry_id, ctx=env.ctx)
    return ToolResult(f'Deleted glossary entry {entry_id}', {'deleted': entry_id})


def _describe_delete_entry(db, args):
    entry = _found(db, GlossaryEntry, _id(args['entry_id'], 'entry_id'), 'glossary entry')
    return CardText(f'Delete glossary entry {_entry_label(entry)}')


def _character_body(args):
    return build_body(characters.CharacterBody, {key: value for key, value in args.items() if key != 'reason'})


def _add_character(env, args):
    data = call_route(characters.create_character, body=_character_body(args), ctx=env.ctx)
    return ToolResult(f"Added character {data['id']}: {data['name_jp']}", data)


def _describe_add_character(db, args):
    body = _character_body(args)
    return CardText(f'Add character {body.name_jp}' + (f' ({body.name_en})' if body.name_en else ''))


def _style_text(args):
    text = args.get('text')
    if not isinstance(text, str) or not text.strip():
        raise ToolError('422: text must not be empty')
    return text.strip()


def _edit_style_guide(env, args):
    text = _style_text(args)
    call_route(projects.update, body=projects.ProjectPatch(style_guide=text, style_guide_source='assistant'), ctx=env.ctx)
    return ToolResult(f'Saved the style guide ({len(text)} characters)', {'characters': len(text)})


def _describe_style_guide(db, args):
    text = _style_text(args)
    held = db.query(Project).one().style_guide or ''
    return CardText(f'Replace the style guide ({len(held)} -> {len(text)} characters)')


def _character_patch(args):
    if 'update_rows' in args:  # glossary rows follow a rename only from the owner's character form
        raise ToolError('422: unknown field: update_rows')
    return _patch(characters.CharacterPatch, args, 'character_id')


def _edit_character(env, args):
    character_id, body = _character_patch(args)
    data = call_route(characters.edit_character, character_id=character_id, body=body, ctx=env.ctx)
    return ToolResult(f"Edited character {character_id}: {data['name_jp']}", data)


def _describe_edit_character(db, args):
    character_id, body = _character_patch(args)
    character = _found(db, Character, character_id, 'character')
    name = f'{character.name_jp} / {character.name_en}' if character.name_en else character.name_jp
    return CardText(f'Edit character {character.id} ({name}): {_fields_text(body)}')


def _import_body(args):
    body = build_body(vndb.ImportBody, {key: value for key, value in args.items() if key == 'vndb_id'})
    if 'vndb_id' in args and body.vndb_id is None:
        raise ToolError('422: invalid vndb_id')
    return body


def _vndb_import(env, args):
    data = call_route(vndb.import_novel, body=_import_body(args), ctx=env.ctx)
    return ToolResult(f"Imported characters from VNDB {data['vndb_id']}: {data['added']} added, {data['updated']} updated", data)


def _describe_import(db, args):
    vndb_id = _import_body(args).vndb_id
    if vndb_id:
        return CardText(f'Import characters from VNDB {vndb_id}')
    linked = db.query(Project).one().vndb_id
    return CardText(f'Import characters from VNDB {linked} (the linked novel)' if linked else 'Import characters from VNDB (no novel is linked)')


def _tool(*args, **kwargs):
    return action_tool('setup_names', *args, **kwargs)


def _patch_properties(model, id_key, what, leave_out=()):
    properties = {name: prop for name, prop in _properties(model).items() if name not in leave_out}
    return {id_key: {'type': 'integer', 'description': f'The {what} id'}, **properties}


def setup_names_tools():
    glossary_body = glossary.GlossaryBody.model_json_schema()
    return [
        _tool('name_speakers', 'Name speakers', 'Start a run that names speaker tags no character holds; it returns at once with the run id',
              _name_speakers, ('POST', f'{_BASE}/name-speakers')),
        _tool('accept_proposal', 'Accept proposal', 'Accept one setup proposal, with optional edits; a glossary proposal writes the glossary entry and re-checks lines',
              _accept, ('POST', f'{_BASE}/proposals/{{proposal_id}}/accept'),
              {'proposal_id': {'type': 'integer'}, 'edits': {'type': 'object', 'properties': {k: v for k, v in _properties(setup.ProposalEditIn).items() if k != 'family_en'}, 'additionalProperties': False}},
              ('proposal_id',), describe=_describe_accept),
        _tool('reject_proposal', 'Reject proposal', 'Reject one pending setup proposal', _reject, ('POST', f'{_BASE}/proposals/{{proposal_id}}/reject'),
              {'proposal_id': {'type': 'integer'}}, ('proposal_id',),
              describe=lambda db, args: CardText(f'Reject {_proposal_label(db, args)}')),
        _tool('restore_proposal', 'Restore proposal', 'Put one rejected setup proposal back to pending', _restore,
              ('POST', f'{_BASE}/proposals/{{proposal_id}}/restore'), {'proposal_id': {'type': 'integer'}}, ('proposal_id',),
              describe=lambda db, args: CardText(f'Restore {_proposal_label(db, args)}')),
        _tool('rollback_proposal', 'Roll back proposal',
              'Undo what accepting one setup proposal wrote (glossary entry, speaking style or new character, style guide) and put it '
              'back to pending; refused when that was edited since', _rollback,
              ('POST', f'{_BASE}/proposals/{{proposal_id}}/rollback'), {'proposal_id': {'type': 'integer'}}, ('proposal_id',),
              describe=lambda db, args: CardText(f'Roll back {_proposal_label(db, args)}')),
        _tool('accept_all_proposals', 'Accept all proposals', 'Accept every pending glossary and character proposal; the style guide proposal and person names are left (person names wait on the Characters tab)',
              _accept_all, ('POST', f'{_BASE}/proposals/accept-all'),
              describe=lambda db, args: CardText(f"Accept all pending glossary and character proposals ({_pending(db, 'glossary', 'character')})")),
        _tool('reject_remaining_proposals', 'Reject remaining proposals', 'Reject every pending proposal of every kind except person names, which wait on the Characters tab',
              _reject_remaining, ('POST', f'{_BASE}/proposals/reject-remaining'),
              describe=lambda db, args: CardText(f'Reject all {_pending(db, statuses=OPEN_STATUSES)} pending proposals')),
        _tool('add_glossary_entry', 'Add glossary entry', 'Add a glossary entry; the source term must not already be in the glossary',
              _add_entry, ('POST', f'{_BASE}/glossary'), _properties(glossary.GlossaryBody), glossary_body['required'], describe=_describe_add),
        _tool('edit_glossary_entry', 'Edit glossary entry', 'Change the given fields of a glossary entry; the others stay',
              _edit_entry, ('PATCH', f'{_BASE}/glossary/{{entry_id}}'), _patch_properties(glossary.GlossaryPatch, 'entry_id', 'glossary entry'),
              ('entry_id',), describe=_describe_edit_entry),
        _tool('delete_glossary_entry', 'Delete glossary entry', 'Delete a glossary entry', _delete_entry, ('DELETE', f'{_BASE}/glossary/{{entry_id}}'),
              {'entry_id': {'type': 'integer'}}, ('entry_id',), describe=_describe_delete_entry),
        _tool('add_character', 'Add character', 'Add a character; name_jp is the speaker tag it holds, and must not be held by another',
              _add_character, ('POST', f'{_BASE}/characters'), _properties(characters.CharacterBody),
              characters.CharacterBody.model_json_schema()['required'], describe=_describe_add_character),
        _tool('edit_style_guide', 'Edit style guide',
              'Replace the whole style guide with text (read it first with get_style_guide and send it back with the change)',
              _edit_style_guide, ('PATCH', _BASE), {'text': {'type': 'string', 'description': 'The full new style guide'}}, ('text',),
              describe=_describe_style_guide),
        _tool('edit_character', 'Edit character', 'Change the given fields of a character; the others stay',
              _edit_character, ('PATCH', f'{_BASE}/characters/{{character_id}}'), _patch_properties(characters.CharacterPatch, 'character_id', 'character', ('update_rows',)),
              ('character_id',), describe=_describe_edit_character),
        _tool('vndb_import', 'Import from VNDB', "Import characters from VNDB for the given novel id, or the project's linked novel",
              _vndb_import, ('POST', f'{_BASE}/vndb/import'), _properties(vndb.ImportBody), describe=_describe_import),
    ]
