# Accented letters on cp932 engines, and a notice for lines that ship as Japanese

Date: 2026-12-19. Status: reviewed (opus, approve with changes; changes applied, see "Review").

## Problem

Found on `one-night-after` (BGI): `prologue_01.bgi` line 56 shows Japanese in game. Its translation holds `é`, and QC
reads "The game's text encoding cannot store: é" (rule `ENCODING`, added 2026-12-17). Two causes:

1. **The line is left out without a word.** `collect_exports` (`app/patching.py`) skips every line with
   `qc_status == "error"`, so it ships as the original Japanese. The Patch page's "What ships" card says only
   `N errors. They ship as the original Japanese.`: a count of every QC error, with no way to see which lines.
   Build and Install say nothing. The owner built, installed and found the line in game.
2. **`é` should not be an error at all.** An accented Latin letter in English (café, Pokémon, résumé, a name such
   as Renée) has a plain-letter form any player reads the same. The export already swaps `—` for `―`
   (`LOOKALIKES` in `app/engines/bgi/encoding.py`); accented letters get no swap, so they fail QC.

## Decisions

### A. Accented letters and two common neighbours export as a stored character

- A character Shift-JIS cannot store (`_stores` false) that is a letter (Unicode category `L*`) and whose NFKD form,
  with combining marks removed, is one ASCII letter, exports as that letter: `é` to `e`, `Ñ` to `N`, `ü` to `u`,
  `ſ` to `s`, `ª` to `a`. One character in, one out, so wrapping and box length are unchanged.
- Measured on U+00A0 to U+024F: 424 code points cp932 cannot store, 247 of them are swapped by this rule. Still an
  `ENCODING` error: `æ œ ß ø ð þ ł đ` and other letters with no decomposition, symbols (`¡ ¿ © ® « »`), and
  superscript digits and fractions (`² ½`, not letters). `× ÷ ° ± §` are stored by cp932 already.
- The rule also swaps letters outside that range, which is wanted: modifier and superscript letters (`1ˢᵗ` to `1st`,
  `ⁿ` to `n`), letterlike symbols (`ℓ` to `l`, `ℝ` to `R`, Kelvin sign to `K`) and the mathematical alphanumerics
  (U+1D400 on).
- `LOOKALIKES` gains two one-for-one swaps models emit: no-break space U+00A0 to a space, en dash `–` U+2013 to `-`.
- The swap is one function per character beside `LOOKALIKES`, used in the two places the dash swap is:
  `with_lookalikes` (message body and speaker on export) and `unstorable` (QC). So for message bodies QC and Build
  agree: a body QC passes, the Build stores. QC never checks speakers; a speaker named Renée stops refusing the
  Build, a speaker with `ø` still refuses it loudly (422 naming the line), as today.
- The stored translation keeps `é`. Only the exported script and the QC check see the plain letter. No QC warning
  is added for the swap.
- Applies to every engine whose `writes_cp932()` is true: BGI, Siglus, Yu-ris, AdvHD and Hibiki (not Kirikiri or
  Artemis). An AdvHD UTF-16 game, which could store `é`, gets `e` too; accepted.
- The comments that say otherwise are updated: the module docstring of `encoding.py` (`é` raises) and the
  `LOOKALIKES` comment ("Anything else unencodable still fails the build").

### B. The Patch page names the lines that ship as Japanese

- `patching.readiness()` (not `queries.progress()`, which also feeds the project list and the run sidebar) returns
  `progress(db)` plus `error_lines`: up to `ERROR_LINES_SHOWN` (20) of the lines matching exactly the `errors`
  condition (`Line.status != ORPHANED` and `qc_status == "error"`), ordered by `ScriptFile.relative_path` then
  `Line.ordinal` as `collect_exports` orders them, each `{id, file, label}` (`label` is `qc_label` of the line's
  first error issue, such as `Encoding`). Every live status is listed: a `reviewed` or `approved` line with an error
  never reaches Triage (`needs_you_filter` needs `drafted`), so this list is the only place it shows. `errors` stays
  the full count, so `errors - len(error_lines)` is what `and N more` reads.
- Frontend type: `Readiness` becomes `Progress & { error_lines: ErrorLine[] }` (today `Readiness = Progress`).
- "What ships" keeps its errors row and lists `error_lines` under it: `#<id>` linking to `/p/<slug>/lines?line=<id>`
  (the existing deep link, which opens any line in its scene), the file and the label. When `errors` is more than
  the list, the row ends with `and N more`.
