# Prepare and Setup (M2d)

**Design Specification**
**Date:** 2026-10-26
**Status:** M2d1 and M2d2 built and field-checked on D.C.5 2026-10-26 (1.5 and 1.6)
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: section 5.3 "Project setup by agent", the Setup screen in section 7, the `Proposal` fields). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M2d in `docs/superpowers/plans/2026-10-23-master-plan.md`. It reuses the list-and-detail layout, filter chips and message window built in U1, M2b and M2c, and the characters, glossary and style guide built in M2a.

---

## 1. Intent

The draft prompt is only as good as the glossary, the characters' speaking styles and the style guide it is given. M2a built the places to hold them, and VNDB fills in names, but VNDB has no speaking styles and no terms. On D.C.5 the first full draft was good, and the defects it left were glossary ones: `秤事` rendered as `Hyouji` in 11 lines and `Hakarigoto` in 11, and `あたしちゃん様` left as stiff `Atashi-chan-sama` in 22. The owner should not have to find terms like these by reading. An agent proposes the setup, the owner approves it once, and what is approved reaches every later draft prompt.

### 1.1 Goals

1. One click starts a `prepare` job that proposes glossary entries, speaking styles and a style guide revision.
2. The proposals wait for the owner. Nothing in the glossary, the characters or the style guide changes until the owner accepts.
3. The owner can accept, edit-then-accept, or reject each proposal, or accept everything in two clicks.
4. When the project already has translations, the agent sees them next to the source, so it can spot a term that was rendered two ways and propose one form.
5. Every proposal carries the agent's short reason.

### 1.2 Non-goals

- Changing an existing glossary entry or an existing speaking style. `prepare` only proposes what is missing. `GLOSSARY_CONSISTENCY` (M2e) checks lines against entries that exist.
- Re-translating lines that are already translated. An accepted term reaches the next draft prompt only. Finding and fixing old lines is M2e and M2f.
- Choosing a runner per stage in Settings, or editing the prepare prompts (M4b and M3d).
- Accepting proposals automatically. The owner approves setup once; that is the point.
- Aligning source terms to their English renderings in code. The agent judges from side-by-side samples; code only counts how often the proposed form appears.
- Making a consistent but stiff rendering natural on its own. The spike showed the agent keeps `Atashi-chan-sama`; the proposal locks it and the owner edits it in the pane if they want another form.

### 1.3 Anti-goals

- A glossary full of ordinary loanwords nobody needed to fix. A long, low-value list that the owner accepts with "Accept all" is a failure even if it works.
- A second place to edit characters or the glossary. Setup reviews proposals; Settings stays the editor.
- Anything that overwrites what the owner wrote by hand.

### 1.4 What the D.C.5 spike showed (2026-10-26)

A throwaway script pulled all 3,580 lines read-only, found candidates with the rules in 2.2, and sent the top 200 to a local `agy` (`gemini-3.8-flash-medium`) in 10 batches of 20 with 8 samples each. The D.C.5 glossary is empty, so every term was new.

- **Candidates.** 300 terms held in 5 or more lines, 266 after leaving out character names (19 katakana, 242 kanji, 6 forms of address). `秤事` ranked 12th (37 lines) and `あたしちゃん様` 29th (21 lines), so both are found and both are well inside the cap of 200, which here cut only the 66 rarest (5 to 7 lines).
- **Noise.** Of 180 answered candidates the agent proposed 22 and declined 158, and the declined list is almost all ordinary words (`今日`, `一緒`, `カレー`, `学校`). That is the anti-goal holding.
- **The two target terms.** It proposed `Hyouji` for `秤事`, with a drift note. The lines hold `Hyouji` 11 times and `Hakarigoto` 11 times, so the drift is real. For `あたしちゃん様` it proposed the current `Atashi-chan-sama` unchanged: the 22 lines are consistent, so there is no drift, the agent marked it `drift` anyway, and it did not offer a more natural form (the prompt told it to keep honorifics). A proposal can lock a term; it does not make a consistent but stiff rendering natural, and the owner edits that in the pane.
- **The drift marker is only the agent's claim.** Checked against the translations it held for `桐子` (Touko 17, Kiriko 4), `香々見島`, `競技場`, `書庫`, `修練場`, `魔力`, `本家` and `秤事`, and was wrong for `水鏡湖` (18 of 20 lines agree) and `あたしちゃん様`. So the screen shows code evidence beside it (2.3).
- **A bad proposal.** For `先生` alone it proposed `teacher`, marked `stiff`, which cuts against the style guide's kept `-sensei`. The spike prompt did not carry the style guide. The real one must.
- **One batch of 20 returned an empty reply** after 28.5k thinking tokens. Retried as two halves of 10, both succeeded (one used 21.9k thinking tokens). A batch costs 25k to 50k tokens and the 20-candidate prompts ran 18k to 23k characters, near agy's 30,000 limit.
- **Game text has U+3000 inside words** at the game's own line breaks (`秤事と　も`), and ruby readings in `《》`. Candidate finding must remove both first or it splits terms.

