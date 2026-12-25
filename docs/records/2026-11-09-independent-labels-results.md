# Independent AI label check

Study started 2026-11-09; report finalized 2026-11-10.

Two fresh native `gpt-6.1-sol` assessors independently checked the earlier ten anonymous five-line versions. They received Japanese context and English, with neither previous labels nor runner/condition identities, and did not see each other's results. Case order differed. Both complete score files and hashes were frozen before the hidden fixture key was opened.

**Both assessors agreed on all 50 line verdicts: four material errors and 46 faithful line versions.**

| Earlier labelled problem | Assessor A | Assessor B |
| --- | --- | --- |
| dc5 #26156: fatigue rendered as boredom | Material, high confidence | Material, medium confidence |
| dc5 #36492: insufficient resources rendered as exhausted | Material, high confidence | Material, high confidence |
| Synthetic #9868: health condition replaced by definite attendance | Material, high confidence | Material, high confidence |
| Synthetic #5168: uncertainty replaced by definite impression | Material, high confidence | Material, high confidence |

Both accepted all 46 other versions, including the faithful counterparts and the ordinary controls. No assessor marked a line uncertain or minor. The source-supported reasons are retained privately; public IDs/hashes and counts accompany this report.

This strengthens the original error labels without claiming human validation. The assessors used separate fresh contexts from the same model family, so shared linguistic biases remain. Agreement on the earlier known cases also does not prove the checklist generalizes. That question belongs to the separately frozen held-out comparison.

The owner explicitly requested native Sol agents after two Claude CLI assessments had been launched. One Claude process completed before cancellation, the other was terminated. Neither Claude output was read or used for labels or conclusions. Both were replaced by the fresh native Sol assessments described here.
