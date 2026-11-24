# Runner type in runner selection

Date: 2026-11-24. Size: small change, frontend only.

## Intent

Wherever the owner picks a runner, show whether it is an AGY runner or an API runner. Today only the runner editor's Type field says so, and many names do not (`vertex-gemini-3.8-flash`, `gemini-4-argon-low`, `index-translate-35b-a3b`).

## Goals, non-goals, anti-goals

- Goal: the type is visible both in the open list and on the closed field, in every runner dropdown.
- Non-goals: no backend change (every `RunnerView` already carries `type: 'api' | 'agy'`); no colour per type; no change to the runner editor, Pipeline header, logs or usage card.
- Anti-goals: the type must not be the part a long name loses (why A was dropped); the dropdown stays a native `<select>` (keyboard, phone picker, existing tests and layout keep working).

## Approaches

Mockup: three versions on Settings > Pipeline's Stages card, Light and Dark, 896 and 1440 px.

- A. Type after the name (`agy-gemini-low · AGY`) in each option and the closed field. Plain text, no new parts. Dropped: in the 216 px field a long name cuts the type off (`index-translate-35b-a3b · A…`), and AGY and API runners stay mixed in name order.
- **B. Grouped list, tag in the field (picked by the owner).** The open list groups runners under AGY and API headings; the closed field shows the name with a small AGY or API tag at its right edge. Costs a tag laid over the native field and less room for the name.
- C. Grouped list, type under the field ("AGY runner" as a muted line). Whole name always shown, one more line per row. Not picked.

## Design (B)

Applies to the four runner dropdowns:

1. Settings > Pipeline, every stage and the Reference runner (`components/settings/PipelineStages.tsx`, `StageRunnerSelect`).
2. Settings > Assistant runner (`components/settings/AssistantSettingsForm.tsx`).
3. The agent extract runner on Get scripts (`components/projects/ExtractAgentControls.tsx`).
4. Prompt Studio's Try it runner (`components/prompts/TryCard.tsx`). `PromptsPage` passes only names today; it passes the runners' names and types instead.

Open list:

- Runners sit in `<optgroup label="AGY">` then `<optgroup label="API">`, names A to Z inside each. A group with no runner is left out.
- The non-runner choices stay outside the groups where they are today: "Off, skip …", "Same as Draft", "Choose a runner", "agy (default)", and a missing runner's own option.
- The Assistant's batch runners stay disabled with "(batch)", inside their group. The extract control's own AGY-first sort is replaced by the groups.

Closed field:

- When the field holds a known runner, a tag with "AGY" or "API" sits at the field's right edge, left of the chevron. The field gets extra right padding so the name stops before the tag (long names are cut sooner).
- No tag for an Off or default choice, an empty field, or a missing runner (its "Missing runner" warning stays as is).
- Labels "AGY" and "API" match the runner editor's Type field.

## Left to the builder (my calls, open to correction)

- One shared piece in `components/common/` that renders the grouped options and the tag, used by all four dropdowns.
- Tag look: Pill's neutral colours (`bg-paper text-muted`), rounded, about 18 px tall, `text-meta`, same in Light and Dark.
- Screen readers: the tag has an id and the select's `aria-describedby` includes it (alongside the Pipeline's missing-runner id), so the type is read with the value.
- Tests: each dropdown's options sit in the right group, the tag follows the chosen runner, no tag for Off, default or missing. Settings > Pipeline and Assistant are already in `e2e/layout.spec.ts`; check them and the extract control and Try card at 896 and 1440 px in both themes, and at phone width.
