# Glossary judge: Reference and Pipeline decide terms together (draft)

Status: written up after discussion and a builder check, 2026-11-05. Awaiting the owner's approval; not planned. Items marked "Claude's call" are recommendations the owner has not ruled on yet; the owner's rulings are marked as such.

## The problem

Reference (glossary, characters, style guide) is a one-way rule today. A glossary entry holds one English (`GlossaryEntry.target_term`) and every stage enforces it:

- every prompt carries `source → target` and the draft templates say "Follow the glossary and the style guide exactly";
- Review treats a "glossary violation" as a real error to rewrite;
- `fluency_guard.py` refuses a Fluency rewrite that drops a glossary target and flags the line;
- QC's `GLOSSARY_CONSISTENCY` warns on any line whose English lacks the exact target, which sends an accepted line back to `drafted`;
- Auto-fix then repairs the line toward the target.

That keeps names consistent, but it fights naturalness wherever a term needs more than one English. `あたしちゃん様` on D.C.5 is the example: a character's third-person self-reference that reads best as "Atashi-chan-sama" in one sentence and as "the great me" or "yours truly" in another. With one target it came out as "Atashi-chan-sama" 22 times: consistent and stiff (master plan, G1 notes).

On top of that, every glossary and character proposal waits for the owner's click. On `dc5`, 36 glossary proposals sat pending for days.

## The idea

The runners decide terms together, each in its own role, the way a main agent calls a subagent:

- **Fluency owns the sentence.** When the listed form reads stiff, it asks the judge once, sending full-sentence options with its reasons.
- **The judge owns the glossary entry.** It is called like a subagent (fresh context, narrow question) but rules like a judge: it picks one of the options and decides whether the entry gains a form. Fluency cannot overrule it.
- **Draft leaves notes** on terms for the judge. **Review and Escalate** ask the judge too, within their own roles.
- **The owner** sees only what the judge flags, and can undo anything the judge did.

The judge has evidence the asking stage lacks: how the term is used across the game, each form's "when" note, the speaker's speaking style and Draft's notes. That is what makes a second call worth it, also when the judge runs on the same model as the stage that asks (different role, different information, fresh context: the same reason a Sonnet main agent with a Sonnet subagent works).

The same judge settles the Scan's glossary proposals, so those stop waiting for the owner too. Character proposals keep waiting for the owner in this part.

