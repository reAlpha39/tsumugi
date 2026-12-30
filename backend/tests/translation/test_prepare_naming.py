from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, JobEvent, Project, Proposal
from app.proposals import accept
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.fakes import PrepareRunner
from tests.prepare_helpers import (
    add_character,
    add_speaker_lines,
    by_kind,
    proposals,
    rows_for,
    run_prepare_job,
    stop_running,
)


def scan_runner(**naming):
    return PrepareRunner(by_kind(), **naming)


def characters(ctx):
    with ctx.Session() as db:
        return {c.name_jp: c for c in db.query(Character).all()}


def events(ctx, job_id):
    with ctx.Session() as db:
        return db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id).all()


def test_the_scan_names_an_unnamed_speaker_before_proposing(project_ctx):
    runner = scan_runner(names={1: "Souma"})
    job = run_prepare_job(project_ctx, [], runner, setup=lambda db: add_speaker_lines(db, "創眞", 30))

    made = characters(project_ctx)["創眞"]
    assert (made.name_en, made.auto_named, job.status) == ("Souma", True, "done")
    assert not [p for p in proposals(project_ctx, "character").values() if p.payload["is_new"]]


def test_a_glossary_key_speaker_is_named_from_the_glossary_in_the_scan(project_ctx):
    def setup(db):
        db.add(GlossaryEntry(source_term="一登", target_term="Ichito"))
        add_speaker_lines(db, "一登", 30)

    runner = scan_runner()
    run_prepare_job(project_ctx, [], runner, setup=setup)

    assert characters(project_ctx)["一登"].name_en == "Ichito"
    assert runner.naming_requests == []


def test_a_failed_naming_call_keeps_the_scan_going(project_ctx):
    runner = scan_runner(naming_error=RunnerError("HTTP 500: down", reason="500"))
    job = run_prepare_job(project_ctx, rows_for(2), runner, setup=lambda db: add_speaker_lines(db, "創眞", 30))

    assert job.status == "done" and "創眞" not in characters(project_ctx)
    warnings = [e.message for e in events(project_ctx, job.id) if e.kind == "warning"]
    assert any("Could not name 1 speaker" in m and "HTTP 500: down" in m for m in warnings)
    assert proposals(project_ctx, "glossary")  # the glossary batches still ran


def test_no_naming_call_when_every_speaker_has_a_character(project_ctx):
    def setup(db):
        add_character(db, "創眞", name_en="Souma")
        add_speaker_lines(db, "創眞", 30)
        resolve_speakers(db)

    runner = scan_runner(names={1: "Wrong"})
    run_prepare_job(project_ctx, [], runner, setup=setup)

    assert runner.naming_requests == []
    assert characters(project_ctx)["創眞"].name_en == "Souma"


