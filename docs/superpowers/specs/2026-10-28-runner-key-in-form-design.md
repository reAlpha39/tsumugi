# API key and reasoning level in the runner form (R1)

**Design Specification**
**Date:** 2026-10-28
**Status:** Done, merged and field-checked on D.C.5, 2026-10-29 (details in the master plan's R1). Approved by the owner, 2026-10-28 (with section 8, the reasoning level). Direction approved by the owner, 2026-10-28 ("go ahead with the spec" on the three calls below: the key goes through the existing key route, one Save for every row, a typed key counts as unsaved). Checked by a builder-check subagent (sonnet); its five findings are settled as the assistant's calls in sections 2, 5 and 6 (the open-card wording, keys emptied on the Save click, controls disabled while in flight, the dots-only name, and a done-when 10 that tests what the page and the key route do rather than a key in the runners request, which the page never sends).
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`) and the agy runner spec. Everything not mentioned here stays as they say. The part's place in the plan is R1 in `docs/superpowers/plans/2026-10-23-master-plan.md`, whose Adds and Done-when this spec follows except where section 3 says otherwise.

---

## 1. Intent

Today an API runner and its key take two steps. A new row reads "Save the runners first, then enter a key for this one." (`RunnerEditor.tsx`); only after Save runners does the row get a key field, with its own Set key button. A row whose endpoint or name is being edited loses its key field the same way until it is saved. The owner adds a runner, saves, scrolls back, types the key and clicks a second button, and nothing warns them if they leave the page with a key typed but not set (a known limit in AGENTS.md).

The retention fix (2026-10-28, `8b7026e`) already delivered the read-only dots with Replace and Clear, and a rename that keeps its key. What is left is entering the key in the same form and saving runner and key with one Save.

### 1.1 Goals

1. A new API runner and its key are entered in one card and saved with one click on Save runners.
2. The key stays optional: a blank field saves the runner with no key, and is not an error.
3. A stored key is shown only as a fixed mask of dots, read-only, with Replace and Clear.
4. A typed key that has not been saved counts as an unsaved edit, so the Settings leave guard warns.
5. An API runner can set how hard the model reasons (section 8), added by the owner on 2026-10-28. The owner's API runner today is on OpenRouter.

### 1.2 Non-goals

- A fallback runner on another provider (P1's open item; a part of its own).
- Showing, testing or validating the key against the endpoint (no "Test key" call).
- Any change to how a runner sends its key, or to the keyring storage in `core/secrets.py`.
- Reasoning control for local servers (llama.cpp, vLLM or LM Studio switching thinking with `chat_template_kwargs.enable_thinking`): left for later by the owner, 2026-10-28.
- Storing or showing the model's reasoning text, a reasoning token budget, or reasoning per stage rather than per runner.

### 1.3 Anti-goals

- The key in any response, log line, event, error message or `settings.json`.
- Any part of the key shown in the page once it is stored (the owner's call, 2026-10-24: fixed dots only).
- A runner save that fails because its key could not be stored.

## 2. What the owner sees

Every API card has a key field under the endpoint row. agy cards have none, as now. The field is in one of two states.

**Locked** (a key is stored and will survive the save): the field shows the fixed mask `••••••••`, read-only, with Replace and Clear beside it and the status "Key set". A card is locked when its saved runner has a key and the card's kind and endpoint still equal the saved ones (a rename alone keeps the lock, since the backend carries the key across a rename with the same endpoint and kind).

**Open** (everything else: a new card, a card whose endpoint or kind changed, a saved card with no key, or after Replace): an empty password field with the status "No key", or "Key will be removed on save" when the card had a stored key that its endpoint or kind change will delete (it reads "Key will be replaced on save" once a key is typed there). An open card shows neither Replace nor Clear. The line above the field reads "Key for `<name>` at `<endpoint>`, sent when you save." (with "this runner" for an empty name and "the endpoint above" for an empty endpoint).

- **Replace** turns a locked field open and empty. Leaving it empty keeps the stored key; the card returns to locked after the next save or reload.
- **Clear** deletes the stored key at once, as today (`DELETE /runners/{name}/key` by the saved name), and the card turns open. It is not deferred to Save.
- The separate **Set key** button goes away. A key typed into any open field is sent by Save runners.
- **Save runners** sends the runners, then each typed key (section 3). The click empties every key field at once, before any request goes out, as Set key does today: a typed key is held in the page only until Save is clicked (the master plan's "never held in the page after the click", with Save as the click).
- If a key could not be stored, the runner stays saved, the card stays open and shows "Key not saved: `<reason>`" under the field, and the page-level "Saved" status still shows (the runners were saved). The owner types the key again and saves.
- If the runners could not be saved, no key is sent and the page shows the error as today. The typed keys are gone too (emptied on the click), and the error says so: "Runners not saved; type the keys again."
- While Save, Clear or any key request is in flight, Save runners, Replace and Clear are all disabled, so a Clear by the saved name never races a rename.
- The help line "Changing a runner's endpoint or kind, or removing it, deletes its stored key." stays.

## 3. How a save works

The page does it in order, with the existing routes. For the key, the backend gains only the name check in section 5 (section 8 adds the reasoning field).

1. `PUT /api/settings/runners` with the configs, as today (`previous_name` on renamed rows). The key is never in this request.
2. For each API card with a typed key, in card order, `PUT /api/settings/runners/{name}/key` with `{key}`, using the name the server returned for that card (the response lists runners in the order sent). The route binds the key to the runner's `base_url` at that moment, so it lands on the endpoint just saved.
3. The card's saved view is updated from the step 1 response, with `has_key` set to true for each key stored in step 2.

The master plan said "the backend stores the runner first and then its key". This spec gets the same order from the page instead, for one reason found in the code: `RunnerConfig` has a model validator (`_api_needs_base_url`), and FastAPI's default 422 body echoes the whole object a model validator rejects. A key carried inside the runner payload would come back in that error. Keeping the key in its own request means the only body that ever holds it is `KeyBody`, whose only check is `min_length=1`.

Keys are sent one at a time, not in parallel: a project has a handful of runners, and one at a time keeps the per-card errors simple.

## 4. Unsaved edits

The editor's dirty snapshot gains one boolean per card, "a key is typed", never the key itself. A typed key makes the Pipeline section dirty, so the leave guard and the unsaved marker behave as for any other edit. Replace with nothing typed is not an edit. After a save, a card whose key failed is clean (its field was emptied, the error says what to do).

## 5. Edge cases

- Switching a card to agy drops its typed key and hides the field; switching back shows an open, empty field.
- Removing a card drops its typed key.
- A card renamed with a typed key: the key is sent to the new name after step 1.
- A locked card renamed and Cleared before Save: Clear deletes by the saved name, then the rename carries nothing. The card shows open, "No key".
- A typed key on a card the runners request rejects: nothing sent, section 2 applies.
- Whitespace: the key is sent as typed (no trim), as today. A key of only spaces is the owner's to fix.
- A runner named only of dots (`.`, `..`): the name pattern allows it, but `/runners/../key` is normalised away by the URL, so its key could never be stored and every Save would say "Key not saved". `PUT /runners` refuses such a name with 422 "runner name cannot be only dots". The check sits in the route, not in `RunnerConfig`, so a `settings.json` that already holds one still loads.

## 6. Done when

Each has a test (frontend unless marked).

1. A new API runner saves with a key: one Save, the runners request has no key, then one key request to the returned name; the card ends locked.
2. A new API runner saves with a blank field: no key request, the card ends open with "No key", no error.
3. A locked card shows only the fixed dots, read-only; the key's characters are never in the DOM. Replace opens it; a typed key is sent on Save; Replace with nothing typed sends nothing.
4. Clear deletes the key at once and the card turns open.
5. A changed endpoint or kind on a locked card turns it open with "Key will be removed on save"; after Save the card is open with "No key" (backend: the existing tests that a changed endpoint or kind deletes the key stay green).
6. A key request that fails leaves the runner saved, the card open with "Key not saved: ...", the field empty, and the page "Saved".
7. A runners request that fails sends no key, empties the key fields and says to type the keys again.
8. A typed key makes the section dirty; emptying it makes it clean again.
9. An agy card has no key field, and switching to agy drops the typed key.
10. No request but the key route carries the key, and the key route's answers do not echo it: frontend, the runners request body never holds the typed key; backend, `PUT /runners/{name}/key` with a known key returns 204 with no body and its 404 (unknown runner) and 422 (agy runner) bodies do not contain the key, and no record captured by `caplog` at DEBUG contains it.
11. Save, Clear and key requests disable Save runners, Replace and Clear while in flight.
12. Backend: `PUT /runners` refuses `.` and `..` as names with 422.

Then a field check on the owner's Windows box with a dummy key (Credential Manager), in both themes: add a runner with a key in one Save, add one without, Replace, Clear, change an endpoint, then remove the dummy runner. Real credentials are not touched.

## 7. Left to the builder

- Where the key state lives (on the row object in `RunnerEditor`, or a map by row id), as long as the dirty snapshot holds only the boolean.
- Whether `KeyField` stays a separate component.
- Test names and file layout.

## 8. Reasoning level

Added by the owner on 2026-10-28 ("add reasoning or thinking level for api type"). Their API runner today is on OpenRouter.

**Setting.** `RunnerConfig` gains `reasoning`, one of `default`, `off`, `low`, `medium`, `high`, default `default`. A `settings.json` without it loads as `default`. It is per runner: two runners on the same model with different levels are picked per stage in the Pipeline section, as `agy-gemini-low`, `-medium` and `-high` are today. An agy runner ignores it (agy's level is in its model id), and the page sends `default` for an agy card.

**The card.** API cards get a Reasoning select beside JSON mode: Default, Off, Low, Medium, High. Under it, while the value is Low, Medium or High, the hint "Higher levels answer slower; raise the timeout if calls time out." The timeout is not changed for the owner. The select is part of the dirty snapshot like any other field.

**The request.** `ApiRunner._payload` adds one field when the level is not `default` (`default` sends nothing, so today's runners behave exactly as now):

| Endpoint host | Off | Low, Medium, High |
|---|---|---|
| `openrouter.ai` or a subdomain of it | `"reasoning": {"effort": "none"}` | `"reasoning": {"effort": "<level>"}` |
| any other host | `"reasoning_effort": "none"` | `"reasoning_effort": "<level>"` |

The OpenRouter form is from its reasoning-tokens docs (checked 2026-10-28): `effort` takes `none` to `max`, `none` turns reasoning off, and a level the model lacks is mapped to the nearest one it has. The other form is the OpenAI-style top-level field that OpenAI, Gemini's OpenAI-compatible endpoint and vLLM read. A provider that rejects the field answers with an HTTP error, which the runner already reports as a failure with its text; the owner then sets Default. Another provider's form is one more row in this table.

**Unchanged.** The reply is still read from `message.content`; OpenRouter returns the reasoning in `message.reasoning`, which is ignored. Usage counts stay as they are. Prompt Studio's Try it uses the runner as saved, so it tries the level too.

**Done when** (each with a test):

1. `default` adds no reasoning field on either kind of host.
2. Each of Off, Low, Medium and High sends the right field and value for an `openrouter.ai` endpoint and for another endpoint.
3. A `settings.json` runner with no `reasoning` loads as `default`; an unknown value is refused with 422.
4. The card shows the select on API cards only, sends the chosen value on Save, shows the timeout hint only for Low to High, and a changed level makes the section dirty.

The field check adds one step: set the owner's OpenRouter runner to Low, run Try it in Prompt Studio on a few lines, and confirm in OpenRouter's activity page that reasoning was requested; then set it back to what the owner wants.

## 9. Afterwards

Move R1 to Done in the master plan and AGENTS.md, and drop the known limit "A typed but unset runner API key does not count as unsaved."
