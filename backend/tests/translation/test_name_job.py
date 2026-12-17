import pytest

from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, Job, JobEvent, Line, Project, Proposal, ScriptFile
from app.translation.name_job import run_name_speakers
from app.translation.runners import RunnerError
from app.translation.speakers import MAX_SPEAKERS
from app.translation.style_scope import MIN_SPEAKER_LINES
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def seed_lines(ctx, *speakers: str | None) -> None:
    """One file of dialogue lines, one per speaker, and the sample parser config."""
    with ctx.Session() as db:
        db.get(Project, ctx.slug).parser_config = SAMPLE_CONFIG.to_dict()
        script = ScriptFile(relative_path="s.ks", source_sha256="x")
        db.add(script)
        db.flush()
        db.add_all(
            Line(file_id=script.id, ordinal=i, line_type="dialogue", speaker_raw=s, source_raw=f"話{i}", source_hash=f"h{i}")
            for i, s in enumerate(speakers)
        )
        db.commit()


def queue_job(ctx, status="queued") -> int:
    with ctx.Session() as db:
        job = Job(stage="names", status=status, runner={}, scope={}, options={"name_speakers": True}, log=[])
        db.add(job)
        db.commit()
        return job.id


def job_and_events(ctx, job_id):
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        events = db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id).all()
        db.expunge_all()
        return job, events


def characters(ctx):
    with ctx.Session() as db:
        return {c.name_jp: c for c in db.query(Character).all()}


def test_names_untagged_speakers_and_creates_characters_marked_auto_named(project_ctx):
    seed_lines(project_ctx, "少女", "？？？", "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={1: "Girl", 2: "???"}))

    made = characters(project_ctx)
    assert set(made) == {"少女", "？？？"} and made["少女"].name_en == "Girl" and made["少女"].auto_named
    with project_ctx.Session() as db:  # the resolve pass ran: both lines of the tag hold the character
        assert {line.character_id for line in db.query(Line).filter(Line.speaker_raw == "少女")} == {made["少女"].id}


def test_job_ends_done_and_logs_named_event_with_figures(project_ctx):
    seed_lines(project_ctx, "少女", "？？？")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={1: "Girl"}, drop=[2]))

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done" and job.started_at is not None and job.finished_at is not None
    assert [e.message for e in events] == ["Naming 2 speakers", "Named 1 speaker: 少女 → Girl", "Reply in 0.0 s: speaker names"]
    named = events[1]
    assert named.kind == "info" and named.stage == "names"
    assert named.data == {"names": {"少女": "Girl"}, "tokens_in": 100, "tokens_out": 20}
    reply = events[2]  # the call's usage, told apart from a draft's by `naming`
    assert (reply.kind, reply.stage) == ("reply", "names")
    assert reply.data == {"tokens_in": 100, "tokens_out": 20, "latency_ms": 5, "naming": True}
    with project_ctx.Session() as db:
        assert job.summary["figures"]["by_stage"] == {"names": {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": None}}


def test_a_reply_nobody_can_use_logs_could_not_name(project_ctx):
    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={}))

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done" and characters(project_ctx) == {}
    assert [e.message for e in events][1] == "Could not name 1 speaker (no usable reply)"


def test_a_glossary_named_tag_makes_no_call_and_a_refused_guess_is_logged(project_ctx):
    seed_lines(project_ctx, "一登", "創眞")
    with project_ctx.Session() as db:
        db.add_all([GlossaryEntry(source_term="一登", target_term="Ichito"), GlossaryEntry(source_term="創眞さん", target_term="Souma-san")])
        db.commit()
    job_id = queue_job(project_ctx)
    runner = FakeRunner(names={1: "Soma"})

    run_name_speakers(project_ctx, job_id, runner)

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done" and {c.name_en for c in characters(project_ctx).values()} == {"Ichito"}
    messages = [e.message for e in events]
    assert "Named 1 speaker: 一登 → Ichito" in messages
    assert 'Left "創眞" unnamed: name reading conflicts with 創眞さん = Souma-san' in messages


def test_every_tag_named_by_the_glossary_logs_no_reply_event(project_ctx):
    seed_lines(project_ctx, "一登")
    with project_ctx.Session() as db:
        db.add(GlossaryEntry(source_term="一登", target_term="Ichito"))
        db.commit()
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner())

    _, events = job_and_events(project_ctx, job_id)
    assert [e.message for e in events] == ["Naming 1 speaker", "Named 1 speaker: 一登 → Ichito"]


