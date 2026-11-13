# AGY usage viewer

Date: 2026-11-13. Compact mockup and navigation placement approved; written design awaiting approval.

## Intent and scope

Let the owner check the server's AGY account quota while working in any project screen. This is account capacity shared across projects and runners; the existing per-project call, token and cost totals continue to serve their current purpose.

The source is the configured server executable running `agy -p "/usage"`. A local probe returned five tab-separated rows, each containing a model-group name, limit name, percentage remaining and an ISO reset timestamp. The Windows installation still needs a field check.

## Approaches

We considered a navigation panel, a Pipeline-header control and a Settings-only view. The owner selected the navigation panel after viewing a clickable mockup: it stays accessible while reviewing scripts or using the assistant, and its placement suits quota shared across projects. The Pipeline header would hide the control elsewhere; Settings would require leaving the current task.

## Agreed interface

- Add “AGY usage” near Settings in the project navigation, with an accessible icon-only control in the compact rail.
- Open a compact, flat, bordered panel beside the rail. The approved mockup is approximately 360 pixels wide and 386 pixels high with five limits. Its height follows the returned data and it scrolls within short viewports.
- Show the title, “Server account · all projects”, then columns for Limit, Remaining and Resets in. Group rows by the model-group names returned by AGY, in their returned order.
- One row per returned limit, without progress bars. Use short labels for the observed weekly and five-hour limits; preserve unfamiliar limit names rather than discarding them.
- Render only returned groups and limits. If Claude/GPT, Gemini 4 Argon or any other group disappears from a successful response, remove it. Do not invent missing quotas or show placeholder groups.
- Show percentages as remaining, and future reset times as short relative durations. Exact reset dates are available on hover in the browser's local timezone. A reset timestamp that has passed displays `-`; retain AGY's reported percentage until the next successful read. The owner explicitly replaced “Check again” with `-`.
- Include a last-checked timestamp and Refresh control. Support loading, unavailable and failed-refresh states. A failed refresh keeps a previous successful snapshot visible and marks it stale; it never represents a failed read as a fresh empty account.
- Close with the control, close button, Escape or an outside click; return focus to the control when closing from the panel. Match existing Light/Dark colors, IBM Plex Sans, spacing and rail behavior; no shadows or gradients.

## Proposed implementation choices

These details are the builder's proposed defaults, rather than additional owner requirements:

- Add a session-authenticated, app-level settings endpoint. It uses the server's running `agy_path`, resolves it through the existing helper, and accepts no arbitrary executable, prompt or model input. LAN sessions may read it just as they read runner settings.
- Read when the panel opens; Refresh requests a new read. No background quota polling. Keep a 60-second in-memory server cache and share an in-flight read across simultaneous callers. A manual refresh bypasses an old snapshot but joins a read already underway. Scope the cache to the running AGY path and clear it on server restart.
- Run the fixed usage command in an empty temporary folder, without a shell or project context. Follow the existing process tracking and tree-cleanup conventions, with a 30-second timeout. No model selection or translation invocation is needed for this CLI command.
- Parse and validate AGY's rows on the backend. Do not hardcode the known model groups. Handle empty output, malformed rows, invalid percentages/timestamps and nonzero exit explicitly; do not silently turn an unreadable response into missing groups. Surface short app errors rather than raw CLI diagnostics.
- Store snapshots only in memory. Do not write quota history or add database migrations, dependencies or account settings.
- The mockup's low-quota dot/color is a proposed visual cue at 10% or less; it must not affect jobs. Do not show a numeric account-wide percentage, since model groups have different limits.

## Boundaries and validation

This viewer does not select accounts, predict remaining calls/tokens, show historical charts, change assignments, pause jobs or alter existing quota-wait/fallback behavior. A missing group is not a zero balance, a refresh error is not a successful empty response, and a passed timestamp is not evidence of replenishment.

Use the existing Python/FastAPI and React code. Verify dynamic groups/limits (including disappearance), parsing and errors, cache/coalescing and timeout cleanup, panel interaction, stale-data presentation and the `-` reset display. Check Light/Dark at 896 and 1440 pixels and run the relevant backend/frontend checks and build. Field-check the configured Windows command and the viewer before marking the feature deployed.

The builder may settle file boundaries, response types and detailed accessibility mechanics within this design. Changes to automatic refresh policy, persistence, job behavior or account selection require revisiting the scope.
