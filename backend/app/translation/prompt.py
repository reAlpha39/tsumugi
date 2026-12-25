"""Prompt templates: plain `{{name}}` substitution (spec 5.5)."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

VARIABLES = {"source_lang", "target_lang", "style_guide", "characters", "glossary", "recall", "scene", "evidence", "history", "preview", "lines", "span", "box", "term_rule", "certainty_rule"}
# Stable display order follows the builders' values dictionaries.
_VARIABLE_ORDER = ("source_lang", "target_lang", "style_guide", "characters", "glossary", "recall", "scene", "evidence", "history", "preview", "lines", "span", "box", "term_rule", "certainty_rule")
_TRANSLATING = VARIABLES - {"recall", "scene", "evidence", "span", "term_rule", "certainty_rule"}  # only the judge sees evidence; span is the grouped escalate scene only; term_rule is review, fluency and escalate only; certainty_rule is review only
STAGE_VARIABLES = {
    "draft": frozenset(_TRANSLATING - {"box"}),
    "review": frozenset(_TRANSLATING - {"box"} | {"term_rule", "certainty_rule"}),
    "fluency": frozenset(_TRANSLATING - {"box"} | {"term_rule"}),
    "autofix": frozenset(_TRANSLATING),
    "escalate": frozenset(_TRANSLATING | {"term_rule"}),
    "escalate_group": frozenset(_TRANSLATING | {"term_rule", "span"}),
    "rereview_check": frozenset({"characters", "glossary", "recall", "scene", "lines"}),
    "rereview_check_group": frozenset({"characters", "glossary", "recall", "scene", "lines"}),
    "judge": frozenset({"source_lang", "target_lang", "style_guide", "characters", "glossary", "evidence", "history", "preview", "lines"}),
}
CHIP_VARIABLES = {
    stage: tuple(name for name in _VARIABLE_ORDER if name in names and not (stage == "autofix" and name in {"history", "preview"}))
    for stage, names in STAGE_VARIABLES.items()
}
LANG_NAMES = {"ja": "Japanese", "en": "English"}

_VARIABLE = re.compile(r"\{\{(\w+)\}\}")


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class TemplateText:
    system: str
    user: str


def active_template(db: Session, stage: str) -> TemplateText:
    from app.db.models import PromptTemplate

    row = (db.query(PromptTemplate).filter_by(stage=stage, is_active=True)
           .order_by(PromptTemplate.id).first())
    if row is None:
        raise LookupError(f"no active template for {stage}")
    return TemplateText(row.system_prompt, row.user_prompt_template)


def check_template(stage: str, system: str, user: str) -> None:
    if not system.strip():
        raise TemplateError("system prompt is empty")
    if not user.strip():
        raise TemplateError("user template is empty")
    for name in _VARIABLE.findall(system + "\n" + user):
        if name not in STAGE_VARIABLES[stage]:
            raise TemplateError(f"unknown variable for {stage}: {name}")
    if "lines" not in _VARIABLE.findall(user):
        raise TemplateError("user template must contain {{lines}}")


def validate(template: str) -> None:
    for name in _VARIABLE.findall(template):
        if name not in VARIABLES:
            raise TemplateError(f"unknown variable: {name}")


def render(template: str, values: dict[str, str]) -> str:
    """One pass, so a `{{name}}` inside a substituted value (a style guide, say) stays literal."""
    return _VARIABLE.sub(lambda m: values[m.group(1)], template)


def stable_chars(template: str, values: dict[str, str]) -> int:
    """How many characters of the rendered user template come before the first variable that changes between chunks,
    when that part holds the style guide; else 0."""
    head, guide, _ = template.partition("{{style_guide}}")
    if not guide or set(_VARIABLE.findall(head)) - {"source_lang", "target_lang"}:
        return 0
    return len(render(head + guide, values))


# The ruby line as the defaults said it before emphasis dots were explained; kept to upgrade unchanged defaults.
RUBY_RULE_BEFORE_EMPHASIS = "Text in 《》 is a ruby reading hint; never output it."
RUBY_RULE = (
    RUBY_RULE_BEFORE_EMPHASIS
    + " Dots there (《・・》) are emphasis marks on the word before them, not a reading: never output them either,"
    " and stress that word through the English wording."
)

DRAFT_SYSTEM_PRE_NOTES = """You are an expert visual novel translator localizing Japanese games into English.
Keep each character's voice, the scene's tone, and natural English dialogue flow.
Follow the glossary and the style guide exactly.
Tokens like [[T0]] are engine codes: keep every one, unchanged, in a sensible position.
""" + RUBY_RULE

DRAFT_USER_PRE_NOTES = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Previous lines (context only, do not translate):
{{history}}

Translate these lines:
{{lines}}

Upcoming lines (context only, do not translate):
{{preview}}

Reply with only a JSON object mapping each line id to {"text": "<English translation>", "note": "<one short sentence explaining any non-obvious choice: a cultural term or honorific kept, wordplay adapted, an ambiguous subject resolved; empty if straightforward>"}."""

