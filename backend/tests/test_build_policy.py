from datetime import UTC, datetime

from app.build_policy import build_policy_matches, write_build_policy


def test_record_matches_mapping_context_and_timestamp(tmp_path):
    built_at = datetime.now(UTC)
    mapping = {"私": "first_person"}
    context = ((('a', 'b'),), (('x', ('y',)),))
    assert not build_policy_matches(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at)
    write_build_policy(tmp_path, engine="hibiki", mapping=mapping, masking_context=context, built_at=built_at, errors_left_out=0, font_lowered=0)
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


def test_the_record_keeps_errors_left_out_and_still_matches(tmp_path):
    from app.build_policy import read_errors_left_out
    built_at = datetime.now(UTC)
    kwargs = dict(engine="hibiki", mapping={"私": "first_person"}, masking_context=(), built_at=built_at)
    write_build_policy(tmp_path, errors_left_out=3, font_lowered=0, **kwargs)
    assert read_errors_left_out(tmp_path) == 3
    assert build_policy_matches(tmp_path, **kwargs)


def test_an_old_record_has_no_errors_left_out(tmp_path):
    import json
    from app.build_policy import POLICY_FILE, read_errors_left_out
    built_at = datetime.now(UTC)
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=built_at)
    write_build_policy(tmp_path, errors_left_out=0, font_lowered=0, **kwargs)
    path = tmp_path / POLICY_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    del record["errors_left_out"]
    path.write_text(json.dumps(record), encoding="utf-8")
    assert read_errors_left_out(tmp_path) is None
    assert build_policy_matches(tmp_path, **kwargs)
    assert read_errors_left_out(tmp_path / "missing") is None


def test_the_record_keeps_font_lowered_and_still_matches(tmp_path):
    from app.build_policy import read_font_lowered
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=datetime.now(UTC))
    write_build_policy(tmp_path, errors_left_out=0, font_lowered=4, **kwargs)
    assert read_font_lowered(tmp_path) == 4
    assert build_policy_matches(tmp_path, **kwargs)


def test_an_old_record_has_no_font_lowered_and_still_matches(tmp_path):
    import json

    from app.build_policy import POLICY_FILE, read_font_lowered
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=datetime.now(UTC))
    write_build_policy(tmp_path, errors_left_out=0, font_lowered=0, **kwargs)
    path = tmp_path / POLICY_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    del record["font_lowered"]
    path.write_text(json.dumps(record), encoding="utf-8")
    assert read_font_lowered(tmp_path) is None and read_font_lowered(tmp_path / "missing") is None
    assert build_policy_matches(tmp_path, **kwargs)


def test_the_record_keeps_the_export_digest_and_still_matches(tmp_path):
    from app.build_policy import read_export_digest
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=datetime.now(UTC))
    write_build_policy(tmp_path, errors_left_out=0, font_lowered=0, export_digest="abc", **kwargs)
    assert read_export_digest(tmp_path) == "abc"
    assert build_policy_matches(tmp_path, **kwargs)


def test_an_old_record_has_no_export_digest(tmp_path):
    from app.build_policy import read_export_digest
    kwargs = dict(engine="hibiki", mapping={}, masking_context=(), built_at=datetime.now(UTC))
    write_build_policy(tmp_path, errors_left_out=0, font_lowered=0, **kwargs)
    assert read_export_digest(tmp_path) is None and read_export_digest(tmp_path / "missing") is None
    assert build_policy_matches(tmp_path, **kwargs)
