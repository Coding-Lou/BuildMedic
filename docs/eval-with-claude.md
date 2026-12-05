# Triage evaluation

Run: 2026-12-05 23:10 UTC

- Broken builds failing at the expected stage: 5/5
- Diagnoses fully correct: 5/5 (model: claude-opus-5-5)

| case | change | build | reproduced | category | file | changelist | correct |
|---|---|---|---|---|---|---|---|
| compile-error | 13 | #12 | yes | yes | yes | yes | yes |
| failing-test | 15 | #14 | yes | yes | yes | yes | yes |
| forgotten-file | 17 | #16 | yes | yes | yes | yes | yes |
| missing-dependency | 19 | #18 | yes | yes | yes | yes | yes |
| packaging-script | 21 | #20 | yes | yes | yes | yes | yes |

"Correct" means category, file and changelist all match case.json. Read the root-cause text in the JSON as well: this score does not judge it.

## Diagnoses

Verbatim model output from `triage.json` for each case.

### compile-error (changelist 13, build #12)

- **Category:** compile_error  ·  **Confidence:** high
- **Suspect:** `//game/main/src/BuildFarm.App/DamageCalculator.cs` @ 13
- **Root cause:** Change 13 removed the trailing semicolon from `int damage = Math.Max(1, attack - armor);` in DamageCalculator.cs. This causes error CS1002 '; expected' at line 11, column 49, so the build failed before the tests ran.
- **Suggested fix:** Restore the missing semicolon at the end of line 11 so it reads `int damage = Math.Max(1, attack - armor);`. Build locally with `dotnet build` and submit the fix (or back out change 13) so the Test and Package stages can run.

### failing-test (changelist 15, build #14)

- **Category:** test_failure  ·  **Confidence:** high
- **Suspect:** `//game/main/src/BuildFarm.App/DamageCalculator.cs` @ 15
- **Root cause:** Change 15 raised the critical hit multiplier in DamageCalculator.Calculate from 2 to 3 (`damage * 3`). DamageCalculatorTests still expects the old 2x result, so the case attack 50, armor 20, critical true now returns 90 instead of the expected 60.
- **Suggested fix:** Ask the author of CL 15 whether 3x crits is the intended design. If it is not, revert the line in DamageCalculator.cs to `return critical ? damage * 2 : damage;`. If the new balance is intended, leave DamageCalculator.cs alone and instead change the expected value in tests/BuildFarm.Tests/DamageCalculatorTests.cs (the critical case near line 14) from 60 to 90. Then re-run the test stage.

### forgotten-file (changelist 17, build #16)

- **Category:** compile_error  ·  **Confidence:** high
- **Suspect:** `//game/main/src/BuildFarm.App/Program.cs` @ 17
- **Root cause:** Change 17 added a call to MatchReport.Summarize(hits: 3) in Program.cs, but no type named MatchReport exists in the project, so the build fails with CS0103 at Program.cs(6,19).
- **Suggested fix:** Either submit the missing MatchReport class (with a static Summarize(int hits) method) that was probably left out of change 17, or remove or revert the new line in Program.cs. If MatchReport is in another namespace or project, add the needed using directive or project reference. Then rebuild to confirm that CS0103 is gone.

### missing-dependency (changelist 19, build #18)

- **Category:** dependency  ·  **Confidence:** high
- **Suspect:** `//game/main/src/BuildFarm.App/BuildFarm.App.csproj` @ 19
- **Root cause:** Change 19 added a PackageReference to Newtonsoft.Json version 999.0.0 in BuildFarm.App.csproj. That version does not exist on nuget.org, so restore fails with NU1102 (nearest version: 14.0.1-beta2). BuildFarm.Tests fails restore only because it references the App project.
- **Suggested fix:** In BuildFarm.App.csproj, change the Newtonsoft.Json PackageReference Version from 999.0.0 to a version that exists on nuget.org (the feed lists 86 versions; pick a released stable one). Run dotnet restore locally to confirm, then submit the change. No change to the tests project is needed.

### packaging-script (changelist 21, build #20)

- **Category:** build_script  ·  **Confidence:** high
- **Suspect:** `//game/main/ci/build.ps1` @ 21
- **Root cause:** Change 21 changed $app in ci/build.ps1 from 'src/BuildFarm.App' to 'src/BuildFarm.Game', a path that does not exist. The win-x64 PowerShell package step then failed: 'dotnet publish' reported MSB1009 'Project file does not exist. Switch: src/BuildFarm.Game'. Build, tests and the linux-x64 package, which still uses src/BuildFarm.App, all succeeded.
- **Suggested fix:** In ci/build.ps1, set $app back to 'src/BuildFarm.App', the project that exists and that the linux-x64 package step builds. If the project really is meant to be renamed, rename the project directory and .csproj in the same changelist and update ci/build.sh to match.
