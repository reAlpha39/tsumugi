# Address honorific prompt consistency

The owner approved updating all related prompts, testing and verifying before commit. Live verification found `dc5fl` #23277 changed from “little servant” to “servant-chan” because the saved project guide explicitly demanded it. `dc5` has the same guide rule, conflicting with its glossary entry 42 (“little servant”). The shipped base guide already drops suffixes from translated address nouns.

Use the existing style guide as the authority: retain honorifics on Japanese names and romanized address words; translated address nouns carry affection or condescension naturally in English. 下僕ちゃん is “little servant”, plain 下僕 is “servant”. Preserve the separate self-styled-title rule.

## Approach

Update contradictory glossary setup, assistant and Auto-fix instructions. Clarify the base guide with this example. Draft, Review, Fluency and Escalate already defer to the style guide; verify their rendered requests rather than adding redundant policy to each. Preserve historical prompt strings and upgrade only the exact untouched active Auto-fix default using the existing migration mechanism. Preserve edited and inactive templates, QC, Fluency guards and re-review.

Independent review found another related path: the pipeline Judge can choose and save address forms but receives no style guide (the Scan Judge already does). Supply `style_guide` in its builder and allowed variables, prepend the guide to its default user prompt, and tell it to follow that guide for honorifics and address. Preserve the previous Judge default as a frozen pair and upgrade only an exact untouched active match. Test default and custom rendering, evidence trimming, Prompt Studio variable exposure, and edited/inactive preservation. No change to Judge verdict/write rules.

Correct the exact conflicting saved guide sentences in `dc5` and `dc5fl`, with compare-and-swap checks and no translation writes. A local untracked guide also contains the contradictory “plus the honorific” sentence: correct only that sentence without committing its unrelated experimental content.

Verify regression tests RED→GREEN, the relevant backend suites, a fresh independent native Sol review, and real sequential model calls on disposable copies (the original Review case, name honorifics and glossary setup). Record test limits and any live jobs that prevent safe calls. Do not push, restart, deploy product code or alter runner settings.