def test_a_stop_during_the_naming_call_keeps_no_character_and_asks_nothing_more(project_ctx):
    class StoppedWhileNaming(PrepareRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            stop_running(project_ctx)  # the owner presses Stop while the naming call is out
            return result

    runner = StoppedWhileNaming(by_kind(), names={1: "Souma"})
    job = run_prepare_job(project_ctx, rows_for(1), runner, setup=lambda db: add_speaker_lines(db, "創眞", 30))

    assert job.status == "cancelled" and characters(project_ctx) == {}
    assert runner.requests == []


def test_the_scan_attaches_a_name_part_speaker_to_its_character(project_ctx):
    def setup(db):
        add_character(db, "ニコラ・ケフェウス", name_en="Nicola Cepheus", gender="male", aliases=[], user_edited_fields=[])
        add_speaker_lines(db, "ニコラ", 30)

    runner = scan_runner(names={1: "Nicola"})
    job = run_prepare_job(project_ctx, [], runner, setup=setup)

    assert list(characters(project_ctx)) == ["ニコラ・ケフェウス"]
    assert characters(project_ctx)["ニコラ・ケフェウス"].aliases == ["ニコラ"]
    assert runner.naming_requests == [] and job.summary["name_part_aliases"] == 1
    assert not [p for p in proposals(project_ctx, "character").values() if p.payload["is_new"]]
    log = [e.message for e in events(project_ctx, job.id)]
    assert 'Attached "ニコラ" to ニコラ・ケフェウス (part of the name)' in log


def test_a_shared_family_name_is_left_to_naming_in_the_scan(project_ctx):
    def setup(db):
        for name in ("常坂 一登", "常坂 二乃"):
            add_character(db, name, aliases=[], user_edited_fields=[])
        add_speaker_lines(db, "常坂", 30)

    runner = scan_runner(names={1: "Tokisaka"})
    job = run_prepare_job(project_ctx, [], runner, setup=setup)

    assert characters(project_ctx)["常坂"].auto_named and len(runner.naming_requests) == 1
    assert "name_part_aliases" not in job.summary


class BatchNamer(PrepareRunner):
    """Names every label of every naming call, distinct across calls; `on_call(n)` runs after the n-th call."""

    def __init__(self, *, name=True, on_call=None, fail_on=None):
        super().__init__(by_kind())
        self.name, self.on_call, self.fail_on, self.calls = name, on_call, fail_on, 0

    def translate(self, req, on_retry=None):
        if not req.system.startswith("You name the speakers"):
            return super().translate(req, on_retry)
        self.calls += 1
        self.naming_requests.append(req)
        if self.calls == self.fail_on:
            raise RunnerError("HTTP 500: down", reason="500")
        replies = {i: Reply(f"Batch{self.calls} P{i}", None) for i in req.line_ids} if self.name else {}
        if self.on_call:
            self.on_call(self.calls)
        return RunnerResult(replies, 100, 20, 5, "fake-model")


def many_tags(count):
    def setup(db):
        for i in range(count):
            add_speaker_lines(db, f"人{i:02d}", 1)
    return setup


def naming_log(ctx, job_id):
    return [e.message for e in events(ctx, job_id) if e.message.startswith(("Naming", "Could not name"))]


def test_the_scan_names_every_tag_in_batches_of_the_cap(project_ctx):
    runner = BatchNamer()
    job = run_prepare_job(project_ctx, [], runner, setup=many_tags(85))

    assert job.status == "done" and runner.calls == 3 and len(characters(project_ctx)) == 85
    assert naming_log(project_ctx, job.id) == ["Naming 40 speakers", "Naming 40 speakers", "Naming 5 speakers"]


def test_tags_a_call_leaves_unnamed_are_not_asked_again(project_ctx):
    runner = BatchNamer(name=False)
    job = run_prepare_job(project_ctx, [], runner, setup=many_tags(85))

    assert job.status == "done" and runner.calls == 3 and characters(project_ctx) == {}
    asked = [line_id for req in runner.naming_requests for line_id in req.line_ids]
    assert len(asked) == 85


def test_the_tag_with_the_most_lines_is_asked_in_the_first_batch(project_ctx):
    def setup(db):
        many_tags(45)(db)
        add_speaker_lines(db, "リンダ", 30)

    runner = BatchNamer()
    run_prepare_job(project_ctx, [], runner, setup=setup)

    assert "リンダ" in runner.naming_requests[0].user


def test_a_stop_in_a_later_batch_keeps_the_earlier_batches(project_ctx):
    runner = BatchNamer(on_call=lambda n: n == 2 and stop_running(project_ctx))
    job = run_prepare_job(project_ctx, [], runner, setup=many_tags(85))

    assert job.status == "cancelled" and runner.calls == 2 and len(characters(project_ctx)) == 40


def test_a_failed_later_batch_keeps_the_earlier_ones_and_the_scan_goes_on(project_ctx):
    runner = BatchNamer(fail_on=2)
    job = run_prepare_job(project_ctx, rows_for(2), runner, setup=many_tags(85))

    assert job.status == "done" and runner.calls == 2 and len(characters(project_ctx)) == 40
    assert naming_log(project_ctx, job.id)[-1].startswith("Could not name 40 speakers (HTTP 500: down)")
    assert proposals(project_ctx, "glossary")


# --- names an earlier run or this one gave by itself


def siglus_cast(db):
    db.query(Project).one().engine = "siglus"
    add_character(db, "珠莉", name_en="Juri", given_en="Juri")
    add_character(db, "珠莉／少女", name_en="Juri/Girl", given_en="Juri/Girl", auto_named=True)
    add_character(db, "珠莉さん", name_en="Juri", given_en="Juri", auto_named=True)
    for tag in ("珠莉", "珠莉／少女", "珠莉さん"):
        add_speaker_lines(db, tag, 3)
    resolve_speakers(db)


def test_a_rerun_puts_the_app_s_own_names_right(project_ctx):
    runner = scan_runner(names={1: "Girl"})
    job = run_prepare_job(project_ctx, [], runner, setup=siglus_cast)

    made = characters(project_ctx)
    assert (made["珠莉／少女"].given_en, made["珠莉／少女"].speaker_en) == ("Juri", "Girl")
    assert made["珠莉さん"].name_en == "Juri-san"
    [request] = runner.naming_requests
    assert "1. 少女" in request.user and "珠莉／少女" not in request.user.partition("Labels to name")[2]
    messages = [e.message for e in events(project_ctx, job.id)]
    assert "Set the name box of 1 speaker: 珠莉／少女 → Girl" in messages

    run_prepare_job(project_ctx, [], runner)
    assert len(runner.naming_requests) == 1  # nothing is left to ask


def test_a_failed_box_call_keeps_the_names_and_the_run_going(project_ctx):
    runner = scan_runner(naming_error=RunnerError("HTTP 500: down", reason="500"))
    job = run_prepare_job(project_ctx, rows_for(2), runner, setup=siglus_cast)

    assert job.status == "done" and characters(project_ctx)["珠莉／少女"].speaker_en == ""
    assert any("Could not name the box of 1 speaker" in e.message for e in events(project_ctx, job.id) if e.kind == "warning")


def test_a_stop_during_the_box_call_writes_no_box(project_ctx):
    class StoppedWhileNaming(PrepareRunner):
        def translate(self, req, on_retry=None):
            result = super().translate(req, on_retry)
            stop_running(project_ctx)
            return result

    runner = StoppedWhileNaming(by_kind(), names={1: "Girl"})
    job = run_prepare_job(project_ctx, rows_for(2), runner, setup=siglus_cast)

    assert job.status == "cancelled" and runner.requests == []
    assert characters(project_ctx)["珠莉／少女"].speaker_en == ""


def test_the_scan_asks_the_phrase_and_a_rerun_renames_the_judge_s_entry(project_ctx):
    phrase = [("a.ks", f"星の大塔へ{i}", None) for i in range(24)]
    runner = scan_runner()
    run_prepare_job(project_ctx, phrase, runner)
    assert set(proposals(project_ctx, "glossary")) == {"星の大塔"}

    with project_ctx.Session() as db:  # as a run before this rule left it
        prop = db.query(Proposal).filter_by(kind="glossary").one()
        prop.key, prop.payload = "大塔", {**prop.payload, "judged": {"verdict": "accept"}}
        accept(db, prop)
        db.commit()
    job = run_prepare_job(project_ctx, [], runner)
    with project_ctx.Session() as db:
        assert [e.source_term for e in db.query(GlossaryEntry)] == ["星の大塔"]
    assert set(proposals(project_ctx, "glossary")) == {"星の大塔"}
    assert any('"大塔" is now "星の大塔"' in e.message for e in events(project_ctx, job.id))