It is built as two layers (Claude's call):

- **Notes layer, always on.** Draft leaves term notes; Fluency and Escalate read the notes on their lines; entries can be flexible.
- **Judge layer, on when the Judge slot is set.** Adds the verdict call on top of the notes layer. With the Judge slot Off, the notes layer alone runs, and a form used without a verdict stays pending until the owner rules on it.

One flow with one optional step is less code and fewer behaviours to test than two separate modes, and the notes help Fluency in both.

## How it works today

```mermaid
flowchart TD
    subgraph REF["Reference (today)"]
        S["Scan / Rescan"] --> SG{"Style guide empty?"}
        SG -- yes --> SGW["Write it from the base guide<br/>and accept it"]
        SG -- no --> B
        SGW --> B["Glossary and character batches<br/>(Reference runner, fallback if set)"]
        B --> P["Proposals saved as pending"]
        P --> O{"Owner reviews each one"}
        O -- "Accept / Edit" --> G[("Glossary entry:<br/>ONE English per term")]
        O -- Reject --> X["rejected"]
    end

    subgraph PIPE["Pipeline (today)"]
        D["Draft<br/>'follow the glossary exactly'"] --> R["Review<br/>glossary violation = error"]
        R --> F["Fluency<br/>guard refuses dropping a glossary term"]
        F --> Q{"QC: exact English present?"}
        Q -- no --> AF["Auto-fix<br/>forces the glossary English"]
        AF --> RR["Re-review"]
        Q -- yes --> RR
        RR --> E["Escalate"] --> ACC["accepted"]
    end

    G -- "every prompt" --> D
    G -- "every check" --> Q
    G -- "Accept starts a QC re-check:<br/>disagreeing lines go back to drafted" --> Q
```

Information only flows from Reference into the Pipeline. Nothing the Pipeline learns about a term reaches the glossary.

## How it would work

### Judge On (notes layer + judge layer)

```mermaid
flowchart TD
    subgraph REF["Reference"]
        S["Scan / Rescan<br/>(Reference runner)"] --> P["Proposals: main form,<br/>kind fixed or flexible, reason"]
        P --> KIND{"Code rules:<br/>a known character's name, or unsure?"}
        KIND -- "yes: forced to fixed" --> JS
        KIND -- "no: kind as proposed" --> JS
        JS{"JUDGE<br/>checks the English and the kind"} -- "accept / edit" --> GATE{"Code gate:<br/>name reading with nothing backing it?"}
        GATE -- no --> G[("Glossary entry<br/>fixed: one English<br/>flexible: up to 4 forms with when-notes,<br/>+ suggestions")]
        GATE -- yes --> FL["Flagged for the owner"]
        JS -- flag --> FL
        FL --> OWN{"Owner"}
        OWN -- "accept / edit / reject /<br/>switch kind / roll back a form" --> G
    end

    subgraph PIPE["Pipeline"]
        D["DRAFT<br/>picks the listed form whose when-note fits"] --> R["REVIEW<br/>doubts a form?"]
        R --> F["FLUENCY<br/>reads Draft's notes on its lines.<br/>Listed form stiff?"]
        F --> Q{"QC: a listed form present?"}
        Q -- no --> AF["Auto-fix"] --> RR["Re-review"]
        Q -- yes --> RR
        RR --> E["ESCALATE<br/>flagged lines, reads Draft's notes"]
        E --> ACC["Accepted at the end of the run"]
    end

    G -- "entry: kind, forms, when-notes, suggestions" --> D
    D -- "term note: 'a boast here, main form reads stiff'" --> N[("Term notes")]
    N --> F
    N --> E
    R -- "which listed form fits?<br/>(baseline + 1 listed option)" --> JP
    F -- "baseline + up to 2 new-form options,<br/>each a full sentence with a reason" --> JP
    E -- "baseline + up to 2 options" --> JP
    N --> JP
    JP{"JUDGE<br/>one call per chunk, one verdict,<br/>no second round"} -- "pick: the sentence to save" --> SAVE["Stage saves the picked sentence<br/>(baseline when none fits or the call fails)"]
    SAVE --> Q
    JP -- "add / make flexible / suggest" --> G
    JP -- "cap of 4 reached,<br/>or a character's name asked to be flexible" --> FL
```

### Judge Off (notes layer only)

```mermaid
flowchart TD
    subgraph REF["Reference"]
        S["Scan / Rescan<br/>(Reference runner)"] --> P["Proposals: main form,<br/>kind fixed or flexible, reason"]
        P --> KIND{"Code rules:<br/>a known character's name, or unsure?"}
        KIND -- "yes: forced to fixed" --> PEND["Proposals pending"]
        KIND -- "no: kind as proposed" --> PEND
        PEND --> OWN{"Owner, as today"}
        OWN -- "accept / edit" --> G[("Glossary entry<br/>fixed: one English<br/>flexible: listed forms + PENDING forms,<br/>up to 4 together")]
        OWN -- reject --> X["rejected"]
        G --> PF["Pending forms on Reference<br/>with Draft's note, Fluency's reason and the line"]
        PF --> OWN2{"Owner rules once per form"}
        OWN2 -- "keep: becomes listed,<br/>owner writes the when-note" --> G
        OWN2 -- "roll back: QC re-check sends<br/>lines that used it back to drafted" --> G
    end

    subgraph PIPE["Pipeline"]
        D["DRAFT<br/>picks the listed form whose when-note fits"] --> R["REVIEW<br/>flags a doubtful form, as today"]
        R --> F["FLUENCY<br/>reads Draft's notes, the listed and pending forms"]
        F --> W{"Wants a form<br/>that is not listed or pending?"}
        W -- no --> KEEP["Uses a listed or pending form"]
        W -- yes --> BACK{"Draft's note on THIS line backs it,<br/>and the entry is under the cap?"}
        BACK -- yes --> NEWF["Saves the rewrite.<br/>The form becomes PENDING on the entry"]
        BACK -- no --> REF2["Rewrite refused, line flagged<br/>(today's guard)"]
        KEEP --> Q{"QC: a listed or pending form present?"}
        NEWF --> Q
        Q -- no --> AF["Auto-fix"] --> RR["Re-review"]
        Q -- yes --> RR
        REF2 --> E
        RR --> E["ESCALATE<br/>flagged lines: same rule as Fluency<br/>(a new form only with Draft's note behind it)"]
        E --> ACC["Accepted at the end of the run.<br/>Never held for a pending form"]
    end

    G -- "entry: kind, listed and pending forms, when-notes" --> D
    D -- "term note" --> N[("Term notes")]
    N --> F
    N --> E
    NEWF -- "pending form + both notes + the line" --> PF
```

### On and Off side by side

|                          | Judge On                                                    | Judge Off                                                                 |
| ------------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------- |
| Scan proposals           | judged; only flagged ones reach the owner                   | wait for the owner, as today                                              |
| Draft                    | picks a listed form, leaves term notes                      | same                                                                      |
| Review doubts a form     | asks the judge                                              | flags the line, as today                                                  |
| Fluency wants a new form | asks the judge with options; the verdict picks the sentence | allowed only when Draft's note on that line backs it; the form is pending |
| Who rules on a new form  | the judge, during the run                                   | the owner, after the line has shipped, once per form                      |
| A line waiting on a term | never                                                       | never                                                                     |
| Extra model calls        | one judge call per chunk that asks                          | none                                                                      |

## The judge

### What it is

- One role for the whole run: every file and every stage asks the same judge about the same entry.
- Called like a subagent: a fresh call with its own prompt and only the evidence it is given.
- Rules like a judge: its verdict stands. There is no second round. The asking stage has already said everything it had in the options and reasons.
- Never writes a sentence. Fluency, Review and Escalate own the wording. The judge only chooses among the full sentences it is given and rules on the entry.

### Why one verdict and not a conversation

- A second round is where models give in: the judge tends to agree to end the dispute, which is the rubber stamp this design must avoid.
- Each agy call carries about 24K tokens of overhead; one call per chunk is predictable, rounds multiply on exactly the hardest lines.
- No conversation state between calls: Stop, failures and tests work as they do for every other stage.
- A live exchange only helps when the meaning itself is unclear, and those lines belong with the owner.

### The question (one per term per line, batched per chunk)

The asking stage sends, for each line where it wants a say on a term:

- the term and the line id;
- **a baseline**: the full sentence with a listed form (for Fluency, its own polished sentence using the listed form);
- **up to 2 options**: the full sentence with another form, each with its reason;
- for a fixed entry, the option may be a "make this flexible" request instead, with its reason.

Review sends listed forms only: "is the form in this line right, or would listed form X fit better?", as a baseline and one option.

### What the judge sees

- the entry: kind, forms, when-notes, suggestions;
- how often each form appears in accepted lines, and 3 of those lines per form, from different scenes;
- the speaker's speaking style (`Character.personality_prompt`);
- the line in Japanese, its speaker and its neighbours;
- Draft's notes on this term (the newest few);
- the baseline, the options and their reasons.

### The verdict

For each question:

- **pick**: which sentence to save (the baseline or an option);
- **entry**: one of
  - `add`: the picked option's form joins the entry, with a when-note;
  - `make_flexible`: a fixed entry becomes flexible and gains the form;
  - `suggest`: no new form, but a hint on the entry ("consider 'yours truly' for smug asides") that later prompts show as a hint, never as a listed form;
  - `none`;
- **reason**: one short sentence.

If no option fits, the judge picks the baseline. The line ships with the listed form; it is never held.

### Limits (Claude's calls)

- **At most 4 forms per entry**, each with a when-note that differs from the others. A fifth means merging or replacing one, which the judge cannot do: it picks the baseline and flags the entry for the owner. Without a cap the entry turns into a pile of synonyms.
- **A fixed entry that names a known character never becomes flexible** by the judge. The request is flagged for the owner.
- **Entry writes go one at a time.** Files run in parallel, so two chunks can rule on the same entry at once; the write re-checks the cap and duplicates against the entry as it is at that moment.
- **A failed or empty judge call** saves the baseline, changes nothing on the entry and records a note. The line is never blocked on the judge.
- **No fallback runner** for the judge, like Review, Fluency and Escalate.

### The judge's prompts (Claude's calls)

- **The term verdict gets its own prompt template**, stage `judge`, a `PromptTemplate` row seeded with a default like Draft, Review, Fluency, Auto-fix and Escalate, editable in Prompt Studio with Restore. Why: it is a Pipeline role whose strictness the owner may want to tune, and Prompt Studio already gives every stage that.
  - Its variables: the entry (kind, forms, when-notes, suggestions), the usage counts and evidence lines, the speaker's speaking style, the line with its speaker and neighbours, Draft's notes, and the questions (baseline, options, reasons). `STAGE_VARIABLES` gains a `judge` set.
  - What the default must say: rule like a judge; pick only among the given sentences and never write a new one; keep the baseline unless an option is clearly better for this line; add a form only when its context differs from every existing when-note; the asking stage always prefers its own option, so weigh the evidence, not the asker's confidence; one short reason; the JSON reply shape.
  - A reply that does not parse counts as a failed judge call: the baseline is saved.
- **Judging Scan proposals uses a prompt in code**, beside the Scan's own (`prepare.py` `SYSTEM`), not a template. Why: the Scan's prompts are code constants today, and nothing has asked to edit them.
- **The asking stages' default templates change too**: Draft (pick by when-note, leave a term note), Review (ask which listed form fits), Fluency and Escalate (send a baseline and options with reasons). `open_db` already upgrades templates still at their default. A project whose template the owner customised keeps it, and that stage simply does not ask or leave notes until the owner restores it or adds the instructions.

## Who may ask the judge

Claude's call: only stages with the right role may bring a new form; the others ask within listed forms or only leave notes.

| Stage    | What it may do                                                                                                                                                                            | Why                                                                                                                                                                                                                                                                                                                                                     |
| -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Draft    | Pick the listed form whose when-note fits; leave a term note ("a boast here, the main form reads stiff"). Never a new form.                                                               | It sees every line first, so it is a good sensor, but it is the weakest judge of wording: 30 lines per call on the cheapest runner (on `dc5`, `index-translate-35b-a3b`, which already ignores the asked-for reply shape). Letting it propose forms would invent one per line. The note is optional, so a runner that returns no notes still works. |
| Review   | Ask which listed form fits, instead of flagging a form it doubts. Never a new form.                                                                                                       | It checks meaning against the Japanese. Asking the judge instead of flagging settles most doubts between agents rather than in Triage.                                                                                                                                                                                                                  |
| Fluency  | Read Draft's notes on its lines. Judge On: ask with a baseline and up to 2 new-form options. Judge Off: use a new form only when Draft's note on that line backs it; the form is pending. | Naturalness is its job, and it reads a finished draft with English neighbours. It is where the clash shows today (the guard throws away "the great me"). It speaks only where a line reads badly, so its questions are few and grounded.                                                                                                                |
| Escalate | Read Draft's notes. Judge On: ask with a baseline and up to 2 new-form options, for the flagged lines it is given. Judge Off: the same rule as Fluency.                                   | Widest context and strongest runner, on lines already in trouble.                                                                                                                                                                                                                                                                                       |

With Fluency Off, new forms come only from Escalate; a flexible entry then works mostly as a list the owner extends on Reference.

With the Judge Off, a Draft runner that returns no notes (such as `index-translate-35b-a3b`) means no new forms at all: nothing backs Fluency's idea, so only listed forms are used.

## Fixed or flexible

Every glossary proposal from the Scan carries a kind, `fixed` or `flexible`, with a reason. The judge checks the kind with the English. Claude's calls:

- **Fixed** when the term names one thing: a person, a place, an organisation, an item, a setting term such as `秤事`.
- **Flexible** when the term is a way of speaking: a self-reference such as `あたしちゃん様`, a form of address, a title used as a nickname, a catchphrase. A `stiff` marker on such a term is a strong hint.
- **Rules in code, over the model:** a known character's name is always fixed, and an unsure answer is fixed (today's behaviour, so a wrong guess costs nothing new).
- **The Scan proposes the main form only.** Other forms come from the Pipeline with real lines behind them, not from guesses over untranslated samples.
- **A wrong kind is corrected from both sides:** Fluency or Escalate can send a "make this flexible" option to the judge, and the owner can switch an entry's kind on Reference.

