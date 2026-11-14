# Term audit: check on a dc5fl copy (2026-11-14)

Spec `docs/superpowers/specs/2026-11-14-term-audit-design.md` (Part 2), plan `docs/superpowers/plans/2026-11-14-term-audit-part2a-backend.md` (Tasks 3 and 9).

## Candidate count

SQLite backup of live `dc5fl` taken 2026-11-14 with the backup API (no active job; live `project.db` SHA-256 `4328538106df789b…` unchanged), opened on the Mac. No model call. Skip set empty (the job also skips audit and Scan keys, so it sends slightly fewer).

As the plan first wrote Step 1 (other kanji runs at `MIN_LINES` = 5):

| Kind | Candidates | Requests | In 4 lines or fewer |
|---|---|---|---|
| Katakana (2+ lines) | 557 | 140 | 354 |
| Kanji ending in a name suffix (2+ lines) | 66 | 17 | 35 |
| Other kanji (5+ lines) | 1,246 | 312 | 0 |
| Address forms (5+ lines) | 40 | 10 | 0 |
| **All** | **1,909** | **478** | 359 |

Translated lines 29,382; term lines per candidate median 9, max 681; prompt per request median 21,176 characters, max 28,108; no term over budget alone.

478 requests is over the plan's 300. A cap that keeps the candidates in most lines first would cut the rare names (2 to 4 lines), which are what the audit is for. The "other kanji" runs are almost all everyday two-character words (出来, 自分, 今日, 一緒, 時間, 本当…); the longer ones include setting terms (定期考査, 応援演説, 勧誘活動, 天体観測).

**Decision:** a plain kanji run (no name suffix) is a candidate only with at least `MIN_PLAIN_KANJI` = 3 characters (and 5 lines, as before); `AUDIT_CAP` stays `None`. Two-character setting terms (魔法, 体育) remain the Scan's, which proposes terms in 5 or more lines.

After the change:

| | Candidates | Requests |
|---|---|---|
| All | 846 (katakana 557, kanji 239 of which 66 with a suffix, address 50) | 212 |

Term lines per candidate median 5, max 336; prompt per request median 17,013 characters, max 27,671.
