# Bounded overflow retry

The Review/wrap experiment supports one further Auto-fix attempt after a candidate still overflows. Implement this in Auto-fix only, without changing runners, templates, QC thresholds or defaults. Send the rejected candidate and its QC messages, alongside the normal source, glossary, style and context. Mask engine tags. Do not add measured row payloads.

Retry only an overflow-only line whose first candidate also has overflow only, makes no strict QC progress, and has not already been restored by Review. Skip fallback/reduced-context answers and lines changed by the owner while the call was outstanding. Respect Pause and Stop. One logical QC retry per line, using existing transport/missing-reply handling. A second unsuitable candidate is refused by existing guards.

Save once per line, count one selected/fixed/kept decision, and record both calls' usage. Existing re-review and restore protection apply to successful repairs. No new setting or UI.

Separately, test a fact-focused Review instruction on the frozen cases without changing live prompts or assignments. Apply max_concurrency=1 to AGY configurations on the owner's Windows machine and verify the saved configuration; overlapping jobs still need to be avoided.
