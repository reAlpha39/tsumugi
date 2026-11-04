# Control refresh

## Intent

Give Tsumugi's text fields, searches, filters and dropdowns a more polished, consistent appearance, taking cues from OpenRouter's Models page while retaining Tsumugi's Paper Soft identity.

## Goals and constraints

- Refresh controls throughout the app, including their spacing, borders, icons, hover, focus and disabled states. Keep them legible and usable in light and dark themes at supported widths.
- Use the existing IBM Plex Sans, theme tokens and bundled Lucide icons. Keep controls flat, without gradients or shadows.
- Preserve accessible labels, keyboard operation and existing form and filter behavior except for the search changes below.
- This is a control refresh, not a redesign of whole pages or a change to their underlying workflows.

## Approaches

1. Polish existing control styles while retaining their present layouts and native dropdowns. This is smaller, but leaves inconsistent filter presentations.
2. Refresh controls as a family and improve filter groups and dropdown presentation where useful. This touches more screens but provides a more coherent result. The owner chose this approach.

Use native controls where they meet the design and accessibility needs; introduce custom behavior only where it materially improves the result. Exact styling and control reuse are implementation decisions.

## Search

- On Scripts, replace the separate Speaker and text search inputs with one search. Ordinary text matches the speaker tag, Japanese source or translation; `#id` retains its line-ID lookup. The separate ability to combine a speaker filter with a text query is intentionally removed from the interface.
- On Projects and other pages with a search field, `/` focuses the main search. Show a small `/` hint where appropriate. Do not intercept the key while the user is typing in an editable control or using modifier keys.
- Existing non-search filters continue to work alongside search. Preserve any API compatibility that existing callers need.

## Verification

Check search matching, ID lookup and shortcut behavior, including editable controls. Verify the refreshed controls in both themes and at 896 and 1440 px, including keyboard focus and dropdown use. Run the relevant frontend and backend checks for the changes.
