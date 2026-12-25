# Kirikiri eval choices: review fixes (2026-11-09)

Branch: `feat/ks-eval-choice-extraction`, initial commit `147c287`.

Fixed nested KAG/TJS quoting, escaped quotes in source literals, and value offsets for unquoted `exp`. Backslashes and line breaks are escaped; unquoted expressions also escape spaces and closing brackets. Unchanged bodies preserve existing TJS escapes. Other assignments and surrounding script text remain unchanged.

TJS hexadecimal escapes follow the [official token documentation](https://krkrz.github.io/krkr2doc/tjs2doc/contents/token.html): Windows consumes at most four hex digits. The enclosing KAG quote is encoded with four digits, preserving the actual punctuation at runtime.

Regression checks first failed for all three attribute forms and escaped source quotes, then passed. A further identity check caught double escaping of unchanged source and passed after the guard was added.

Final focused Kirikiri suite: **186 passed, 1 skipped**. Full backend suite before the final unchanged-body guard: **5,310 passed, 9 failed, 4 skipped**. All nine failures reproduced on the unmodified branch snapshot; the final focused run covers the guard. No frontend changes.

Full-suite failures (baseline-confirmed):

```text
=========================== short test summary info ============================
FAILED tests/api/test_siglus_extract_job_api.py::test_a_lan_device_without_host_actions_starts_siglus_extraction
FAILED tests/api/test_siglus_extract_job_api.py::test_get_extract_reports_the_siglus_job_as_cxdec
FAILED tests/api/test_siglus_extract_job_api.py::test_start_refuses_while_a_run_is_active
FAILED tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]
FAILED tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[game-root]
FAILED tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]
FAILED tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[game-root]
FAILED tests/engines/siglus/test_extract_job.py::test_start_refuses_while_a_run_is_active
FAILED tests/engines/siglus/test_extract_job.py::test_start_creates_an_extract_job_and_its_thread
9 failed, 5310 passed, 4 skipped in 55.79s
```

Windows in-game verification remains outstanding: re-import a game using `f.sel` choices, build and install a translated choice containing both kinds of quote, confirm its displayed text and branch target, then uninstall.