### 1.5 What the D.C.5 field check showed (2026-10-26)

M2d1 ran on the real server. **Run 1:** 267 candidates, 200 asked in 20 batches; the first call took 170 s and calls averaged 113 s (84,579 tokens in and 77,678 out for 6 batches). A Stop at batch 6 ended the job `cancelled` within 3 s and kept the six batches (9 proposed, 51 declined). **Run 2:** 213 candidates, so the 54 decided terms were skipped; only the pending rows were deleted; 20 batches, calls averaged 46 s (164,008 in, 88,705 out), 25 proposed, 175 declined, no failures. `秤事` and `あたしちゃん様` were both proposed, `先生` came out as `-sensei` with the style guide in the prompt, and the evidence line read "Hyouji in 11 of 37 lines". Accepting `秤事` as `Hakarigoto` and re-translating line #1478 gave "...the Hakarigoto..." with the draft's note "Applied the glossary term".

The agent's judgments vary between runs: `魔法使`, `先生` and `文化祭` were proposed in run 1 and declined in run 2, and a declined term is not asked again. Findings that changed the build: batches ran one at a time (now concurrent, 2.1); an agent note could contradict an edited English (now dropped, 2.4); one keypress acted on a row other than the one shown, not reproduced (actions now carry the shown row's id); settled rows showed editable fields (now read-only); the list was in arrival order (now most frequent first, 2.5). Not field-checked at that point: the concurrent batches and a failed or blocked batch.

**Concurrent batches, verified afterwards.** A re-run of 38 candidates in 4 batches started all four at once (replies after 90, 94, 118 and 265 s) and finished in 4 min 25 s, against 9 min 27 s one after another, with no failed request and no database lock (92,329 tokens in, 65,499 out). The same run re-asked the 25 pending proposals and the agent declined 10 of them (`同志`, `放送室`, `本家`, `ショタ`, `下僕`, `腕章`, `商店街`, `職員室`, `購買`, `生徒会長`), which are then remembered as declined. So a re-run now keeps pending rows and an explicit option asks declined terms again (2.3).

**Ask declined terms again, at full size.** 245 candidates, 200 asked in 20 batches, 4 at a time: the run took 5 min 55 s, where the 20 calls (24.9 s to 171.3 s, mean 58.4 s) add up to 19 min 29 s one after another, so about 3.3 times faster. No failed request and no database lock; 154,498 tokens in and 128,514 out. The 19 pending and 3 accepted proposals were untouched; 15 new proposals arrived and 185 terms were declined again. Seven of the ten proposals the earlier re-run had lost came back (`同志`, `放送室`, `ショタ`, `下僕`, `腕章`, `職員室`, `購買`); `本家`, `商店街` and `生徒会長` were declined again. The evidence line can read low when the agent proposes another letter case than the lines use (`astronomy club` 9 of 28, where 19 lines say `Astronomy Club`).

### 1.6 What the D.C.5 field check showed for M2d2 (2026-10-26)

One Run prepare again ran 9 batches (5 glossary of 45 undecided terms, 3 speaker batches of 5, 5 and 2, 1 style guide), 0 failures, 146,015 tokens in and 35,581 out, 43 s per call on average. It proposed 2 glossary terms and 11 speaker styles and declined `？？？`; the style guide came back with nothing to add, twice, because D.C.5's guide already says to keep the tense inside a scene and to match each character's speaking style. Only an empty guide gets a full draft (made by blanking the guide for 2 s; restored exactly). The plan's calls beyond this spec: 5 speakers per batch and at most 40 per run, a style of at most 300 characters because `names.py` cuts it there, a proposed guide of at most 8,000 characters (a longer current guide is not asked), a style guide asked on every run unless one is pending and never remembered as declined, and an Accept all that takes glossary and characters. Not seen on real data: Accept all, a successful style guide Accept, a label with no character, `Speaks like:` in the sent prompt. Sample lines are the first line of each file in turn, so some are near-empty.