What changes for each kind across the Pipeline:

| Place         | Fixed entry                           | Flexible entry                                                                                                         |
| ------------- | ------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Prompt        | `source → target (notes)` as today | the listed and pending forms with their when-notes, suggestions as hints, Draft's notes for Fluency and Escalate       |
| Review        | a wrong form is an error, as today    | Judge On: asks the judge which listed form fits. Judge Off: flags, as today                                            |
| Fluency guard | refuses dropping the target, as today | accepts any listed or pending form; a new form through the judge (On) or with Draft's note on the line behind it (Off); honorifics inside the swapped form are not counted as dropped (owner's ruling) |
| QC            | exact target required, as today       | any listed or pending form counts                                                                                      |
| Auto-fix      | repairs toward the target, as today   | repairs toward the listed form whose when-note fits                                                                    |

## One line, end to end

The line (愛乃亜, D.C.5):

> 「ふん。なかなか起きないのが悪いんじゃない。そのせ　いであたしちゃん様が頼まれたんだから。感謝しなさ　いよ」

The stage rules below are read from the code (`pipeline.py`, `fluency.py`, `queries.py`). The English texts are examples. The two full-width spaces inside words (`せ　い`, `さ　い`) look like the game's own wrapping; how the parser treats them was not checked for this note.

### Today

