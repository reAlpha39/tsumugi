# Draft quote escaping (2026-11-24)

## Why

`hy-mt3-30b-a3b` (Tencent Hy-MT3 30B-A3B, Q4_K_M GGUF on LM Studio at `192.168.1.2:1234`) answers the shared Draft prompt with the asked-for JSON, but on a line wrapped in 「」 it writes the English quote marks raw: `"text": ""Lick!""`. In today's LM Studio log (56 one-line calls) 8 replies could not be read by `parse_reply`: 7 for this reason, 1 a runaway repetition. With Structured output on, the JSON is always valid, but the same lines come back as `"text": ""` (the output grammar takes the raw opening quote as the end of the string): 6 of 12 answered on the six problem lines.

Adding one sentence to the Draft user template fixed it in the measurement (Structured output on):

- Prompt Studio Try, the six problem lines (`niizumalc` #7722, #11977, #28452; `kamimachisana-2` #2765, #6535, #10037), two tries each: 12 of 12 answered, against 6 of 12 without the sentence.
- One 20-line Draft call on copies of `kamimachisana-2` (around #6535) and `niizumalc` (around #28452): 20 of 20 in both, against 19 of 20 without the sentence (the chunk's first line missing each time). About 3.3k tokens in, 1.1k to 1.3k out, 40 s per call, so `chunk_size` 30 fits the model's 8192-token context.

The sentence, as measured:

```
Inside the JSON strings, write every double quote as \" (a spoken line reads "text": "\"Huh?\""). Never leave "text" empty.
```

## Decision

The default Draft user template gains that sentence, verbatim, after its reply instruction (separated by a blank line). Nothing else changes: no new setting, no new variable, no parser change, other stages untouched.

`open_db` upgrades an untouched old default Draft template (system and user both exactly the previous default) to the new one, through the existing `_upgrade_defaults`; an edited template stays as the owner left it. The previous default user text is kept as a named constant for that upgrade. On 2026-11-24 all 34 projects on the Windows box use the default Draft template, so all of them take the sentence on their next open.

## Approaches considered

1. **The sentence in the shared default Draft template (chosen).** One sentence and one upgrade step. Every Draft runner sees it; a model that already escapes quotes loses nothing, since the sentence only restates JSON escaping and the base style guide already asks for straight double quotes around a 「」 line.
2. **Per-runner prompt templates.** Only hy-mt3 would see the sentence. Deferred: it needs storage keyed by runner, a place in the runner editor, and a rebuilt request whenever a call moves to the Fallback runner, which is too much for one sentence. Revisit when a model needs more than a sentence.
3. **A lenient parser that repairs `""X""`.** Rejected: it only helps with Structured output off, and with it on the grammar already turns the same mistake into an empty text, which no parser can repair.

## Non-goals

- No change to Review, Fluency, Auto-fix, Escalate or Judge templates (hy-mt3 is a translation model and only runs Draft).
- No sampling settings for hy-mt3 (the README's temperature 0.7, top_p 1.0, repeat penalty 1.0 for 30B-A3B are set in LM Studio, not sent by the app). The one runaway repetition is not addressed here.
- Translation quality of hy-mt3 is not measured here (two wrong renderings were seen in the chunk test: 前張り as "pre-stretch", and #6543's "a whole day with Sana").

## Checks

- Tests: the default Draft user template ends with the sentence; an untouched previous default upgrades on open; an edited Draft template stays; a pre-notes default still upgrades to the current default.
- Field check on the Windows box after deploying: Prompt Studio's Draft tab shows the sentence and reads as the default on a project; Try on hy-mt3 with the six lines answers 12 of 12; Try on the main Draft runners (`gemini-3.8-flash-medium`, `deepseek-4-1-1017`, `vertex-gemini-3.8-flash`) on three quoted lines each still answers every line with the quotes as before.

## State left by the measurement

`hy-mt3-30b-a3b` has JSON mode and Structured output on (turned on 2026-11-24 for the measurement; the sentence was measured only with them on). No stage slot uses that runner yet. No project data changed: Try writes nothing, and the 20-line calls ran on temporary copies of the project databases.
