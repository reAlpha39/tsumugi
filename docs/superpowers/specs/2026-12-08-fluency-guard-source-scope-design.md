# Fluency guard follows the line's Japanese (design)

Date: 2026-12-08. Status: approved by the owner in chat.

## Why

The Fluency guard refuses a rewrite that drops a glossary entry's English. Today it protects every entry's English on every line, whatever the Japanese says. On `dc5t4lm`, after the owner added 縁 → bond, a 絆 line whose draft reads "bond" can no longer be rewritten to "ties": the rewrite is refused and a drafted line is flagged into Triage. Measured on the dc5t4lm snapshot: 952 lines hold a protected English form whose entry the line's Japanese does not mention, 39 of them from the five entries added on 2026-12-08. Both research rounds of 2026-12-08 (`.superpowers/short-terms/research-improve-*`) put this fix first.

## Change

- `guard_terms` takes the line's plain source (the text glossary QC matches in, `glossary_source`). An entry is protected on a line only when that source mentions it, by the same rule prompts and QC use: `source_mentioned` with the entry's exclusions and the other entries as longer terms.
- An entry whose source term is a character key (name or alias) or a part of a character's name stays protected on every line: Japanese often omits a name the English needs.
- Protection is the union over the entries kept, so a form two entries share stays protected when either is kept.
- A source that no longer parses (`glossary_source` returns None) keeps today's behaviour: every entry is protected.
- The group rebuild in `apply_fluency` for a proposed new form uses the same filter.

## Not changed

QC, Auto-fix, prompts, the placeholder and honorific checks, the treatment of human-reviewed lines.

## Check after deploy

In the next run on dc5t4lm or dc5fl, no Fluency note "Dropped ..." names an English form on a line whose Japanese holds no entry with that form.