```mermaid
flowchart TD
    subgraph REF["Reference"]
        S1["Scan finds あたしちゃん様 in 22 lines"] --> S2["Proposal: 'Atashi-chan-sama'"]
        S2 --> S3["Owner accepts"]
        S3 --> G[("Glossary: あたしちゃん様 → Atashi-chan-sama<br/>one English, no alternatives")]
    end

    G --> D1
    subgraph DRAFT["Draft"]
        D1["Prompt carries the entry and<br/>'Follow the glossary exactly'"] --> D2["'Hmph. It's your own fault for not getting up.<br/>That's why Atashi-chan-sama got asked.<br/>You should be grateful!'"]
        D2 --> D3{"QC"}
        D3 --> D4["Clean: Atashi-chan-sama present,<br/>fits the 46 x 3 box. Status drafted"]
    end

    D4 --> R1
    subgraph REVIEW["Review"]
        R1["Compares with the Japanese:<br/>meaning right, glossary followed"] --> R2["keep"]
    end

    R2 --> F1
    subgraph FLUENCY["Fluency"]
        F1["Proposes: 'Hmph. Your own fault for sleeping in.<br/>That's why the great me got dragged into this.<br/>Be grateful!'"] --> F2{"Guard: is every glossary term still there?"}
        F2 -- "no: Atashi-chan-sama dropped" --> F3["Rewrite refused, the draft stays.<br/>Line FLAGGED with the proposal in the note"]
    end

    F3 --> SKIP["Auto-fix: skipped (QC is clean)<br/>Re-review: skipped (flagged, not rewritten)"]
    SKIP --> E1
    subgraph ESCALATE["Escalate"]
        E1["Picks the line because it holds a flag.<br/>Prompt still says 'follow the glossary exactly'"] --> E2["Keeps or rewrites with Atashi-chan-sama"]
        E2 --> E3["Flag cleared"]
    end

    E3 --> ACC{"End of run: drafted, QC clean, no flags,<br/>reviewed and polished?"}
    ACC -- yes --> OUT["ACCEPTED: 'That's why Atashi-chan-sama got asked.'<br/>The natural wording Fluency found is lost"]
```

