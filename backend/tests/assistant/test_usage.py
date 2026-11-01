import pytest
from sqlalchemy import select

from app.assistant.store import add_message, clear
from app.assistant.usage import assistant_usage
from app.db.models import Project
from app.db.session import open_db


@pytest.fixture
def db(tmp_path):
    with open_db(tmp_path / 'project.sqlite')() as session:
        session.add(Project(id='p', title='P', game_path='g'))
        session.commit()
        yield session


def _two_rows(db):
    add_message(db, 'assistant', text='a', tokens_in=100, tokens_out=20, cost=0.01, model='a')
    add_message(db, 'assistant', text='b', tokens_in=50, tokens_out=10, model='b')
    add_message(db, 'user', text='u')
    add_message(db, 'assistant', text='no usage')
    db.commit()


def test_assistant_usage_adds_live_rows_to_the_archive(db):
    _two_rows(db)
    assert assistant_usage(db) == {'calls': 2, 'tokens_in': 150, 'tokens_out': 30, 'cost': 0.01, 'models': ['a', 'b']}


def test_clear_folds_usage_into_the_project_and_total_is_unchanged(db):
    _two_rows(db)
    before = assistant_usage(db)
    assert clear(db) == 4
    db.commit()
    assert assistant_usage(db) == before
    add_message(db, 'assistant', text='c', tokens_in=10, tokens_out=5, cost=0.02, model='c')
    db.commit()
    assert clear(db) == 1
    db.commit()
    assert assistant_usage(db) == {'calls': 3, 'tokens_in': 160, 'tokens_out': 35, 'cost': pytest.approx(0.03), 'models': ['a', 'b', 'c']}


def test_assistant_usage_with_no_cost_anywhere_is_none(db):
    add_message(db, 'assistant', text='x', tokens_in=5, tokens_out=1, model='m')
    db.commit()
    clear(db)
    db.commit()
    assert assistant_usage(db)['cost'] is None
    assert db.scalars(select(Project)).one().assistant_usage['cost'] is None