- The Build writes the number of lines it left out for a QC error (`readiness.errors` at that moment) into the build
  record as `errors_left_out`, beside `built_at`; `build_policy_matches` ignores the key. Install's reply gains
  `errors_left_out` from that record (absent in a record from before this change: no note). A Re-check QC changes
  `qc_status` without a revision, so the page's current readiness can disagree with the patch being installed;
  the record is what the patch holds.
- After a Build that succeeds, when its `readiness.errors > 0`, the outcome adds one line:
  `N lines have QC errors and ship as the original Japanese.` After an Install, the same line uses the reply's
  `errors_left_out`.
- No change to what is exported: a line with a QC error still ships as Japanese.

## After deploy

Lines already stored with an `ENCODING` error for an accented letter keep that error until QC runs on them again.
On each cp932 project, `one-night-after` first, run Re-check QC's preview first (it re-runs every rule on every
translated line and can send accepted lines back for other stale reasons, as it did on `dc5`), then Re-check. This
change only removes issues, so it moves such a line out of error (to clean, or to warning when other issues remain).

## Tests

- Backend, `encoding`:
  - `é`, `Ñ` and `1ˢᵗ` become `e`, `N` and `1st` in `with_lookalikes` (body and speaker) and are not in
    `unstorable`; `æ`, `ß`, `ø`, `½` and an emoji still are; `—` still becomes `―`; U+00A0 becomes a space and `–`
    becomes `-`; a Japanese line is unchanged.
  - Agreement: for every code point in U+00A0 to U+024F and a few above (`ˢ ℓ ℝ`), `unstorable(text)` is empty
    exactly when `unencodable(with_lookalikes(...))` is empty for a message with that body.
- Backend, QC: a cp932 project's translation `Café time` has no `ENCODING` issue; `Bjørn` still does.
- Backend, patching:
  - a BGI build with the translation `café` and the speaker `Renée` exports `cafe` and `Renee`;
  - readiness lists error lines with id, file and label, at most 20, in script order, including a `reviewed` and an
    `approved` line, leaving out an orphaned one; `errors` counts them all;
  - `progress()` has no `error_lines`;
  - the build record holds `errors_left_out`, `build_policy_matches` still matches with it, and Install's reply
    returns it (and leaves it out for an older record).
- Frontend, Patch page (fixtures in `PatchPage.test.tsx` updated): the error lines render as `#id` links to
  `?line=<id>`, `and N more` shows past 20, the Build note follows the Build's readiness and the Install note
  follows the Install reply's `errors_left_out`, not the page's readiness.

## Field check

On `one-night-after`: Re-check QC preview, then Re-check; line 56 of `prologue_01.bgi` is out of error; Build;
What ships lists no `Encoding` line; Install and read line 56 in game with `e` for `é`. The Patch page in Light and
Dark at 896 and 1440 px with a few error lines listed.

## Not in this part

- Swapping letters with no decomposition (`æ` to `ae`, `ß` to `ss`): the length changes, which the wrap already
  counted. Add if a game needs it.
- Decomposed accents (`e` followed by U+0301): still an error, QC shows the lone mark. Normalising the whole text
  to NFC would also remap CJK compatibility ideographs, so it needs its own rule.
- A project-wide error filter on Scripts (Scripts shows lines only for a scene or a search).
- Stopping or confirming an Install when errors exist.
- The `Encoding` label has no Triage reason group (`needs_reasons.py`), so drafted `ENCODING` lines sit under no
  Triage filter chip. Pre-existing.

## Review

Opus review 2026-12-19, verdict approve with changes. Applied: the Install note reads a count the Build records
(the page's readiness can disagree with the installed patch); `error_lines` covers every live status and the spec
says why; the measured count corrected from 254 to 247; `error_lines` added in `readiness()` only, matching the
`errors` condition, ordered as the export, `ordinal` dropped; swaps above U+024F listed and tested; NBSP and en
dash added; QC and Build agreement limited to bodies; Re-check advice says preview first; the stale comments in
`encoding.py`; decomposed accents and the Triage reason group listed as not in this part. Verified by the reviewer:
the engines that write cp932, `with_lookalikes` runs before every adapter's own check, no path ships an `ENCODING`
line corrupted, `qc_label` reads the stored issue shape, `?line=<id>` opens any line.