Two calls (Fluency and Escalate) were spent arguing with the glossary, and the stiff wording won. The next 21 lines with `あたしちゃん様` go the same way.

### With the judge

```mermaid
sequenceDiagram
    participant Sc as Scan
    participant J as Judge
    participant Gl as Entry あたしちゃん様
    participant Dr as Draft
    participant Fl as Fluency
    participant Own as Owner

    Sc->>J: proposal 'Atashi-chan-sama', kind flexible (her self-reference, marker stiff)
    J->>Gl: accept. Main form 'Atashi-chan-sama', when: she names herself proudly
    Dr->>Gl: reads the entry for line #1201
    Dr->>Dr: drafts with 'Atashi-chan-sama' (the only listed form)
    Dr->>Gl: term note: a boast here, the main form reads stiff
    Fl->>J: line #1201. Baseline: '...That's why Atashi-chan-sama got asked...'
    Fl->>J: option A: '...That's why the great me got dragged into this...' (a boast, the name reads stiff)
    J->>J: weighs usage across the game, her speaking style, Draft's note
    J->>Fl: pick A. Entry: add 'the great me', when: boasting, exclamations
    J->>Gl: form added (marked: added by the judge, with its reason)
    Fl->>Fl: saves option A. QC: a listed form is present, clean
    Note over Fl: end of run: line #1201 ACCEPTED with 'the great me'
    Fl->>J: line #1530. Baseline uses 'the great me'. Option A: 'yours truly' (smug aside)
    J->>Fl: pick baseline. Entry: suggest 'yours truly' for smug asides (not listed yet)
    Note over Fl: line #1530 ships with 'the great me', never held
    Own->>Gl: later, on Reference: reads the judge's reasons, keeps or rolls back 'the great me'
```

