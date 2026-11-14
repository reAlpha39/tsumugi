# Derived forms in glossary QC: check on copies (2026-11-14)

Spec `docs/superpowers/specs/2026-11-14-term-audit-design.md` (Part 1), plan `docs/superpowers/plans/2026-11-14-term-audit-part1-derived-forms.md` (Task 2). No model call.

## Method

SQLite backups of live `dc5` and `dc5fl` (no active job; live files untouched), copied to the Mac. For every translated line, glossary issues were computed with `main`'s word pattern (plurals only) and with the branch's (plurals and derived forms), through the real `run_qc` and `qc_env`. A line "would be sent back" when it is `accepted` and has a glossary issue (what Re-check QC does).

## Result

| Project | Lines with a glossary issue (old / new) | Accepted lines sent back (old / new) | Cleared (line, term) pairs |
|---|---|---|---|
| `dc5` | 479 / 463 | 56 / 44 | 16 |
| `dc5fl` | 11 / 11 | 0 / 0 | 0 |

No line gains an issue under the new matcher.

**Verdict: pass.** Every cleared pair renders the term:

| Term (entry) | Lines | Matched word | Judgement |
|---|---|---|---|
| ジャック (hijack) | #2961, #3040, #10431, #11755, #26354, #26357, #26368, #27452, #27990, #27993 | hijacked, hijacking | the term, inflected |
| 勧誘期間 (campaign period) | #11797, #11872, #12036 | campaigning period | the term, same sense |
| 魔力量 (amount of magic) | #21973, #21974, #23083 | amount of magical energy | the term, same sense |

## What is left

`dc5`'s remaining 44 are not inflection: 体育 rendered as PE where the entry says sports festival (19), ネエさん (13), あたしちゃん様 (5), and single lines for リバーシ, 定期考査, 学園, 兄さん, 将棋, 下僕ちゃん and お姉ちゃん. They are a different sense, an address form or a name inside a compound: glossary content for the term audit (Part 2) or the owner. On `dc5fl` the 11 are lines already in Triage: 兄さん read as "older boy" or inside "Onii-san" (6), "Mikagamisaurus", 本家, 魔法使, and two lines still saying "Mount Hayasume" (#10811, #27164), sent back by glossary entry 39 (羽休) on 2026-11-14 and waiting for the next run's Auto-fix.
