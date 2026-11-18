import pytest

from app.engines.kirikiri.ks_parser import ParserConfig
from app.qc.rules import QcEnv, run_qc

CONFIG = ParserConfig(semantic_macros={"narrator": "first_person"})
ENV = QcEnv(engine="hibiki")

@pytest.mark.parametrize("english", ["I saw [name] [code]", "She saw me [name] [code]", "My book [name] [code]", "We saw them [name] [code]"])
def test_semantic_macro_resolved_while_other_tags_remain(english):
    assert run_qc("[narrator]は[name]と[code]", english, CONFIG, [], ENV, line_type="dialogue") == []

@pytest.mark.parametrize("line_type", ["dialogue", "narration"])
@pytest.mark.parametrize("english", ["[narrator] saw [name]", "⟪SELF99⟫ saw [name]"])
def test_unresolved_macro_cannot_be_ignored(english, line_type):
    issues = run_qc("[narrator]は[name]", english, CONFIG, ["UNRESOLVED_MACRO"], ENV, line_type=line_type)
    assert any(issue.rule == "UNRESOLVED_MACRO" and issue.severity == "error" for issue in issues)

def test_name_tag_still_required():
    issues = run_qc("[narrator]は[name]", "I saw someone", CONFIG, [], ENV, line_type="dialogue")
    assert any(issue.rule == "TAG_PRESERVATION" for issue in issues)

@pytest.mark.parametrize("english", ["I saw [name]", "I saw [name] [name] [code]", "I saw [name] [other]"])
def test_missing_duplicated_or_substituted_codes_still_fail(english):
    issues = run_qc("[narrator]は[name]と[code]", english, CONFIG, [], ENV, line_type="dialogue")
    assert any(issue.rule == "TAG_PRESERVATION" for issue in issues)

@pytest.mark.parametrize(("engine", "line_type"), [("hibiki", "choice"), ("kirikiri", "dialogue")])
def test_policy_inactive_for_other_engines_and_choices(engine, line_type):
    issues = run_qc("[narrator]", "I", CONFIG, [], QcEnv(engine=engine), line_type=line_type)
    assert any(issue.rule == "TAG_PRESERVATION" for issue in issues)
    assert not any(issue.rule == "UNRESOLVED_MACRO" for issue in issues)

def test_self_annotation_copied_into_a_choice_is_unresolved():
    # A mixed chunk shows SELF beside a choice; a copied annotation would pass QC and then break the cp932 build.
    issues = run_qc("[narrator]", "⟪SELF0:first-person⟫ [narrator]", CONFIG, ["UNRESOLVED_MACRO"], ENV, line_type="choice")
    assert any(issue.rule == "UNRESOLVED_MACRO" and issue.severity == "error" for issue in issues)

@pytest.mark.parametrize("english", ["[narrator] [unclosed", "[unclosed\n[narrator]", "[[[narrator] [unclosed", "⟪SELF99⟫ [unclosed"])
def test_malformed_text_with_semantic_content_cannot_bypass_qc(english):
    issues = run_qc("[narrator]", english, CONFIG, ["TAG_PRESERVATION"], ENV, line_type="dialogue")
    assert any(issue.rule == "UNRESOLVED_MACRO" and issue.severity == "error" for issue in issues)

@pytest.mark.parametrize("english", ["ordinary [unclosed", "[[narrator] [unclosed", '[name value="[narrator]"] [unclosed'])
def test_malformed_text_without_semantic_content_stays_ignorable(english):
    issues = run_qc("[narrator]", english, CONFIG, ["TAG_PRESERVATION"], ENV, line_type="dialogue")
    assert not any(issue.rule == "UNRESOLVED_MACRO" for issue in issues)


def test_nested_text_in_quoted_attribute_cannot_hide_later_macro():
    text = '''[outer v="[nested v='"] [narrator] '] [broken'''
    issues = run_qc("[narrator]", text, CONFIG, ["TAG_PRESERVATION"], ENV, line_type="dialogue")
    assert any(issue.rule == "UNRESOLVED_MACRO" for issue in issues)


def test_malformed_line_does_not_reinterpret_next_line_quoted_attribute():
    text = '[broken\n[name value="[narrator]"]'
    source = '[narrator] [name value="[narrator]"]'
    issues = run_qc(source, text, CONFIG, ["TAG_PRESERVATION"], ENV, line_type="dialogue")
    assert not any(issue.rule == "UNRESOLVED_MACRO" for issue in issues)


def test_recovery_preserves_multiline_skip_blocks():
    text = '[broken\n[iscript]\n[narrator]\n[endscript]\n[name value="[narrator]"]'
    issues = run_qc("[narrator]", text, CONFIG, ["TAG_PRESERVATION"], ENV, line_type="dialogue")
    assert not any(issue.rule == "UNRESOLVED_MACRO" for issue in issues)