The natural wording survives on the first try, the next lines see both forms, and the owner reads the reasons afterwards instead of approving each step.

### With the judge off

```mermaid
sequenceDiagram
    participant Sc as Scan
    participant Own as Owner
    participant Gl as Entry あたしちゃん様
    participant Dr as Draft
    participant Fl as Fluency

    Sc->>Own: proposal 'Atashi-chan-sama', kind flexible (her self-reference, marker stiff)
    Own->>Gl: accepts on Reference, as today
    Dr->>Gl: reads the entry for line #1201
    Dr->>Dr: drafts with 'Atashi-chan-sama' (the only listed form)
    Dr->>Gl: term note on #1201: a boast here, the main form reads stiff
    Fl->>Gl: reads the entry, the pending forms and Draft's note on #1201
    Fl->>Fl: wants 'the great me'. Draft's note backs it and the entry is under the cap
    Fl->>Gl: saves the rewrite. 'the great me' becomes PENDING (Draft's note + Fluency's reason + #1201)
    Note over Fl: QC: a pending form counts, clean. End of run: #1201 ACCEPTED
    Dr->>Gl: line #1530, no note (the main form reads fine there)
    Fl->>Fl: wants 'yours truly'. No Draft note on #1530
    Fl->>Gl: rewrite refused, line flagged (today's guard). Escalate may use a listed or pending form
    Own->>Gl: later, on Reference: keeps 'the great me' and writes its when-note, or rolls it back
```

Without the judge, the owner rules on each new form once, after the lines have shipped. Fluency's idea needs Draft's note on the same line behind it, which is the cheap guard against every line inventing a form.

