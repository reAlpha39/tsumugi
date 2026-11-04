# Live log errors

## Intent

Make pipeline failures traceable while a run is active. Add an Errors view alongside Decisions and Verbose, matching the reviewed mockup and the existing Paper Soft interface.

## Approaches

- Filter existing failure events: small, but missing replies cannot explain a failure.
- Show failures with connected diagnostic details: capture the relevant responses and retry when available, and show them on demand. This is the chosen approach because it explains errors such as an invalid reply.

## Behavior

The Errors view lists failures as they arrive, with the stage, message, affected line links, and an expandable trace. Show the runner, first response, retry response, and the specific rejection reason where available. Label unavailable information clearly; do not infer a reason. Keep the existing stage filter and make an empty state clear. The example responses in the mockup are illustrative.

Capture and associate the diagnostic information with the correct failure even when calls run concurrently. Preserve it with the failure so it remains useful in run history after bulky events are pruned. Older runs and failure types without captured details remain readable and indicate that details are unavailable. Avoid recording credentials or access tokens.

## Scope

Focus on pipeline live log failures and invalid replies. Retain existing Decisions and Verbose behavior and the existing run history. The builder decides the smallest compatible data representation and presentation for diagnostic details, following existing runner and logging conventions. The feature does not automatically retry failed work or change acceptance decisions.
