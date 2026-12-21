from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, Line, ScriptFile
from app.qc.address import address_of, addresses_of, line_issues, recheck_address_terms
from app.qc.rules import QcEnv, apply_qc, qc_env
from tests.fixtures import SAMPLE_CONFIG


def _character(db, name_jp, aliases=()):
    c = Character(name_jp=name_jp, name_en="", aliases=list(aliases))
    db.add(c)
    db.flush()
    return c


def _scene(db, speakers, path="scene.ks"):
    sf = ScriptFile(relative_path=path, source_sha256="x")
    db.add(sf)
    db.flush()
    lines = [
        Line(file_id=sf.id, ordinal=i, line_type="dialogue", source_raw="あ", source_hash="h",
             character_id=c.id if c else None)
        for i, c in enumerate(speakers, start=1)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def _world(db):
    hero = _character(db, "主人公（名）")
    nana = _character(db, "深山 ナナ", aliases=["ナナ"])
    group = _character(db, "主人公（名）・ナナ")
    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person", character_id=hero.id))
    db.flush()
    return hero, nana, group, qc_env(db)


def test_none_without_a_holder(db):
    hero, nana, _, _ = _world(db)
    lines = _scene(db, [nana, hero])
    assert address_of(db, lines[0], QcEnv()) is None


def test_present_stops_at_six_lines(db):
    hero, nana, _, env = _world(db)
    lines = _scene(db, [nana, *[None] * 6, hero], path="a.ks")
    assert hero.id not in address_of(db, lines[0], env).present
    lines2 = _scene(db, [nana, *[None] * 5, hero], path="b.ks")
    assert hero.id in address_of(db, lines2[0], env).present


def test_present_looks_back_too_and_excludes_the_line_itself(db):
    hero, nana, _, env = _world(db)
    lines = _scene(db, [hero, nana])
    a = address_of(db, lines[1], env)
    assert a.speaker == {nana.id} and a.present == {hero.id}


def test_present_stays_in_its_file(db):
    hero, nana, _, env = _world(db)
    lines = _scene(db, [nana], path="a.ks")
    _scene(db, [None, hero], path="b.ks")
    assert hero.id not in address_of(db, lines[0], env).present


def test_a_group_speaker_expands_to_the_holder(db):
    hero, nana, group, env = _world(db)
    lines = _scene(db, [nana, group])
    assert hero.id in address_of(db, lines[0], env).present
    assert address_of(db, lines[1], env).speaker >= {group.id, hero.id}


def test_unresolved_speaker_is_nobody(db):
    hero, _, _, env = _world(db)
    lines = _scene(db, [None, hero])
    assert address_of(db, lines[0], env).speaker == frozenset()


def test_addresses_of_agrees_with_address_of(db):
    hero, nana, group, env = _world(db)
    lines = _scene(db, [nana, None, hero, nana, group], path="a.ks") + _scene(db, [hero, nana], path="b.ks")
    assert addresses_of(db, lines, env) == {l.id: address_of(db, l, env) for l in lines}


def test_addresses_of_is_empty_without_a_holder(db):
    hero, nana, _, _ = _world(db)
    assert addresses_of(db, _scene(db, [nana, hero]), QcEnv()) == {}


def test_an_orphan_parked_at_a_negative_ordinal_is_not_present(db):
    hero, nana, _, env = _world(db)
    line, = _scene(db, [nana])
    orphan = Line(file_id=line.file_id, ordinal=-1, line_type="dialogue", source_raw="あ", source_hash="h",
                  character_id=hero.id)
    db.add(orphan)
    db.flush()
    assert hero.id not in address_of(db, line, env).present
    assert hero.id not in addresses_of(db, [line], env)[line.id].present


def test_present_stops_at_six_lines_looking_back(db):
    hero, nana, _, env = _world(db)
    near = _scene(db, [hero, *[None] * 5, nana], path="a.ks")   # hero 6 lines before
    far = _scene(db, [hero, *[None] * 6, nana], path="b.ks")    # hero 7 lines before
    assert hero.id in address_of(db, near[-1], env).present
    assert hero.id not in address_of(db, far[-1], env).present
    assert hero.id not in addresses_of(db, far, env)[far[-1].id].present


def _held_you_line(db, translation):
    hero, nana, _, env = _world(db)
    line, _hero_line = _scene(db, [nana, hero])
    line.source_raw, line.line_type, line.translation = "「おにいさんの部屋で」", "dialogue", translation
    return line, env


def test_line_issues_clears_a_held_you_line(db):
    line, env = _held_you_line(db, '"In your room."')
    assert line_issues(db, line, line.translation, SAMPLE_CONFIG, env) == []


def test_line_issues_judges_the_given_text_not_the_stored_one(db):
    line, env = _held_you_line(db, '"In your room."')
    assert [i.rule for i in line_issues(db, line, '"In his room."', SAMPLE_CONFIG, env)] == ["GLOSSARY_CONSISTENCY"]


def test_apply_qc_computes_the_address(db):
    line, _ = _held_you_line(db, '"In your room."')
    apply_qc(line, SAMPLE_CONFIG)
    assert line.qc_status == "clean"


def _tagged_held_you_line(db, status="accepted"):
    """A held "you" line by Nana beside the hero's line, both with speaker tags the keys resolve, accepted and clean."""
    hero, nana, _, env = _world(db)
    line, hero_line = _scene(db, [nana, hero])
    line.speaker_raw, hero_line.speaker_raw = "ナナ", "主人公（名）"
    line.source_raw, line.line_type, line.translation, line.status = "「おにいさんの部屋で」", "dialogue", '"In your room."', status
    apply_qc(line, SAMPLE_CONFIG)
    assert line.qc_status == "clean" and line.status == status
    return line, hero_line


def test_a_speaker_change_that_removes_the_holder_sends_the_line_back(db):
    line, hero_line = _tagged_held_you_line(db)
    hero_line.speaker_raw = "誰か"  # no character holds this tag

    resolve_speakers(db)
    db.flush()

    assert line.status == "drafted"
    assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_resolve_speakers_with_no_person_row_rechecks_nothing(db, monkeypatch):
    _character(db, "主人公（名）")
    calls = []
    monkeypatch.setattr("app.qc.recheck.recheck_terms", lambda *args, **kwargs: calls.append(args))

    resolve_speakers(db)

    assert calls == []


def test_resolve_speakers_rechecks_every_person_term_with_its_cause(db, monkeypatch):
    _world(db)
    db.add(GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person"))  # held by no one
    calls = []
    monkeypatch.setattr("app.qc.recheck.recheck_terms", lambda _db, terms, cause: calls.append((set(terms), cause)))

    resolve_speakers(db)

    assert calls == [({"おにいさん", "月ねえ"}, "Speakers")]


def test_accept_all_rechecks_the_address_terms_once_at_the_end(db, monkeypatch):
    from app.db.models import Proposal
    from app.proposals import accept_all

    db.add(GlossaryEntry(source_term="おにいさん", target_term="Onii-san", category="person"))
    hero_line, line = _scene(db, [None, None])
    hero_line.speaker_raw, line.speaker_raw = "おにいさん", "ナナ"
    line.source_raw, line.line_type, line.translation, line.status = "「おにいさんの部屋で」", "dialogue", '"In your room."', "accepted"
    for key in ("おにいさん", "ナナ"):
        payload = {"name": key, "is_new": True, "style": "Brisk.", "held": {}, "line_count": 1, "sample_line_ids": []}
        db.add(Proposal(kind="character", key=key, payload=payload, status="pending", note=""))
    db.flush()
    calls = []
    real = recheck_address_terms
    monkeypatch.setattr("app.qc.address.recheck_address_terms", lambda *a, **k: (calls.append(a[1]), real(*a, **k))[1])

    assert accept_all(db) == (2, 0)

    assert calls == ["Speakers"]  # once, not once per new character
    db.refresh(line)
    assert line.status == "accepted" and line.qc_issues == []  # the held "you" still reads clean