def test_runner_error_ends_done_with_errors_and_creates_nothing(project_ctx):
    class Failing(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("HTTP 500: down", reason="500")

    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, Failing())

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done_with_errors" and characters(project_ctx) == {}
    assert job.log == [{"line_ids": [], "error": "HTTP 500: down"}]
    assert events[-1].message == "Could not name 1 speaker (HTTP 500: down)"


def stop(ctx, job_id):
    with ctx.Session() as db:
        db.get(Job, job_id).status = "cancelled"
        db.commit()


def test_stop_before_commit_rolls_back_and_ends_cancelled(project_ctx):
    class StoppedMidCall(FakeRunner):
        def translate(self, req, on_retry=None):
            stop(project_ctx, job_id)  # the Stop lands while the call is out
            return super().translate(req, on_retry)

    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, StoppedMidCall(names={1: "Girl"}))

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "cancelled" and job.finished_at is not None
    assert characters(project_ctx) == {}
    assert [e.message for e in events] == ["Naming 1 speaker"]  # no Named event


def test_a_name_job_records_a_names_reply_with_the_cost_when_reported(project_ctx):
    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={1: "Girl"}, naming_cost=0.002))

    job, events = job_and_events(project_ctx, job_id)
    (reply,) = [e for e in events if e.kind == "reply"]
    assert reply.stage == "names" and reply.data["naming"] is True and reply.data["cost"] == 0.002
    assert job.summary["figures"]["by_stage"]["names"] == {"calls": 1, "tokens_in": 100, "tokens_out": 20, "cost": 0.002}


def test_a_name_job_that_names_nobody_still_records_the_reply(project_ctx):
    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner())

    _, events = job_and_events(project_ctx, job_id)
    assert [e.kind for e in events if e.data.get("naming")] == ["reply"]


def test_a_failed_name_job_call_records_no_reply(project_ctx):
    class Fails(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RunnerError("boom", reason="failed")

    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, Fails())

    _, events = job_and_events(project_ctx, job_id)
    assert not [e for e in events if e.data.get("naming")]


def test_a_stop_during_a_failing_call_ends_cancelled(project_ctx):
    class StoppedThenFails(FakeRunner):
        def translate(self, req, on_retry=None):
            stop(project_ctx, job_id)
            raise RunnerError("killed", reason="500")

    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, StoppedThenFails())

    job, _ = job_and_events(project_ctx, job_id)
    assert job.status == "cancelled" and job.log == []


def test_a_stop_before_the_thread_claims_the_job_makes_no_call(project_ctx):
    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx, status="cancelled")
    runner = FakeRunner(names={1: "Girl"})

    run_name_speakers(project_ctx, job_id, runner)

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "cancelled" and job.finished_at is not None
    assert runner.naming_requests == [] and events == [] and characters(project_ctx) == {}


def test_a_crash_ends_the_job_failed(project_ctx):
    class Crashing(FakeRunner):
        def translate(self, req, on_retry=None):
            raise RuntimeError("bug")

    seed_lines(project_ctx, "少女")
    job_id = queue_job(project_ctx)

    with pytest.raises(RuntimeError):
        run_name_speakers(project_ctx, job_id, Crashing())

    job, _ = job_and_events(project_ctx, job_id)
    assert job.status == "failed" and job.finished_at is not None


def test_nothing_left_to_name_ends_done_with_no_call(project_ctx):
    seed_lines(project_ctx, "少女")
    with project_ctx.Session() as db:
        db.add(Character(name_jp="少女", name_en="Girl"))
        db.commit()
    with project_ctx.Session() as db:
        resolve_speakers(db)
        db.commit()
    job_id = queue_job(project_ctx)
    runner = FakeRunner(names={1: "X"})

    run_name_speakers(project_ctx, job_id, runner)

    job, _ = job_and_events(project_ctx, job_id)
    assert job.status == "done" and runner.naming_requests == []


