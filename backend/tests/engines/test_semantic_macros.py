from collections import Counter
from types import SimpleNamespace

import pytest

from app.engines.kirikiri.ks_parser import ParserConfig, ParseError
from app.engines.kirikiri import tags


def config():
    return ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}})


def test_default_and_mapping_roundtrip():
    assert 'semantic_macros' not in ParserConfig().to_dict()
    assert config().to_dict()['semantic_macros'] == {'一人称': 'first_person'}


def test_stable_mixed_identity_and_roundtrip():
    m = tags.mask('[一人称]は[名前]と[苗字][unknown value=1]', config())
    assert m.tags == ('[一人称]', '[名前]', '[苗字]', '[unknown value=1]')
    assert m.semantic == (0,)
    assert m.view == '⟪SELF0:first-person⟫は[[T1]]と[[T2]][[T3]]'
    assert tags.unmask('I greet [[T1]] [[T2]][[T3]]', m) == 'I greet [名前] [苗字][unknown value=1]'
    assert tags.unmask(tags.mask_translation("[一人称]'s room", m), m) == "[一人称]'s room"
    assert tags.unmask('[[T0]] ⟪SELF99:first-person⟫', m) == '[一人称] ⟪SELF99:first-person⟫'


def test_repeated_exact_tokens_and_escaped_literals():
    raw = '[一人称][名前][一人称][一人称 x=1][一人称 ] [[一人称]'
    m = tags.mask(raw, config())
    assert m.semantic == (0, 2)
    assert m.view == '⟪SELF0:first-person⟫[[T1]]⟪SELF2:first-person⟫[[T3]][[T4]] [一人称]'
    assert tags.mask_translation(raw, m) == m.view
    assert tags.keep_tags(raw, config()) == Counter({'[名前]': 1, '[一人称 x=1]': 1, '[一人称 ]': 1})


@pytest.mark.parametrize('mapping', [None, [], {'': 'first_person'}, {'x y': 'first_person'}, {'x]': 'first_person'}, {'x': 'other'}, {'名前': 'first_person'}, {'苗字': 'first_person'}, {'r': 'first_person'}, {'p': 'first_person'}, {'link': 'first_person'}, {'iscript': 'first_person'}])
def test_invalid_mapping(mapping):
    with pytest.raises(ValueError):
        ParserConfig.from_dict({'semantic_macros': mapping})


def test_custom_structural_conflicts():
    for extra in ({'tag_classes': {'keep': ['self']}}, {'boundary_tags': ['self']}, {'skip_blocks': [['self', 'end']]}, {'choice_pairs': [['link', 'self']]}, {'text_attrs': ['self.text']}, {'speaker_tag': 'self.name'}):
        with pytest.raises(ValueError):
            ParserConfig.from_dict({'semantic_macros': {'self': 'first_person'}, **extra})


def test_line_policy_and_problems():
    cfg = config()
    line = SimpleNamespace(source_raw='[一人称]は[名前]', line_type='dialogue')
    assert tags.mask_for_line(line, cfg, engine='hibiki').semantic == (0,)
    for engine, line_type in [('kirikiri', 'dialogue'), ('hibiki', 'choice')]:
        assert tags.effective_config(cfg, engine=engine, line_type=line_type).semantic_macros == {}
        # The raw tag stays required code there, but a copied SELF annotation is never valid text.
        assert tags.macro_problems(line.source_raw, '[一人称] ⟪SELF99:first-person⟫', cfg, engine=engine, line_type=line_type) == ('⟪SELF99:first-person⟫',)
        assert tags.macro_problems(line.source_raw, '[一人称]', cfg, engine=engine, line_type=line_type) == ()
    assert cfg.semantic_macros
    assert tags.macro_problems(line.source_raw, '[[一人称]', cfg, engine='hibiki', line_type='dialogue') == ()
    assert tags.macro_problems(line.source_raw, '[一人称]', cfg, engine='hibiki', line_type='dialogue') == ('[一人称]',)
    assert tags.macro_problems(line.source_raw, '⟪SELF99:first-person⟫', cfg, engine='hibiki', line_type='dialogue') == ('⟪SELF99:first-person⟫',)
    assert tags.macro_problems(line.source_raw, '[一人称]', cfg, engine='hibiki', line_type='narration') == ('[一人称]',)
    assert tags.macro_problems(line.source_raw, '⟪SELF99:first-person⟫', cfg, engine='hibiki', line_type='narration') == ('⟪SELF99:first-person⟫',)
    assert tags.macro_problems(line.source_raw, 'broken ⟪SELF99', cfg, engine='hibiki', line_type='dialogue') == ('⟪SELF99',)


def test_macro_problems_ignores_parameterized_and_whitespace_variants():
    # Only the exact `[name]` form is the semantic macro; variants stay ordinary required code.
    assert tags.macro_problems('', '[一人称 x=1] [一人称 ]', config(), engine='hibiki', line_type='dialogue') == ()


def test_collisions_and_reserved_source_prefix():
    assert tags.semantic_collisions('@一人称\ntext', config()) == ('[一人称]',)
    assert tags.semantic_collisions('[一人称 x=1]', config()) == ()
    with pytest.raises(ParseError, match='SELF'):
        tags.mask('literal ⟪SELF0:first-person⟫', config())


def test_unknown_annotations_are_inert_and_only_canonical_marker_restores():
    m = tags.mask('[一人称][名前]', config())
    assert tags.unmask('⟪SELF0:first-person⟫', m) == '[一人称]'
    assert tags.unmask('⟪SELF00:first-person⟫', m) == '⟪SELF00:first-person⟫'
    huge = '⟪SELF' + '9' * 5000 + ':first-person⟫'
    assert tags.unmask(huge, m) == huge
    assert tags.unmask('⟪SELF99:[[T1]]⟫', m) == '⟪SELF99:[[[[T1]]⟫'
    assert tags.unmask('⟪SELF99:[[T1]]', m) == '⟪SELF99:[[[[T1]]'


def test_macro_problems_reports_annotations_even_with_external_malformed_tag():
    assert tags.macro_problems('', '⟪SELF99:[', config(), engine='hibiki', line_type='dialogue') == ('⟪SELF99:[',)
    assert tags.macro_problems('', '[broken ⟪SELF99:x⟫', config(), engine='hibiki', line_type='dialogue') == ('⟪SELF99:x⟫',)


def test_hibiki_hard_coded_boundary_cannot_be_semantic():
    with pytest.raises(ValueError):
        ParserConfig.from_dict({'semantic_macros': {'np': 'first_person'}})


def test_annotation_in_valid_unknown_tag_attribute_does_not_break_tokenization():
    raw = '[unknown value="⟪SELF99:["]'
    assert tags.macro_problems('', raw, config(), engine='hibiki', line_type='dialogue') == ('⟪SELF99:["]',)


def test_annotation_handling_respects_active_policy_without_source_slots():
    raw = '[名前]'
    inactive = tags.mask(raw, ParserConfig())
    active = tags.mask(raw, config())
    view = '⟪SELF note [[T0]]⟫ [r] end'
    assert tags.unmask(view, inactive) == '⟪SELF note [名前]⟫ end'
    assert tags.unmask(view, active) == '⟪SELF note [[[[T0]]⟫ end'
    assert tags.unmask('⟪SELF note [r]⟫', inactive) == '⟪SELF note ⟫'
    assert tags.unmask('⟪SELF note [r]⟫', active) == '⟪SELF note [[r]⟫'
