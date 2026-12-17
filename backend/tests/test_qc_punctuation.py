import pytest

from app.qc.punctuation import punctuation_chars, to_ascii


def test_to_ascii_cjk_punctuation():
    assert to_ascii("「Hi」、ok。") == ('"Hi",ok.', ['「 to "', '」 to "', '、 to ,', '。 to .'])


def test_to_ascii_fullwidth_forms():
    assert to_ascii("ＡＢ１") == ("AB1", ["Ａ to A", "Ｂ to B", "１ to 1"])


def test_to_ascii_fullwidth_space():
    assert to_ascii("a　b") == ("a b", ["　 to  "])


def test_to_ascii_ellipsis():
    assert to_ascii("wait…") == ("wait...", ["… to ..."])


def test_to_ascii_quotes_and_dashes():
    assert to_ascii("“x” — y") == ('"x" - y', ['“ to "', '” to "', "— to -"])


def test_to_ascii_skips_tags():
    assert to_ascii('[ruby text="あ。"]x。') == ('[ruby text="あ。"]x.', ["。 to ."])


def test_fullwidth_left_bracket_maps_to_the_escaped_form():
    # stored translations escape `[` as `[[`, so a bare `[` would read as the start of a tag
    assert to_ascii("［x］") == ("[[x]", ["［ to [[", "］ to ]"])


def test_unmapped_character_reported_but_not_replaced():
    assert punctuation_chars("a〜b") == ["〜"]
    assert to_ascii("a〜b") == ("a〜b", [])


def test_plain_ascii_no_changes():
    assert punctuation_chars("plain ASCII") == []
    assert to_ascii("plain ASCII") == ("plain ASCII", [])


from app.qc.punctuation import with_dialogue_quotes


@pytest.mark.parametrize(("source", "text", "expected"), [
    ("「ね？　大丈夫なのよ」", "See? You'll be fine.", '"See? You\'ll be fine."'),  # both quotes missing
    ("「ね？」", '"See?', '"See?"'),  # the closing one missing
    ("「ね？」", 'See?"', '"See?"'),  # the opening one missing
    ("『秘密』", "It's a secret.", '"It\'s a secret."'),  # 『』 marks speech too
    ("「ね？」", '"See?"', '"See?"'),  # already quoted
    ("「ね？」", "“See?”", "“See?”"),  # typographic quotes count (QC flags them separately)
    ("「あ」「い」", '"Ah." "Eh."', '"Ah." "Eh."'),  # two speeches, both quoted
    ("　「ね？」　", "See?", '"See?"'),  # spaces around the source
    ("「ね？", "See?", "See?"),  # the speech goes on in the next line: leave it
    ("ね？", "See?", "See?"),  # narration
    ("「ね？」", "[l]See?[r]", '[l]"See?"[r]'),  # quotes go inside the engine codes
    ("「ね？」", "", ""),
    # a model wrapping narration in quotes: take the pair off
    ("ちなみに、今やっているのはババ抜きだ。", '"By the way, we\'re playing babanuki."', "By the way, we're playing babanuki."),
    ("ちなみに、今やっているのはババ抜きだ。", '[l]"By the way, we\'re playing babanuki."[r]', "[l]By the way, we're playing babanuki.[r]"),
    # the quote does not wrap the whole line
    ("　ホウレン草を食べるところ、存分に見せつけてやる日[r]なのよ……って。",
     '"Today\'s the day I show everyone how I can eat spinach!" she\'d said.',
     '"Today\'s the day I show everyone how I can eat spinach!" she\'d said.'),
    ("彼は「行く」と言った。", '"He said he would go."', '"He said he would go."'),  # inline quote in the Japanese
    ("そうなんだよ」", '"That\'s how it is."', '"That\'s how it is."'),  # speech continued from a line before
    ("（どうしよう……）", '"What do I do..."', '"What do I do..."'),  # inner thought
    ("ちなみに、今やっているのはババ抜きだ。", '"A," he said, "B."', '"A," he said, "B."'),  # four quotes
    # a speech whose only quotes are an inner name: wrap it, the inner quotes become single
    ("「名付けて『どすこいスペシャル』♪」", 'I call it "Dosukoi Special"♪', '"I call it \'Dosukoi Special\'♪"'),
    ("「『どすこい』って名前よ」", '"Dosukoi" is its name.', '"\'Dosukoi\' is its name."'),
    ("「名付けて『どすこい』♪」", '[l]I call it "Dosukoi"♪[r]', '[l]"I call it \'Dosukoi\'♪"[r]'),
    # a model's JSON escaping left in the text: \" is a quote
    ("「せめてカツカレーって名前に入れて」", '"Could you at least put \\"katsu curry\\" in the name?"',
     '"Could you at least put "katsu curry" in the name?"'),
    ("ちなみに、ババ抜きだ。", 'He called it \\"babanuki\\".', 'He called it "babanuki".'),  # narration too
])
def test_with_dialogue_quotes(source, text, expected):
    assert with_dialogue_quotes(source, text) == expected


def test_a_bracketless_line_with_a_speaker_keeps_its_quotes():
    # engines such as daunyasan's write speech without 「」 and name the speaker in the box
    assert with_dialogue_quotes("ね、大丈夫だよ", '"See, it\'s fine."', "穂花") == '"See, it\'s fine."'


def test_a_blank_speaker_counts_as_narration():
    assert with_dialogue_quotes("ちなみに、ババ抜きだ。", '"It\'s babanuki."', "  ") == "It's babanuki."
