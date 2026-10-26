import pytest
from sqlalchemy.exc import IntegrityError

from app.db.models import Proposal


def test_proposal_defaults_and_unique_key(db):  # test_proposal_model.py
    db.add(Proposal(kind="glossary", key="秤事"))
    db.flush()
    row = db.query(Proposal).one()
    assert (row.status, row.note, row.payload, row.job_id) == ("pending", "", {}, None)
    db.add(Proposal(kind="glossary", key="秤事"))
    with pytest.raises(IntegrityError):
        db.flush()
