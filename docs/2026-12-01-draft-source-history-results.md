# Draft with Japanese-only history: results (2026-12-01)

Protocol: `docs/2026-12-01-draft-source-history-protocol.md`, frozen before any model call. Raw records, seals, answers and hashes are in `.superpowers/source-history/` (git-ignored). No product change yet.

## Result: all three frozen conditions are met

| Condition | Result |
|---|---|
| Gates | pass. 0 candidate-only export omissions; Triage 1 against 1; 12 of 12 windows differ. |
| Read bar (control wins ≤ candidate wins + 2) | holds. The owner's blind read: candidate 7, control 5, no ties. The control's 2 clear wins were the only "clear" answers; every other pick was "slight". The owner picked side A 7 times. |
| Meaning gate (candidate ≤ control) | pass. 5 confirmed errors in each arm. |

**Run:**
- Both arms ran on a fresh backup of live DOINAKA (Windows HEAD `81b3aca5`): 1,582 lines in 12 scenes, every model stage on `vertex-gemini-3.8-flash`, Auto-fix on `gemini-4-hydrogen-medium`.
- Control took 46 minutes and the candidate 50. About $24 of OpenRouter credit was used.
- **The patch held in real calls:** 48 of the control's 60 Draft calls showed earlier English. None of the candidate's did; its 12 other calls had no earlier lines.

## Meaning gate detail

Codex `gpt-6-luna`, effort high, arm-blind.

| Arm | Confirmed errors |
|---|---|
| Candidate | #803 (makes the mother "a handful"), #1370 ("pet fur" for animal hair), #1376 (shared, equal), #1895 ("dry laugh", equal in both), #2253 (whose face he wiped) |
| Control | #1330 ("you added me"), #1331 (drops "regular" checkup), #1376 (shared), #1895 (equal), #3272 (adds a trip to fetch the milk) |

- **One ruling:** an assessor row with no line id quoted two lines. It was split by its exact quotes into #1330 and #1331, before part B.
- **No re-ask was needed:** part B reported no case with too little context.

## Decision (frozen rule)

Japanese-only Draft history goes to a product change:
1. a short design and plan;
2. a test-first change, either a Draft history setting or the new default;
3. the owner's go before deploying.

**What this does and does not show:**
- **It shows non-inferiority:** the read and the meaning count did not get worse.
- **It does not measure the benefit:** fewer cascades like #76 → #91 is argued from the 2026-11-30 measurement, not from this sample.
- **It is one game:** DOINAKA only. dc5fl was not run.
