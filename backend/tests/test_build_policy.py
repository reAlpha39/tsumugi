from datetime import UTC, datetime

from app.build_policy import build_policy_matches, write_build_policy


def test_record_matches_mapping_context_and_timestamp(tmp_path):
    built_at = datetime.now(UTC)
    mapping = {"私": "first_person"}
    context = ((('a', 'b'),), (('x', ('y',)),))
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at)
    write_build_policy(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at)
    assert build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at)
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping={}, masking_context=(), built_at=built_at)
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping={"other": "first_person"}, masking_context=context, built_at=built_at)
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at.replace(year=2020))
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=(), built_at=built_at)
    assert not build_policy_matches(tmp_path, engine="other", mapping=mapping, masking_context=context, built_at=built_at)
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=None)


def test_legacy_and_malformed_records(tmp_path):
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=None)
    assert build_policy_matches(tmp_path, **kwargs)
    (tmp_path / "semantic-policy.json").write_text("invalid")
    assert not build_policy_matches(tmp_path, **kwargs)
