import pytest

from app.core.config import Settings
from app.db.models import Project
from app.db.session import open_db


@pytest.fixture
def db(tmp_path):
    with open_db(tmp_path / 'project.sqlite')() as session:
        yield session


def test_messages_round_trip_in_order(db):
    from app.assistant.store import add_message, history
    a = add_message(db, 'user', text='hello', context={'line_id': 3})
    b = add_message(db, 'assistant', tool_calls=[{'id': 'c1', 'name': 'find', 'args': {}}])
    add_message(db, 'tool', tool_call_id='c1', tool_name='find', result={'count': 1}, summary='Found one', ok=True)
    db.commit()
    db.expire_all()
    rows = history(db)
    assert [m.id for m in rows] == [a.id, b.id, b.id + 1]
    assert rows[0].context == {'line_id': 3}
    assert rows[1].tool_calls == [{'id': 'c1', 'name': 'find', 'args': {}}]
    assert rows[2].result == {'count': 1}
    assert rows[0].kind == 'text'


def test_pending_card_found_and_cleared_when_answered(db):
    from app.assistant.store import add_message, pending_card
    assert pending_card(db) is None
    card = add_message(db, 'card', card={'state': 'pending'})
    assert pending_card(db).id == card.id
    card.card['state'] = 'ran'
    db.flush()
    assert pending_card(db) is None


def test_effective_mode_follows_default_until_set():
    from app.assistant.store import effective_mode
    project = Project(assistant_mode=None)
    settings = Settings()
    assert effective_mode(project, settings) == 'approval'
    settings.assistant.default_mode = 'yolo'
    assert effective_mode(project, settings) == 'yolo'
    project.assistant_mode = 'approval'
    assert effective_mode(project, settings) == 'approval'
    project.assistant_mode = 'yolo'
    assert effective_mode(project, Settings()) == 'yolo'


def test_settle_interrupted_after_unanswered_user_row(db):
    from app.assistant.store import add_message, history, settle_interrupted
    assert not settle_interrupted(db)
    add_message(db, 'user', text='hello')
    assert settle_interrupted(db)
    assert (history(db)[-1].role, history(db)[-1].kind, history(db)[-1].text) == (
        'assistant', 'error', 'The server restarted during this turn. Send your message again.')
    assert not settle_interrupted(db)


def test_settle_interrupted_after_tool_row(db):
    from app.assistant.store import add_message, history, settle_interrupted
    add_message(db, 'assistant', tool_calls=[])
    add_message(db, 'tool', result={})
    assert settle_interrupted(db)
    assert history(db)[-1].kind == 'error'


def test_settle_interrupted_after_tool_call_step_with_no_result(db):
    from app.assistant.store import add_message, history, settle_interrupted
    add_message(db, 'user', text='hello')
    add_message(db, 'assistant', tool_calls=[{'id': 'c1', 'name': 'retranslate_line', 'args': {}}])
    assert settle_interrupted(db)
    last = history(db)[-1]
    assert (last.role, last.kind) == ('assistant', 'error')
    assert 'may or may not have run' in last.text
    assert not settle_interrupted(db)


def test_settle_interrupted_when_a_later_call_of_the_step_has_no_result(db):
    from app.assistant.store import add_message, history, settle_interrupted
    add_message(db, 'user', text='hello')
    add_message(db, 'assistant', tool_calls=[{'id': 'c1', 'name': 'a', 'args': {}}, {'id': 'c2', 'name': 'b', 'args': {}}])
    add_message(db, 'tool', tool_call_id='c1', result={})
    assert settle_interrupted(db)
    assert 'may or may not have run' in history(db)[-1].text


def test_a_stopped_note_after_the_step_is_not_an_interruption(db):
    from app.assistant.store import add_message, history, settle_interrupted
    add_message(db, 'user', text='hello')
    add_message(db, 'assistant', tool_calls=[{'id': 'c1', 'name': 'a', 'args': {}}])
    add_message(db, 'assistant', kind='note', text='Stopped.')
    add_message(db, 'tool', kind='late', tool_call_id='c1', result={})
    assert not settle_interrupted(db)
    assert history(db)[-1].kind == 'late'


def test_settle_interrupted_leaves_a_pending_card_alone(db):
    from app.assistant.store import add_message, history, settle_interrupted
    add_message(db, 'user', text='hello')
    add_message(db, 'card', card={'state': 'pending'})
    assert not settle_interrupted(db)
    assert len(history(db)) == 2


def test_settle_interrupted_leaves_a_finished_turn_alone(db):
    from app.assistant.store import add_message, settle_interrupted
    add_message(db, 'user', text='hello')
    add_message(db, 'tool', result={})
    add_message(db, 'assistant', text='done')
    assert not settle_interrupted(db)


def test_clear_deletes_all_rows(db):
    from app.assistant.store import add_message, clear, history
    add_message(db, 'user', text='hello')
    add_message(db, 'assistant', text='hello')
    assert clear(db) == 2
    assert history(db) == []
    assert clear(db) == 0


def test_message_out_omits_result_and_has_no_secret_fields(db):
    from app.assistant.store import add_message, message_out
    m = add_message(db, 'tool', tool_call_id='c1', tool_name='find', result={'private': 'hidden'}, summary='Found', ok=True,
                    tokens_in=10, tokens_out=5, cost=0.1, model='example')
    out = message_out(m)
    assert set(out) == {'id', 'label', 'role', 'kind', 'text', 'tool_calls', 'card', 'context', 'summary', 'ok', 'tool',
                        'tool_call_id', 'tokens_in', 'tokens_out', 'cost', 'model', 'created_at'}
    assert out['tool'] == 'find' and out['tool_call_id'] == 'c1'
    assert out['summary'] == 'Found' and out['ok'] is True
    assert 'hidden' not in str(out)


def test_message_out_carries_the_label_it_is_given(db):
    from app.assistant.store import add_message, message_out
    row = add_message(db, 'user', text='hi')
    assert message_out(row)['label'] is None
    assert message_out(row, 'Search lines')['label'] == 'Search lines'