## Settings

Claude's call: the judge is its own runner slot in project settings, **Judge**, beside Review, Fluency and Escalate: Off by default, no fallback.

Amended 2026-11-06 (owner): a failed judge call, one that raises or answers none of the asked lines, goes once to the project's Fallback runner, as a failed stage call does; only when that fails too does the line keep its baseline or the proposals stay pending. The slot itself still never borrows another runner when it is empty.

- **Why a setting:** every judge call costs a model call; a project may not want it, or may want to try it on one file first (the same reason the other stage slots are optional).
- **Why its own slot and not the Review slot:** it is a different role. The owner may want a stronger reasoning level for judging than for reviewing (on `dc5`, `agy-gemini-medium` or `-high`), or the same runner for both; a slot of its own allows either. The same runner as the asking stage is allowed: the role and the evidence differ, so it is not a model checking its own work.
- **Judge Off** runs the notes layer alone (see "Judge Off" under "How it would work"):
  - Scan proposals wait for the owner, as today;
  - Draft leaves term notes; Fluency and Escalate read them;
  - Fluency or Escalate may use a new form only when Draft's note on that line backs it and the entry is under the cap; the form is pending, and the line ships;
  - without that note, the guard refuses and flags, as today;
  - the owner keeps or rolls back each pending form on Reference, once per form.
- Existing projects start with the judge Off. They still get the notes layer, so a flexible entry and Draft's notes work there from the first run; with no flexible entry nothing changes, since every entry starts fixed until the owner or a Scan makes one flexible.

## What the owner sees

- **Reference, Flagged:** proposals the judge flagged, entries at the 4-form cap, a fixed character name a stage wanted flexible, name readings with nothing backing them. Each with the judge's reason and the line it came from.
- **Reference, Pending forms (Judge Off):** each form a stage used without a verdict, with Draft's note, the stage's reason and the line; Keep (the owner writes the when-note) or Roll back.
- **Reference, on each entry:** forms marked "added by the judge" with the reason and the line; pending forms; suggestions; Draft's notes; Rollback per form. Rolling back a form removes it, and the existing QC re-check sends lines that used it back to `drafted` for Auto-fix.
- **History on a line:** the question (baseline, options, reasons) and the verdict, as an `AiResponse` with stage `judge`.
- **Run summary:** the judge's counts, for example "Judge: 12 asked, 5 added, 1 made flexible, 4 baseline, 2 suggested". A judge that adds almost every time is the rubber-stamp signal, visible in the numbers.

## Goals

- A term can have more than one accepted English, each with a note on when it fits.
- Runners decide terms together, each in its own role, and every decision carries a reason.
- The judge settles most Scan proposals and most form questions without the owner.
- A line is never held or blocked on a term question.
- The owner sees only flagged items, and can undo anything the judge did.
- Without the judge, the agents still cooperate through Draft's notes, and the owner rules once per form, not once per line.

## Non-goals