DRAFT_SYSTEM_PRE_NARRATOR = DRAFT_SYSTEM_PRE_NOTES.replace(
    "Follow the glossary and the style guide exactly.",
    "Follow fixed glossary entries exactly. The glossary may list several English forms for a flexible entry, each with a note on when it fits. "
    "Use the listed form whose note fits this line; never use a form that is not listed. Follow the style guide exactly.",
)
# Measured on one-night-after (2026-12-21): a chunk that opens in the protagonist's narration and switches to a
# heroine's had her narration as "she" in 9 of 13 Luna and 6 of 6 Gemini 3.8 Flash drafts without this sentence, and
# 1 of 6 (one line) and 0 of 5 with it. Third-person control scenes in dc5 and dc5fl kept their person; a first
# wording without the protagonist-present clause pulled them into "I" on Gemini.
DRAFT_NARRATOR_RULE = (
    "Narration can switch to another character's point of view partway through a chunk, usually at a scene change. "
    "After such a switch, if the protagonist is not in the scene and the narration follows one character's own "
    "actions and thoughts, that character is narrating: write those lines in that character's first person (I, my). "
    "While the protagonist is in the scene, or when the narration describes characters from outside (the girl, the "
    "young man), keep the person the earlier narration uses."
)
DRAFT_SYSTEM = DRAFT_SYSTEM_PRE_NARRATOR.rstrip() + "\n" + DRAFT_NARRATOR_RULE
DRAFT_USER_PRE_QUOTES = DRAFT_USER_PRE_NOTES.replace(
    'Reply with only a JSON object mapping each line id to {"text": "<English translation>", "note": "<one short sentence explaining any non-obvious choice: a cultural term or honorific kept, wordplay adapted, an ambiguous subject resolved; empty if straightforward>"}.',
    'Reply with only a JSON object mapping each line id to {"text": "<English translation>", "note": "<one short sentence explaining any non-obvious choice: a cultural term or honorific kept, wordplay adapted, an ambiguous subject resolved; empty if straightforward>", "term_notes": {"<entry id>": "<one short sentence>"}}. '
    'term_notes is optional; include it only for a flexible entry whose listed forms read stiff or wrong in this line, or a fixed entry that seems to need more than one English. Otherwise omit it.',
)
# Models such as hy-mt3 wrap a 「」 line's English in unescaped quotes; this sentence fixed it when measured on 2026-11-24.
DRAFT_QUOTE_RULE = r'Inside the JSON strings, write every double quote as \" (a spoken line reads "text": "\"Huh?\""). Never leave "text" empty.'
DRAFT_USER = DRAFT_USER_PRE_QUOTES + "\n\n" + DRAFT_QUOTE_RULE

AUTOFIX_SYSTEM_PRE_NOTES = """You are an expert visual novel translator repairing localized dialogue.
Make the smallest change that clears the listed issues.
Keep every fact, name, honorific, and [[T0]] placeholder unchanged in a sensible position.
Never drop a sentence to fit the box.
Follow the glossary and the style guide exactly.
""" + RUBY_RULE

AUTOFIX_USER = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Box:
{{box}}

Each line below is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"draft": the current English, the text to repair.
"issues": what QC found in the draft; clear every one.
"before": the two lines before it, each with "speaker", Japanese "text" and English "translation"; context only, never change them.

Lines:
{{lines}}

Reply with only a JSON object mapping each line id to {"text": "<English translation>", "note": "<one short sentence explaining any non-obvious choice: a cultural term or honorific kept, wordplay adapted, an ambiguous subject resolved; empty if straightforward>"}."""

# Frozen default before honorific handling deferred to the style guide; used by the exact-default upgrade.
AUTOFIX_SYSTEM_PRE_HONORIFICS = AUTOFIX_SYSTEM_PRE_NOTES.replace(
    "Follow the glossary and the style guide exactly.",
    "Follow fixed glossary entries exactly. For a flexible entry, use the listed or pending form whose when-note fits this line; "
    "never use a form that is not listed. Follow the style guide exactly.",
)
assert AUTOFIX_SYSTEM_PRE_HONORIFICS != AUTOFIX_SYSTEM_PRE_NOTES

AUTOFIX_SYSTEM = AUTOFIX_SYSTEM_PRE_HONORIFICS.replace(
    "Keep every fact, name, honorific, and [[T0]] placeholder unchanged in a sensible position.",
    "Keep every fact, name, and [[T0]] placeholder unchanged in a sensible position. "
    "Follow the style guide for honorifics and forms of address.",
)
assert AUTOFIX_SYSTEM != AUTOFIX_SYSTEM_PRE_HONORIFICS

REVIEW_SYSTEM_M3A = """You are an expert visual novel translator reviewing localized dialogue against the Japanese original.
Compare meaning, names, speaker, tone, character voice, honorifics, glossary, and style guide with the Japanese.
Default to keep: keep any line that is accurate, even if it could be phrased better. Accurate but stiff English is kept.
Rewrite only to repair a real error: dropped or invented meaning, wrong subject or voice, or a glossary or style guide violation.
Keep every [[T0]] placeholder unchanged in a sensible position.
Flag what you cannot settle alone (an ambiguous subject, a possible mistranslation, a wordplay choice), with a note.
Text in 《》 is a ruby reading hint; never output it."""

REVIEW_USER_M3A = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Previous lines (context only, do not review):
{{history}}

Each line below is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"draft": the current English translation to review.

Lines to review:
{{lines}}

Upcoming lines (context only, do not review):
{{preview}}

Reply with only a JSON object mapping each line id to {"action": "keep"|"rewrite"|"flag", "text": "...", "note": "..."}:
- "keep": the translation is accurate; text is omitted; note is optional.
- "rewrite": repair a real error (dropped or invented meaning, wrong subject or voice, glossary or style guide violation); provide corrected English in "text" and one short sentence in "note". Keep every [[T0]] placeholder.
- "flag": what you cannot settle alone; note is one short sentence (required on flag) explaining the issue."""

