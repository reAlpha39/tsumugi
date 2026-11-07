# agy at its own print timeout

Recorded 2026-11-07 on the owner's Windows box, agy 1.5.2 (`agy --version`), runner `agy-gemini-medium`
(model `gemini-3.8-flash-medium`).

Command shape (the argv `AgyRunner.command` builds, run in an empty temporary folder):

    agy -p <prompt> --model gemini-3.8-flash-medium --output-format json --print-timeout 8s --settings <AGY_NO_TOOLS>

The prompt asked for a JSON object mapping the ids 1 to 40 to `{"text": "<a 40-word English sentence>"}`, so the
turn needs far more than 8 s. `stdout.txt`, `stderr.txt` and `exit_code.txt` are agy's output byte for byte (UTF-8, no
trailing newline added). Neither stream holds a local path or a user name.

The same prompt with `--print-timeout 600s` ended with exit code 0, status `SUCCESS` and the whole 40-entry reply.

## What agy printed

Exit code 3. stdout is the JSON envelope, but not a usable partial reply: `status` is `"ERROR"`, `response` is `""`,
`error` says `print timeout after 8s with the turn still in progress; the response is partial`, and
`finished_reason` is `"print_timeout"`; `usage` is filled (23,557 input, 355 output tokens, 312 of them thinking).
stderr holds a `[agy] print timeout after 8s ... returning partial output` line, an `error:` line and the line
`AGY_ERROR: {"short_error":...,"status":"DEADLINE_EXCEEDED","retryable":false,"reason":"print_timeout"}`.

So of the three outcomes, the third holds: stdout holds nothing usable as reply text (an envelope with an empty
`response`). It is still parseable and carries the timeout itself (`finished_reason`, `AGY_ERROR` reason
`print_timeout`) and the usage. This is one sample at 8 s on a thinking model; a longer cut, after visible text has
started, was not measured.