def test_more_than_the_cap_are_named_in_further_calls(project_ctx):
    seed_lines(project_ctx, *[f"人{i:03d}" for i in range(MAX_SPEAKERS + 2)])
    job_id = queue_job(project_ctx)
    runner = FakeRunner(names={i: f"P{i}" for i in range(1, MAX_SPEAKERS + 1)})

    run_name_speakers(project_ctx, job_id, runner)

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done" and len(characters(project_ctx)) == MAX_SPEAKERS + 2
    assert [len(r.line_ids) for r in runner.naming_requests] == [MAX_SPEAKERS, 2]
    assert [e.message for e in events if e.message.startswith("Naming")] == [f"Naming {MAX_SPEAKERS} speakers", "Naming 2 speakers"]


class FailsOnSecondCall(FakeRunner):
    def translate(self, req, on_retry=None):
        if self.naming_requests:
            raise RunnerError("boom")
        return super().translate(req, on_retry)


@pytest.mark.parametrize(
    ("extra", "note"),
    [
        (MAX_SPEAKERS + 2, "2 more speakers have no character; add them on Reference."),
        (MAX_SPEAKERS + 1, "1 more speaker has no character; add it on Reference."),
    ],
)
def test_a_failed_later_call_keeps_the_earlier_batch_and_leaves_a_note(project_ctx, extra, note):
    seed_lines(project_ctx, *[f"人{i:03d}" for i in range(MAX_SPEAKERS + extra)])
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FailsOnSecondCall(names={i: f"P{i}" for i in range(1, MAX_SPEAKERS + 1)}))

    job, events = job_and_events(project_ctx, job_id)
    assert job.status == "done_with_errors" and len(characters(project_ctx)) == MAX_SPEAKERS
    assert events[-1].message == note


def test_the_job_logs_a_proposal_its_new_character_settled(project_ctx):
    seed_lines(project_ctx, *["少女"] * MIN_SPEAKER_LINES)  # a walk-on's proposal would be declined, not re-keyed
    with project_ctx.Session() as db:
        db.add(Proposal(
        kind="character",
        key="少女",
        status="flagged",
        note="Calm. (Flagged by the name check: name reading conflicts with 女の子 = Girl)",
        payload={"is_new": True, "name": "Guess", "style": "Calm.", "held": {"name_en": "", "gender": "", "notes": ""},
                 "line_count": 1, "sample_line_ids": [1]},
    ))
        db.commit()
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={1: "Girl"}))

    _, events = job_and_events(project_ctx, job_id)
    assert '"少女": now the speaking style for 少女' in [e.message for e in events]


def test_the_job_attaches_a_name_part_tag_and_settles_its_proposal(project_ctx):
    seed_lines(project_ctx, *["ニコラ"] * MIN_SPEAKER_LINES, "少女")
    with project_ctx.Session() as db:
        db.add(Character(name_jp="ニコラ・ケフェウス", name_en="Nicola Cepheus", aliases=[], user_edited_fields=[]))
        db.add(Proposal(
            kind="character", key="ニコラ", status="pending", note="Calm.",
            payload={"is_new": True, "name": "Nicola", "style": "Calm.", "line_count": 1, "sample_line_ids": [1]},
        ))
        db.commit()
    job_id = queue_job(project_ctx)
    runner = FakeRunner(names={1: "Girl"})

    run_name_speakers(project_ctx, job_id, runner)

    job, events = job_and_events(project_ctx, job_id)
    assert [e.message for e in events][:4] == [
        'Attached "ニコラ" to ニコラ・ケフェウス (part of the name)',
        '"ニコラ": now the speaking style for ニコラ・ケフェウス',
        "Naming 1 speaker",
        "Named 1 speaker: 少女 → Girl",
    ]
    assert job.status == "done" and job.summary["name_part_aliases"] == 1
    assert characters(project_ctx)["ニコラ・ケフェウス"].aliases == ["ニコラ"]


def test_the_job_logs_a_name_part_it_leaves_to_the_owner(project_ctx):
    seed_lines(project_ctx, "ニコラ")
    with project_ctx.Session() as db:
        db.add(Character(name_jp="ニコラ・ケフェウス", aliases=["ニコ"], user_edited_fields=["aliases"]))
        db.commit()
    job_id = queue_job(project_ctx)

    run_name_speakers(project_ctx, job_id, FakeRunner(names={1: "Nicola"}))

    job, events = job_and_events(project_ctx, job_id)
    assert events[0].message == 'Did not attach "ニコラ" to ニコラ・ケフェウス (part of the name): you edited its aliases'
    assert "name_part_aliases" not in job.summary
    assert characters(project_ctx)["ニコラ・ケフェウス"].aliases == ["ニコ"]