REVIEW_SYSTEM_PRE_NOTES = """You are an expert visual novel translator reviewing localized dialogue against the Japanese original.
Compare meaning, names, speaker, tone, character voice, honorifics, glossary, and style guide with the Japanese.
For a line without earlier English: Default to keep. Keep any accurate line even if stiff or better phrasing is possible. Rewrite only to repair a real error: dropped or invented meaning, wrong subject or voice, or a glossary or style guide violation. Flag what you cannot settle alone (an ambiguous subject, a possible mistranslation, a wordplay choice).
For a line with earlier English, never rewrite: answer keep, restore or flag. Compare the current English with the earlier English and the Japanese. Flag only when the earlier English is wrong as well.
When changed_by does not name auto-fix, restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better. A dropped hedge, swapped subject, flipped yes or no, he turned into she, or a new name or nickname all count. Keep when the current English says the same thing as the earlier English, however it is worded.
When changed_by names auto-fix, lost filler and tighter phrasing are fine. Restore only when a fact, a name, who does what to whom, a yes or no, or a number changed, was dropped or was invented.
Keep every [[T0]] placeholder unchanged in a sensible position.
""" + RUBY_RULE

REVIEW_SYSTEM_PRE_JUDGE = REVIEW_SYSTEM_PRE_NOTES.replace(
    "Keep every [[T0]] placeholder unchanged in a sensible position.\n",
    "Keep every [[T0]] placeholder unchanged in a sensible position.\n"
    "A flexible glossary entry lists several English forms, each with a note on when it fits; a line using any listed or "
    "pending form of it is not a glossary violation.\n",
)
assert REVIEW_SYSTEM_PRE_JUDGE != REVIEW_SYSTEM_PRE_NOTES

REVIEW_SYSTEM_PRE_CERTAINTY = REVIEW_SYSTEM_PRE_JUDGE

# Measured on first Review only (a re-review with the sentence caught fewer Fluency regressions), so the default holds
# `{{certainty_rule}}`, which `certainty_rule_text` fills only when no line of the request carries earlier English.
CERTAINTY_RULE = (
    "Keep the speaker's degree of certainty: when the Japanese presents something as a guess, supposition, hearsay, "
    "appearance or impression (だろう, かもしれない, かも, らしい, みたい, ようだ, 気がする, んじゃないか), English that "
    'states it as fact or more firmly (for example with "clearly" or "definitely") has dropped meaning; rewrite it with '
    "a natural hedge. A set phrase or retort that expresses no doubt in context is not a hedge."
)
_CERTAINTY_AFTER = "or a glossary or style guide violation."
REVIEW_SYSTEM_PRE_STACK = REVIEW_SYSTEM_PRE_CERTAINTY.replace(_CERTAINTY_AFTER, _CERTAINTY_AFTER + "{{certainty_rule}}")
assert REVIEW_SYSTEM_PRE_STACK != REVIEW_SYSTEM_PRE_CERTAINTY

# The stacked pilot's first Review (docs/records/2026-11-29-stack-pilot-protocol.md): fact-level errors only, no certainty rule
# in the default (`{{certainty_rule}}` stays available to an edited template). The re-review paragraphs are unchanged.
_FIRST_REVIEW_PRE_STACK = (
    "For a line without earlier English: Default to keep. Keep any accurate line even if stiff or better phrasing is possible. "
    "Rewrite only to repair a real error: dropped or invented meaning, wrong subject or voice, or a glossary or style guide "
    "violation.{{certainty_rule}} Flag what you cannot settle alone"
)
_FIRST_REVIEW_STACK = (
    "For a line without earlier English: Default to keep. Keep any line that gets the meaning across, even if it is looser "
    "or shorter than the Japanese. Rewrite only to repair a real error: a fact, who does what to whom, a yes or no, a number "
    "or a name changed, dropped or invented; a wrong speaker voice; or a glossary or style guide violation. A dropped hedge, "
    "filler or repeated name, softer or stronger wording, and restructuring within the line are what the style guide asks "
    "for, not errors. Flag what you cannot settle alone"
)
assert REVIEW_SYSTEM_PRE_STACK.count(_FIRST_REVIEW_PRE_STACK) == 1
REVIEW_SYSTEM_PRE_MATERIAL = REVIEW_SYSTEM_PRE_STACK.replace(_FIRST_REVIEW_PRE_STACK, _FIRST_REVIEW_STACK)

