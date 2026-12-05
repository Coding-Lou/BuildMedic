# Triage evaluation

Run: 2026-12-05 06:56 UTC

- Broken builds failing at the expected stage: 5/5
- Diagnoses: not measured (the triage agent returned no diagnosis)
- Not scored: 5 (No API key configured (credential anthropic-api-key is empty).)

| case | change | build | reproduced | category | file | changelist | correct |
|---|---|---|---|---|---|---|---|
| compile-error | 3 | #2 | yes | - | - | - | - |
| failing-test | 5 | #4 | yes | - | - | - | - |
| forgotten-file | 7 | #6 | yes | - | - | - | - |
| missing-dependency | 9 | #8 | yes | - | - | - | - |
| packaging-script | 11 | #10 | yes | - | - | - | - |

"Correct" means category, file and changelist all match case.json. Read the root-cause text in the JSON as well: this score does not judge it.