## 2. What it does

### 2.1 The job

- `POST /api/projects/{slug}/prepare` creates a `Job` with stage `prepare` over the whole project and runs it on a background thread, as `POST /pipeline` does. It is refused with 409 while any other job is active (the guard `_start` already uses), and with 409 "no prepare runner" when no runner can be found.
- The runner is `stage_runners["prepare"]` when set, and otherwise `stage_runners["draft"]`. D.C.5 has only the draft runner, which is `agy-gemini`.
- The job is only ever started by a click (Setup's "Run prepare" or "Run prepare again"). It does not start by itself after the first import: v1 5.3 said it would, but the master plan's done-when for M2d is "one click after import", and an unasked agy job would also block drafting with a 409 while it ran.
- The job asks the runner in three groups of calls, in this order: glossary, characters, style guide. The failure ladder built for draft runs is line-based and is not reused. Prepare has its own, smaller one (my call, starting values from the spike in 1.4): a batch holds 10 candidates; a batch that fails or comes back empty is retried once as two halves; a batch the prompt filter blocked is retried once with 3 sample lines per candidate; a batch that still fails is recorded in the job's log and skipped. Three failed batches in a row stop the job as `failed`. Proposals from batches that succeeded are always kept. The job ends `done_with_errors` if any batch failed. Stop works through the existing stop endpoint.
- The prompts live in code next to the logic, as `speakers.py` keeps its naming prompt. They are not `PromptTemplate` rows.
- Batches run concurrently, up to `runner.max_concurrency` at a time (4 for the owner's agy runner), submitted in candidate order (field check, 1.5: one at a time a run took 15 to 40 minutes). "Three failed batches in a row" is counted in completion order. A Stop or a halt keeps the proposals of batches that finished.
- The reply form is the runners' numbered-id form (candidate k is id k, one reply object per number), as automatic speaker naming uses it. No new runner kind. Prepare needs more than `text` and `note` per reply (a category, a marker, a separate entry note), and `parse_reply` drops every other key, so `Reply` gains an optional `extra` dict holding the reply object's other keys (my call). The draft path never reads it, so its behaviour and tests do not change.
- A candidate the agent judges needs no entry is answered with `"text": "-"` and a `note` that says why (my call). Prepare reads `-` as declined. This keeps the agy runner's rule that a reply with no usable entry fails the call from firing on a batch that is correctly all declined, and on a style guide with nothing to add.

### 2.2 Candidates (found by code)

**Glossary.**
- A candidate is a katakana run of 3 or more characters, or a kanji compound that appears 5 or more times, counted over the source of dialogue and narration lines, minus a small stoplist. These are the v1 spec's thresholds and stay starting values. The source is read with the game's U+3000 line-break spaces and the `《》` ruby readings removed first (`names.py` already has helpers for plain source text).
- A third kind catches forms of address, which neither rule above can find: a run of 2 or more characters, in any script, directly followed by one or more honorific suffixes (様, ちゃん, さん, くん, 君, 先輩, 先生), that appears 5 or more times. The candidate is the whole string, so `あたしちゃん様` is one candidate. A run that is, or contains, a character name or alias is left out of all three kinds: names belong to Characters (my call, the suffix list and the 5 are starting values; the spike confirmed it removes 34 of 300).
- A term already in the glossary, or one an earlier run left pending or the owner accepted or rejected, or the agent declined, is not a candidate (unless the run asks declined terms again, 2.3).
- Candidates are ordered by how many lines hold them. At most 200 go to the runner in one prepare run (my call, a starting value so a large game cannot send thousands). Because declined candidates are remembered (2.3), running prepare again goes deeper into the list instead of re-asking the same 200. The job's summary records how many candidates there were and how many it asked about.
- Each candidate comes with up to 5 sample lines, chosen to spread across files, not the first 5. When the lines already have translations, the translation is shown beneath each sample and the cap is 8 (my calls, starting values), so a term rendered two ways is likely to show both.
- The prompt tells the agent to propose an entry only when a fixed rendering matters: a name, a place, an invented or setting-specific term, a title or form of address, a recurring phrase, or a term that is rendered inconsistently in the samples. It must leave out ordinary words, and it says why in the note. A candidate with no reply is simply not proposed. The prompt carries the project's style guide (so a proposal never undoes a kept honorific), the known character names, and the glossary entries that already exist.
- Categories are the existing four: `location`, `item`, `concept`, `other`.

**Characters.**
- A speaker is a candidate when it has no speaking style yet and the speaker has at least 20 lines (my call, a starting value).
- A speaker tag with no character is also a candidate (any line count). Its proposal carries an English name as well as a style. Accepting it creates the `Character` the way automatic naming does and runs the resolve pass.
- The request carries what the character already holds (English name, gender, notes), 10 sample lines (with translations when present), and the line count.

**Style guide.**
- One request, carrying the current style guide, the languages, and a spread of about 20 sample lines (dialogue and narration, with translations when present).
- The agent proposes the revised guide as full text plus a note naming what it added. D.C.5's guide is already good, so what it should add is what G1 found missing, such as one default narration tense across scenes. When the guide is empty it proposes a full draft. When nothing is missing, there is no proposal.

### 2.3 Proposals

- Stored as `Proposal` rows: `id`, `kind` (`glossary`, `character`, `style_guide`), `key` (the source term, the speaker tag, or `style_guide`), `payload` (JSON), `status` (`pending`, `accepted`, `rejected`, `declined`), `note` (the agent's reason), `job_id`, `created_at`. The builder may add columns the work needs.
- `declined` is the v1 spec's three statuses plus one (my call). It is the row kept for a candidate the agent answered with `-`, so a later run skips it. Declined rows are never listed on the Setup screen and are not counted in its chips.
- The `payload` of a glossary proposal holds the English, the category, the entry's own note (the text that would go into `GlossaryEntry.notes`, which `names.py` prints into every draft prompt, so it is separate from the why) and the marker the list pill reads (`drift`, `stiff` or none; it is the agent's claim). Code adds evidence it computes itself and stores with the proposal: in how many of the term's lines the proposed English appears (for `秤事`, "Hyouji in 11 of 37 lines"), so the owner can check a drift claim without reading lines. A character proposal holds the English name (only for a tag with no character) and the speaking style. A style guide proposal holds the proposed text and the text it was based on, so Accept can tell when the guide changed since.
- Running prepare again keeps the pending rows and asks only about terms never asked: it skips every `key` that is `pending`, `accepted`, `rejected` or `declined`, and every term already in the glossary. The agent's judgments vary between runs, and a re-run that deleted and re-asked the pending rows lost ten unreviewed proposals on D.C.5 (1.5). **Ask declined terms again** is an explicit option (`include_declined` on `POST /prepare`): it deletes the project's `declined` rows first and asks about those terms as well. A style guide proposal identical to a rejected one is dropped.

### 2.4 Accepting

- **Accept** writes the proposal, using whatever the owner edited in the pane, and sets it `accepted`. The pane edits the same fields the proposal holds: for a glossary entry the English, category and note; for a character the English name and speaking style; for the style guide the full text.
- A proposal is refused with 409 and a message, and stays pending, when the data it would write changed since it was made: the glossary term now exists, the character now has a speaking style, a character now holds the tag, or the style guide differs from the text the proposal was based on. The owner rejects it, or runs prepare again.
- A glossary Accept creates a `GlossaryEntry`. A character Accept sets `personality_prompt` (the "Speaking style" field), and for a tag with no character creates the character. A style guide Accept replaces `Project.style_guide`.
- What the owner accepts counts as the owner's own writing (my call, because the anti-goal is never overwriting it). A character Accept lists the fields it wrote in `user_edited_fields` (the three English name fields, and `personality_prompt`), and a character it creates has `auto_named` false. Otherwise the next VNDB import would replace a name the owner accepted: `vndb_import._set_fields` overwrites the name group of any character whose name fields are not in `user_edited_fields`.
- When the owner changes the English and leaves the note alone, the agent's note is dropped: it described the agent's English, and glossary notes are printed into every draft prompt.
- **Reject** sets `rejected`, and changes nothing else. A rejected proposal can be restored to pending.
- **Accept all** accepts every pending Glossary and Characters proposal. It leaves the Style guide alone, because accepting it replaces text. A row that would be refused stays pending and the screen reports "28 accepted, 3 skipped". **Reject remaining** rejects every pending proposal in every tab.

### 2.5 The screen

Layout A from the mockup session, 2026-10-26: list and detail pane.

- A "Setup" item in the navigation rail, between Spot-check and All lines. No count on it.
- Header: the last run's time and counts, how many candidates it checked ("200 of 640 terms checked", from the job summary, so the owner knows another run goes deeper), "Run prepare again", "Ask declined terms again", "Reject remaining", "Accept all N". While a prepare job runs, the header shows a progress line and Stop instead.
- Tabs: Glossary, Characters, Style guide, each with its pending count. Filter chips under them: Pending, Accepted, Rejected, with counts, as Needs you and Spot-check have. The default is Pending.
- The list is ordered by how many lines hold the term, most first, then by id.
- List on the left: for glossary, the Japanese term, the proposed English and a pill (Drift or Stiff from the payload's marker, otherwise its category, Accepted when accepted). For characters, the speaker, the proposed name and style start. For the style guide, one row.
- Detail on the right: the term or speaker with its line count, the agent's why, the editable fields, the sample lines (with the translation beneath when there is one, and the term highlighted), the code's evidence ("Hyouji in 11 of 37 lines") beside the agent's marker, and a pinned Accept and Reject bar. The style guide detail shows the current guide and the proposed text side by side.
- Keys: A accept, R reject, J and K move; letters do nothing while typing in a field.
- With no proposals the screen is empty with a "Run prepare" button.
- The Run screen shows a one-line note with a link to Setup, "Setup not reviewed yet: N proposals waiting", while any proposal is pending, and nothing otherwise (my call: it does not nag a project that was never prepared).
- Light and dark theme under the Paper Soft rules (flat cards, no shadow, no all-caps labels, IBM Plex Sans, monospace only for tag chips and revision ids).

### 2.6 Build order: two parts (my call)

The master plan runs a part over about 8 tasks as two. M2d is built as M2d1 and M2d2, with a D.C.5 field check after each.

- **M2d1, glossary end to end.** The `prepare` job and its route, the glossary candidates (all three kinds), `Reply.extra`, prepare's batch ladder, the `Proposal` table with the Accept, Reject, Restore and Accept all rules for glossary rows, the code evidence, the Setup screen with the Glossary tab only and its nav item. Done when: on D.C.5 one click proposes entries that include `秤事` and `あたしちゃん様`, accepting `秤事` writes a `GlossaryEntry`, and re-translating line #1478 puts that entry in its draft prompt.
- **M2d2, Characters and Style guide.** The character and style guide requests and their Accept rules (2.4), the two other tabs, and the Run screen's note. Done when: a speaker with no style gets a proposed style that Accept writes to Speaking style, a style guide proposal shows beside the current guide and Accept replaces it only while the guide is unchanged, and the Run note appears while proposals are pending.
- The tabs, chips, list, detail pane, header and keys of 2.5 are built once in M2d1 as shared components; M2d2 adds content to them. In M2d1 the Characters and Style guide tabs are not shown.

## 3. Constraints

- Tests first. Each rule gets a passing and a failing test: candidate thresholds, the form-of-address rule (`あたしちゃん様` found, a character name with 様 left out), an existing glossary term and a rejected or declined key excluded, the cap, an all-declined batch not failing on agy, the retry-once and blocked-retry steps and the three-in-a-row stop, `Reply.extra` leaving the draft tests unchanged, an accepted character surviving a VNDB import, sample spreading, translations shown only when present, a faked runner reply with a missing number, a failed batch keeping the other batches' proposals, each 409 refusal, Accept all skipping the style guide and reporting skipped rows, re-run replacing pending rows only, and a Setup route per tab.
- A runner reply is untrusted text. Names and terms pass the same cleaning automatic naming uses (`clean_speaker_name`, `FORBIDDEN_IN_NAME`) before they are stored as proposals; a glossary term or character name that fails it is dropped, not stored.
- A character the owner edited keeps its fields: `prepare` never proposes a speaking style for a character that has one, and Accept refuses when one appeared.
- The access token and API keys are never stored. The runner call is the existing runner call; no new subprocess.
- The prepare job must not run while a draft run does, and not the other way round.

## 4. Left to the builder

- The batch sizes, the exact prompts, and the stoplist.
- Where the job's progress is written (the existing `Job` fields and events are available) and how the Setup header reads it.
- The endpoint shapes beyond the start route, as long as 2.3 and 2.4 hold.
- How the three tabs share one list-and-detail component, and whether the tab is held in the URL.
- How the Run screen's note learns the pending count.