# The owner's rule (2026-12-04) in Review itself: undo a Fluency rewrite only for a material error. Measured on four Review
# models (docs/records/2026-12-22-material-restore-results.md and -models-results.md).
_RESTORE_PRE_MATERIAL = (
    "restore whenever the current English lost, changed or added anything the earlier English said, even if it reads better. "
    "A dropped hedge, swapped subject, flipped yes or no, he turned into she, or a new name or nickname all count. Keep when "
    "the current English says the same thing as the earlier English, however it is worded."
)
_RESTORE_MATERIAL = (
    "the current English is a deliberate rewrite for natural English. Restore only for a material error against the Japanese: "
    "a fact, a name, who does what to whom, who or what is meant, a yes or no, a condition, the scope of a statement or a "
    "number changed, was dropped or was invented. A dropped or softened hedge, lost filler, a different tone or strength of "
    "wording, and restructuring are not reasons to restore. Check each of those facts in the Japanese before you answer keep."
)
assert REVIEW_SYSTEM_PRE_MATERIAL.count(_RESTORE_PRE_MATERIAL) == 1
REVIEW_SYSTEM_PRE_NARRATOR = REVIEW_SYSTEM_PRE_MATERIAL.replace(_RESTORE_PRE_MATERIAL, _RESTORE_MATERIAL)
# Measured on Sol (2026-12-23): without this paragraph Review turned 17 of 56 correct "I" lines of a heroine's narration
# into "she" and repaired none of 48 wrong ones; with it, 0 and 48. Third-person scenes in dc5 and dc5fl kept their person.
REVIEW_NARRATOR_RULE = (
    "Narration can switch to another character's point of view partway through a chunk, usually at a scene change. After such "
    "a switch, if the protagonist is not in the scene and the narration follows one character's own actions and thoughts, that "
    "character is narrating: those lines belong in that character's first person (I, my), even when the lines before them say "
    "she or he. For a line without earlier English, keep a correct I, and rewrite she or he to I when it means that narrator. "
    "For a line with earlier English, never restore she or he over a correct I. While the protagonist is in the scene, or when "
    "the narration describes characters from outside (the girl, the young man), keep the person the earlier narration uses."
)
_PLACEHOLDER_LINE = "Keep every [[T0]] placeholder unchanged in a sensible position.\n"
assert REVIEW_SYSTEM_PRE_NARRATOR.count(_PLACEHOLDER_LINE) == 1
REVIEW_SYSTEM = REVIEW_SYSTEM_PRE_NARRATOR.replace(_PLACEHOLDER_LINE, REVIEW_NARRATOR_RULE + "\n" + _PLACEHOLDER_LINE)


def certainty_rule_text(lines: Sequence[Mapping]) -> str:
    """What `{{certainty_rule}}` renders to: the sentence for a first Review, nothing once any line has earlier English."""
    return "" if any("earlier" in line for line in lines) else " " + CERTAINTY_RULE

REVIEW_USER_PRE_JUDGE = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Previous lines (context only, do not review):
{{history}}

Each line below is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"draft": the current English translation to review.
"earlier": the English before the change, present only for a changed line.
"changed_by": the stage that changed the earlier English, present with "earlier".

Lines to review:
{{lines}}

Upcoming lines (context only, do not review):
{{preview}}

Reply with only a JSON object mapping each line id to {"action": "keep"|"rewrite"|"restore"|"flag", "text": "...", "note": "..."}:
- "keep": the translation is accurate; for a line with "earlier", it says the same thing as the earlier English and the Japanese; text is omitted; note is optional.
- "rewrite": for a line without "earlier", repair a real error; provide corrected English in "text" and one short sentence in "note". Keep every [[T0]] placeholder.
- "restore": for a line with "earlier", restore the earlier English; omit text and provide a short note explaining why (required).
- "flag": what you cannot settle alone; for a line with "earlier", only if the earlier English is wrong as well. A short note explaining the issue is required."""

FLUENCY_SYSTEM_PRE_NOTES = """You are a native English editor polishing a translated Japanese visual novel. You see only the English.
Make each line read naturally: fix grammar, rhythm and stiff or overly literal phrasing, and keep each character's voice.
Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
Never change the meaning, add or remove information, or explain jokes.
Tokens like [[T0]] are engine codes: keep every one, unchanged.
If a line seems wrong but you can't fix it without the original, flag it instead of guessing."""