- Names of people and places do not drift. They stay fixed entries, enforced as today.
- The style guide is not judged or accepted automatically.
- Character proposals (speaking styles and English names) are not judged in this part; they keep waiting for the owner (owner's ruling). The question and verdict shapes should leave room for them later.
- Lines accepted before a form was added are not revisited (Claude's call; see "Settled after discussion").
- No per-line approval comes back as the main path.

## Anti-goals (a failure even if it works)

- Every line inventing its own form, so the glossary stops meaning anything.
- The judge approving whatever it is asked: a rubber stamp.
- A line bouncing between forms run after run.

## Settled after discussion (Claude's calls, not yet approved)

1. **A later Rescan does not judge an accepted proposal again.** It sees the same untranslated samples, so it would repeat the verdict (a wasted call) or flip it for no reason (the third anti-goal). Better evidence reaches the entry through the Pipeline's questions, which carry real lines. A re-judge could also undo the owner's edit or rollback, and the judge never overrides the owner. A Rescan still judges new candidates.
2. **The cap is 4 forms, one constant for every project, no setting.** `あたしちゃん様` needs 3 (the proud name, the boast, the smug aside); 4 leaves room for one more context. More forms make the when-notes overlap, make Draft and the judge pick worse and lengthen every prompt. Reaching the cap is flagged, so a game that needs more shows it, and the constant changes then.
3. **The judge sees 3 accepted lines per form, from different scenes, plus the count per form.** The judge needs the pattern of use, not volume; different scenes avoid the sampling bias the Scan has. The count ("Atashi-chan-sama 14, the great me 3") is exact and nearly free. At 4 forms × 3 lines cut like the Scan's samples, a term costs about 2K characters, so a chunk asking about several terms stays well under agy's 30,000-character command-line check.
4. **Existing glossary entries start fixed.** An upgrade changes nothing: `dc5`'s entries and accepted lines stay as they are until the owner or a Scan makes an entry flexible.
5. **With the judge Off, Escalate follows Fluency's rule** (a new form only with Draft's note on the line behind it). One rule, no special case; without a judge, Escalate would also be ruling on its own idea.
6. **Lines accepted before a form was added are not revisited.** Re-polishing them costs calls and churns lines the owner may have checked. It can come later as "re-polish lines that match this when-note" if older lines visibly lag.

## Builder check answers (Claude's calls, not yet approved)

A reviewer read this document as the builder. Its questions that a builder could settle without changing what gets built:

1. **A picked option must come with an entry write.** `pick` may be an option only together with `add` or `make_flexible`. With `suggest` or `none`, or when the write fails (the cap is reached, the entry changed meanwhile), the baseline is saved. So a saved line never carries an unlisted form, QC and the guard keep one rule ("a listed or pending form"), and Auto-fix never undoes a verdict.
2. **"A name reading with nothing backing it", defined.** A glossary proposal whose term is a character's `name_jp` or alias is backed when that character's `name_en` (from VNDB or the owner) matches the proposed English. Any other proposal in a name-like use is backed when the Scan's code evidence shows the English in at least one translated sample line. Unbacked ones are flagged.
3. **Old pending proposals.** The next Scan run with the Judge slot set judges every pending glossary proposal, old ones included (on `dc5`, the 36 waiting). No new button.
4. **Rollback after a judge's edit** works as for an owner's edit: `accept()` already merges the edited English into the proposal's payload, so `_rollback_glossary` compares against it.
5. **Judge evidence on a first run** comes from lines with a translation, drafted or accepted, outside the chunk being judged. On a brand-new term it is thin, and the judge is told so, which pushes it toward the baseline.
6. **"Draft's note backs it"** means a term note exists for that entry on that line. Entries reach Fluency and Escalate with their ids, and a new form names the entry id. Notes are kept per entry and line, and dropped when Draft writes the line again or the line is orphaned by a re-extraction.
7. **Two parts.** Part 1 is the notes layer (kinds, forms, pending forms, term notes, the guard, QC and template changes, the Reference views for pending forms). Part 2 is the judge (the slot, the `judge` stage and template, Scan judging, suggestions, the run summary counts). Part 1 is the Judge Off flow and ships on its own.

## Owner's rulings on the builder check (2026-11-05)

1. **Honorifics inside a flexible form: a swap between forms of one entry keeps the honorific rule.** `fluency_guard.check_rewrite` refuses a rewrite that drops an honorific the draft had; "Atashi-chan-sama" holds `-chan` and `-sama` and "the great me" drops both. When the dropped honorifics belong to a form of a flexible entry and the rewrite uses another listed or pending form of the same entry (judge-approved with the Judge On, Draft-note-backed with it Off), the guard does not count them as dropped. Everywhere else the rule stands: a fixed entry, a name, any honorific outside the swapped form. The guard therefore needs the chunk's flexible entries and their forms.
2. **Character proposals keep waiting for the owner** in this part. The judge settles glossary proposals only; speaking styles and English names are not judged (see Non-goals).

## Open questions

None.