FLUENCY_USER_PRE_NOTES = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary (keep these terms):
{{glossary}}

Previous lines (context only):
{{history}}

Lines to edit:
{{lines}}

Upcoming lines (context only):
{{preview}}

Reply with only a JSON object mapping each line id to {"action": "keep", "note": "..."}, {"action": "rewrite", "text": "...", "note": "..."} or {"action": "flag", "note": "..."}. Explain every rewrite and flag in one short sentence; leave the note empty on a keep unless you considered changing the line."""

ESCALATE_SYSTEM_PRE_NOTES = """You are an expert visual novel translator giving a second opinion on one line of localized dialogue, with a wide view of the scene.
An earlier reviewer, polisher or QC check saw only a few lines around this one and raised a flag or a QC issue on it. That is a doubt from a narrower look, not a verdict: settle it from the scene, using the Japanese original and the lines before and after.
Default to keep: keep the line when it reads right and is faithful to the Japanese, even if the doubt was fair at a narrower look.
Rewrite only to repair a real error: dropped or invented meaning, wrong subject or voice, a glossary or style guide violation, or a QC issue the scene shows is real. Keep the rewrite inside the box size.
Keep every [[T0]] placeholder unchanged in a sensible position.
Flag only what the scene still cannot settle (an ambiguous subject, a possible mistranslation, a wordplay choice), and say what is unresolved.
""" + RUBY_RULE

ESCALATE_USER_PRE_NOTES = """Style guide:
{{style_guide}}

Characters:
{{characters}}

Glossary:
{{glossary}}

Box:
{{box}}

Earlier lines of the scene (context only, do not change them):
{{history}}

The line to decide is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"draft": the current English translation.
"flags": the doubts raised so far, each with the "stage" and "author" that raised it and its "note".
"issues": what QC found in the draft, each with a "label" and a "message".

Line:
{{lines}}

Later lines of the scene (context only, do not change them):
{{preview}}

Reply with only a JSON object mapping the line id to {"action": "keep"|"rewrite"|"flag", "text": "...", "note": "..."}:
- "keep": the line is faithful and reads right; text is omitted; say in the note why the doubt does not hold.
- "rewrite": repair a real error; provide corrected English in "text" that fits the box and keeps every [[T0]] placeholder; say in the note what was wrong.
- "flag": the scene still cannot settle it; say in the note what is unresolved.
The note is required on all three actions: one short sentence."""

FLUENCY_SYSTEM_PRE_JUDGE = FLUENCY_SYSTEM_PRE_NOTES.replace("If a line seems wrong but you can't fix it without the original, flag it instead of guessing.", "If a line seems wrong but you can't fix it without the original, flag it instead of guessing. Use flexible glossary forms when their notes fit.")
FLUENCY_USER_PRE_JUDGE = (FLUENCY_USER_PRE_NOTES + ' Include optional "new_form": {"entry": <id>, "form": "<English used>", "reason": "<one sentence>"} only for a flexible entry when a term note on that line backs it.').replace("Lines to edit:", "Flexible entries may have forms for different contexts. Draft term_notes belong to their line; a new form is allowed only when that line's note backs it.\n\nLines to edit:")
ESCALATE_SYSTEM_PRE_JUDGE = ESCALATE_SYSTEM_PRE_NOTES.replace("Flag only what the scene still cannot settle (an ambiguous subject, a possible mistranslation, a wordplay choice), and say what is unresolved.", "Flag only what the scene still cannot settle (an ambiguous subject, a possible mistranslation, a wordplay choice), and say what is unresolved. Use flexible glossary forms when their notes fit.")
ESCALATE_USER_PRE_JUDGE = (ESCALATE_USER_PRE_NOTES + ' Include optional "new_form": {"entry": <id>, "form": "<English used>", "reason": "<one sentence>"} only for a flexible entry when a term note on that line backs it.').replace("Reply with only a JSON object mapping the line id to", "A flexible entry may have forms for different contexts. Draft term_notes belong to their line; a new form is allowed only when that line's note backs it.\n\nReply with only a JSON object mapping the line id to")

# The part of each stage's instructions about glossary forms that depends on the judge slot. The defaults hold
# `{{term_rule}}` where it goes; `term_rule_text` fills it, so an owner's template without it still renders.
_NEW_FORM_RULE = ' Include optional "new_form": {"entry": <id>, "form": "<English used>", "reason": "<one sentence>"} only for a flexible entry when a term note on that line backs it.'
_ASK_RULE = (
    ' Do not send "new_form". When a term note on that line or the scene backs a different English form of a glossary'
    ' entry, you may ask a judge to settle it: include "ask": {"entry": <id>, "options": [{"text": "<the full English'
    ' sentence for the whole line that uses the form>", "form": "<the English form used>", "reason": "<one sentence>",'
    ' "make_flexible": false}]}. Give up to 2 options, each a full sentence whose "text" contains its "form". Set'
    ' "make_flexible" to true only on a fixed entry, to ask that it become flexible with that form. Ask about one entry'
    ' per line, using the entry id shown in the glossary. Your own action and text are the baseline the judge compares'
    ' the options with: an option\'s "text" must differ from your own sentence, and you should send your best answer as well.'
)
_REVIEW_ASK_RULE = (
    '\nIf the line uses a different English form of a flexible glossary entry than its listed forms and a note fits, you may'
    ' ask a judge which listed form fits: include "ask": {"entry": <id>, "options": [{"text": "<the full English sentence'
    ' for the whole line that uses the form>", "form": "<the listed form>", "reason": "<one sentence>",'
    ' "make_flexible": false}]} with exactly one option, whose "form" is a listed form of that entry. Ask about listed'
    ' forms only, one entry per line, using the entry id shown in the glossary. Your own action is the baseline: the current'
    ' line when you keep it, so the option\'s "text" must differ from the current line.\n'
)


def term_rule_text(stage: str, judge_on: bool) -> str:
    """What `{{term_rule}}` renders to in a review, fluency or escalate template."""
    if stage == "review":
        return _REVIEW_ASK_RULE if judge_on else ""
    if stage in ("fluency", "escalate"):
        return _ASK_RULE if judge_on else _NEW_FORM_RULE
    raise KeyError(stage)


def _with_term_rule(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new)


# Frozen before the restore note named the current English's error; used by the exact-default upgrade.
REVIEW_USER_PRE_RESTORE_NOTE = _with_term_rule(
    REVIEW_USER_PRE_JUDGE, "{{preview}}\n\nReply with only", "{{preview}}\n{{term_rule}}\nReply with only"
)
# A restore note shows under a current -> earlier diff, so "Changed X to Y" about the undone change read as reversed.
REVIEW_USER_PRE_MATERIAL = _with_term_rule(
    REVIEW_USER_PRE_RESTORE_NOTE,
    "restore the earlier English; omit text and provide a short note explaining why (required).",
    "restore the earlier English; omit text. The note (required) says what the current English got wrong against the "
    "Japanese, naming the current wording first, e.g. \"Current English says 'mom'; the Japanese 親 means parent.\"",
)
REVIEW_USER = _with_term_rule(
    REVIEW_USER_PRE_MATERIAL,
    "it says the same thing as the earlier English and the Japanese;",
    "it has no material error against the Japanese, however it is worded;",
)
FLUENCY_SYSTEM_PRE_SOURCE = FLUENCY_SYSTEM_PRE_JUDGE
FLUENCY_SYSTEM_PRE_STACK = """You are a bilingual editor polishing a translated Japanese visual novel. Each line comes with its Japanese source.
Make each line read like natural spoken or narrated English: fix stiff or overly literal phrasing, calqued connectives and word order, and keep each character's voice and register.
Use the Japanese only to keep the meaning, attitude and emphasis right; do not move the English closer to the Japanese wording.
Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
Never change the meaning, add or remove information, or explain jokes.
Tokens like [[T0]] are engine codes: keep every one, unchanged.
Keep most lines; rewrite only when a native reader would notice the English as translated. Use flexible glossary forms when their notes fit.""" + "\n" + RUBY_RULE
FLUENCY_USER = _with_term_rule(FLUENCY_USER_PRE_JUDGE, _NEW_FORM_RULE, "{{term_rule}}")
# The stacked pilot's recompose brief (docs/records/2026-11-27-fluency-recompose-protocol.md), the Fluency default since 2026-11-30.
FLUENCY_SYSTEM = """You are a bilingual editor localizing a translated Japanese visual novel. Each line comes with its Japanese source and its current English.
Recompose every editable line in idiomatic English, choosing its sentence structure and words afresh for the character's voice and register. Use the Japanese to establish meaning, not as an English sentence pattern; use the current English as a fallible reference, not a wording template. Return "rewrite" whenever your recomposed line differs. Return "keep" only when you would independently write the existing line exactly as it stands. Do not make cosmetic synonym changes merely to show activity.
Keep each line's meaning, attitude, emphasis and certainty, and keep its content in that line. If the supplied context cannot settle the meaning or referent, flag the line rather than guessing.
Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
Never change the meaning, add or remove information, or explain jokes.
Tokens like [[T0]] are engine codes: keep every one, unchanged.
Use flexible glossary forms when their notes fit.""" + "\n" + RUBY_RULE
ESCALATE_SYSTEM = ESCALATE_SYSTEM_PRE_JUDGE
ESCALATE_USER = _with_term_rule(ESCALATE_USER_PRE_JUDGE, _NEW_FORM_RULE, "{{term_rule}}")

# Frozen pair before the pipeline Judge received the style guide; used by the exact-default upgrade.
JUDGE_SYSTEM_PRE_HONORIFICS = """You rule like a judge on one glossary question per line of a visual novel translation. An earlier stage (draft, fluency or escalate) gave a line one English sentence while the glossary offers another for the same term. You do not translate: you pick.
Pick only among the given sentences and never write a new sentence. The baseline is the sentence the asking stage would save; option A and option B are the up to two alternatives it preferred. "pick" is a number, never a letter: 0 is the baseline, 1 is option A, 2 is option B.
Your default is to keep the baseline unless an option is clearly better for this line: better for the Japanese in the scene, for who is speaking and to whom, and for how the term has been rendered in accepted lines elsewhere.
The asking stage always prefers its own option, so weigh the evidence, not the asker's confidence. Use the accepted lines in the evidence to see which English the game already settled on and in which contexts.
A pick other than 0 needs a glossary write with it: "add" puts the picked option's form on a flexible entry, "make_flexible" turns a fixed entry into a flexible one with that form. Add a form only when its context differs from every existing when-note; if it would only repeat one, pick 0. If you think the owner should hear about another way to render the term but this line does not need it, use "suggest" with the pick at 0; otherwise use "none".
Give one short reason.
"""

JUDGE_USER_PRE_HONORIFICS = """Characters:
{{characters}}

Glossary:
{{glossary}}

Evidence from accepted lines:
{{evidence}}

Earlier lines of the scene (context only, do not change them):
{{history}}

Each line to rule on is a JSON object with these fields:
"id": the id to reply with.
"speaker": who says it.
"text": the Japanese source, with engine codes like [[T0]].
"baseline": the English sentence the asking stage would save; pick 0.
"options": up to two alternatives, each with "letter" ("A" is pick 1, "B" is pick 2), "text" (the English sentence), "form" (the glossary form it uses), "reason" (why the asking stage prefers it) and "make_flexible" (true when the stage asks to make a fixed entry flexible with that option's form; the verdict action for that is "make_flexible").
"entry": the id of the glossary entry the question is about.
"draft_notes": Draft's notes on this term for this line.

Lines:
{{lines}}

Later lines of the scene (context only, do not change them):
{{preview}}

Reply with only a JSON object mapping each line id to {"text": "<one short reason>", "verdict": {"entry": <entry id>, "pick": 0, "action": "add"|"make_flexible"|"suggest"|"none", "when_note": "...", "suggestion": "..."}}:
- "pick": the number 0 for the baseline, 1 for option A, 2 for option B. A pick other than 0 needs "add" or "make_flexible".
- "when_note": for "add" and "make_flexible", the context in which the picked form is right.
- "suggestion": for "suggest", a short hint for the owner; leave it out otherwise."""

JUDGE_SYSTEM = JUDGE_SYSTEM_PRE_HONORIFICS + "Follow the style guide for honorifics and forms of address.\n"
JUDGE_USER = "Style guide:\n{{style_guide}}\n\n" + JUDGE_USER_PRE_HONORIFICS

REREVIEW_CHECK_SYSTEM = """You are a senior reviewer of an English localization of a Japanese visual novel. A Fluency editor rewrote one line of the English. You decide whether the rewrite stays.
You see the whole scene in Japanese, with the current English of the other lines, and the line under review: its Japanese, its earlier English and the Fluency rewrite. Earlier lines of the story that share words with the line are also shown; use them to resolve callbacks and who or what the line refers to when the scene alone does not say.
Rules:
1. Judge both versions against the Japanese, in the context of the whole scene. Do not assume the earlier English is right. If the earlier English misread the Japanese and the rewrite fixes it, keep the rewrite.
2. Answer "restore" (put the earlier English back) only when the rewrite has a material meaning error that the earlier English does not have:
- a wrong speaker, actor, target, referent or gender (who does, says or feels what, to or about whom);
- a flipped negation or polarity (yes and no, can and cannot, did and did not);
- a changed fact, action, object, time, place or number;
- a point of the Japanese missing from the rewrite that matters to the scene;
- a fact added that the Japanese does not support.
3. These are not meaning errors; answer "keep" for them:
- choosing "I", "we" or "you" from who is present in the scene;
- different wording, idiom or sentence order with the same meaning;
- register, politeness, contractions and voice that fit the speaker and listener;
- light connectives that add no fact;
- a lost or added hedge, softener, tone or emphasis.
4. Answer "flag" only when both versions have a material meaning error.
Judge meaning only, not style."""

REREVIEW_CHECK_USER = """Characters:
{{characters}}

Glossary:
{{glossary}}

Earlier lines of the story that share words with the line under review (for callbacks and referents):
{{recall}}

Scene (Japanese, with the current English of the other lines; ">>" marks the line under review):
{{scene}}

{{lines}}

Reply with only a JSON object mapping the line id to {"action": "keep" | "restore" | "flag", "note": "..."}. For restore and flag, the note names the material error in one sentence."""

# The grouped re-review check wording as measured: the one-line template with these edits.
_SCENE_RULE = ("You see the whole scene in Japanese, with the current English of the other lines, and the line under review: "
               "its Japanese, its earlier English and the Fluency rewrite. Earlier lines of the story that share words with "
               "the line are also shown; use them to resolve callbacks and who or what the line refers to when the scene "
               "alone does not say.")
_CHECK_GROUP_SYSTEM_EDITS = (
    ("A Fluency editor rewrote one line of the English. You decide whether the rewrite stays.",
     "A Fluency editor rewrote several lines of the English. You decide for each of them, on its own, whether the "
     "rewrite stays."),
    (_SCENE_RULE,
     "You see the scenes in Japanese, with the current English of the other lines, and the lines under review: for each, "
     "its Japanese, its earlier English and the Fluency rewrite. Earlier lines of the story that share words with them "
     "are also shown; use them to resolve callbacks and who or what a line refers to when the scene alone does not say."),
)
_CHECK_GROUP_USER_EDITS = (
    ("share words with the line under review (", "share words with the lines under review ("),
    ('Scene (Japanese, with the current English of the other lines; ">>" marks the line under review):',
     'Scenes (Japanese, with the current English of the other lines; ">> [#id]" marks a line under review, "..." marks '
     'lines left out):'),
    ("Reply with only a JSON object mapping the line id to",
     "Reply with only a JSON object mapping each line id under review to"),
)


def _anchored(text: str, edits: tuple[tuple[str, str], ...]) -> str:
    """The text with each (old, new) edit applied; ValueError names an anchor not found exactly once."""
    for old, _ in edits:
        if text.count(old) != 1:
            raise ValueError(f"anchor not found exactly once: {old[:60]!r}")
    for old, new in edits:
        text = text.replace(old, new)
    return text


def grouped_check_templates(system: str, user: str) -> tuple[str, str]:
    """The re-review check template pair reworded for several lines per call."""
    return _anchored(system, _CHECK_GROUP_SYSTEM_EDITS), _anchored(user, _CHECK_GROUP_USER_EDITS)


REREVIEW_CHECK_GROUP_SYSTEM, REREVIEW_CHECK_GROUP_USER = grouped_check_templates(REREVIEW_CHECK_SYSTEM, REREVIEW_CHECK_USER)

# The grouped Escalate wording the 2026-12-20 pilot measured: today's escalate template with these edits
# (old text, new text); each old text must occur exactly once.
_ESCALATE_GROUP_SYSTEM_EDITS = (
    ("giving a second opinion on one line of localized dialogue, with a wide view of the scene.",
     "giving a second opinion on several lines of localized dialogue from one scene, with a wide view of the scene. "
     "Decide each marked line on its own."),
    ("raised a flag or a QC issue on it.", "raised a flag or a QC issue on each of these lines."),
)
_ESCALATE_GROUP_USER_EDITS = (
    ("The line to decide is a JSON object with these fields:",
     "The scene from the first to the last line to decide (a line marked [#id] is one to decide, the rest is context "
     "only, do not change it):\n{{span}}\n\nEach line to decide is a JSON object with these fields:"),
    ('"issues": what QC found in the draft, each with a "label" and a "message".',
     '"issues": what QC found in the draft, each with a "label" and a "message".\n"box": the box size for this line.'),
    ("Line:\n{{lines}}", "Lines to decide:\n{{lines}}"),
    ("Reply with only a JSON object mapping the line id to", "Reply with only a JSON object mapping each line id to"),
)


def grouped_escalate_templates(system: str, user: str) -> tuple[str, str]:
    """The escalate template pair reworded for several lines per call; ValueError names an anchor not found once."""
    return _anchored(system, _ESCALATE_GROUP_SYSTEM_EDITS), _anchored(user, _ESCALATE_GROUP_USER_EDITS)


ESCALATE_GROUP_SYSTEM, ESCALATE_GROUP_USER = grouped_escalate_templates(ESCALATE_SYSTEM, ESCALATE_USER)

# stage -> (name, system_prompt, user_prompt_template)
DEFAULT_TEMPLATES = {
    "draft": ("Default draft", DRAFT_SYSTEM, DRAFT_USER),
    "autofix": ("Default auto-fix", AUTOFIX_SYSTEM, AUTOFIX_USER),
    "review": ("Default review", REVIEW_SYSTEM, REVIEW_USER),
    "fluency": ("Default fluency", FLUENCY_SYSTEM, FLUENCY_USER),
    "escalate": ("Default escalate", ESCALATE_SYSTEM, ESCALATE_USER),
    "escalate_group": ("Default escalate (grouped)", ESCALATE_GROUP_SYSTEM, ESCALATE_GROUP_USER),
    "judge": ("Default judge", JUDGE_SYSTEM, JUDGE_USER),
    "rereview_check": ("Default re-review check", REREVIEW_CHECK_SYSTEM, REREVIEW_CHECK_USER),
    "rereview_check_group": ("Default re-review check (grouped)", REREVIEW_CHECK_GROUP_SYSTEM, REREVIEW_CHECK_GROUP_USER),
}
