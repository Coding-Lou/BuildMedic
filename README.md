# BuildMedic

**A one-machine game build farm (Perforce + Jenkins + Docker) with an AI step that explains why a build failed.**

![Jenkins](https://img.shields.io/badge/Jenkins-2.580.3_LTS-D24939?logo=jenkins&logoColor=white)
![Perforce](https://img.shields.io/badge/Perforce_P4-2026.2-404040?logo=perforce&logoColor=white)
![.NET](https://img.shields.io/badge/.NET-10-512BD4?logo=dotnet&logoColor=white)
![PowerShell](https://img.shields.io/badge/PowerShell-7-5391FE?logo=powershell&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker_Compose-arm64-2496ED?logo=docker&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-3.16-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-13.3-F46800?logo=grafana&logoColor=white)
![Claude API](https://img.shields.io/badge/Claude_API-triage-D97757?logo=anthropic&logoColor=white)

Game studios keep code and large binary assets in **Perforce**, build them on **Jenkins** agent
farms, and lose a lot of engineer time reading red build logs. BuildMedic reproduces that setup
locally with a single `make up`:

- a Perforce P4 server with a `//game` depot and a protected `//build` depot,
- a Jenkins controller configured entirely as code, with two SSH build agents,
- a declarative pipeline for a small C#/.NET "game" (sync, build, test, parallel Bash/PowerShell packaging),
- Prometheus + Grafana build monitoring,
- a **read-only, fail-safe AI triage step** that collects evidence from a failed build and writes a
  diagnosis (category, root cause, suspect file, suspect changelist, suggested fix),
- a **failure-injection harness** that submits five known-broken changelists and scores the result.

**Result:** all 5 seeded failures were caught at the expected stage, and the AI step named the right
category, file **and** changelist in **5 of 5** cases (Claude Opus 5.5, [full report](docs/eval-with-claude.md)).

![Pipeline with a failed PowerShell packaging branch](docs/screenshots/04-pipeline-failed.png)
<sub>A seeded bad changelist (`@21`) breaks only the Windows packaging branch; the Linux branch still ships. The description at the top was written by the AI triage step: it names the changed line, the resulting MSBuild error, the file and the changelist.</sub>

## What this project demonstrates

| Build engineering area | What I built | Where to look |
|---|---|---|
| **CI/CD and build automation** | Declarative Jenkins pipeline: Perforce-triggered sync, build, test, parallel packaging for two runtimes, archived and fingerprinted artifacts | [`Jenkinsfile`](sample-game/Jenkinsfile), [Pipeline](#pipeline) |
| **CI system administration** | Jenkins rebuilt entirely from code: JCasC, Job DSL, pinned plugin set, SSH agents, credentials, a trusted shared library | [`jenkins/`](jenkins), [`shared-library/`](shared-library) |
| **Source control: Perforce** | Depots, least-privilege protections table, exclusive-lock typemap for binary assets, per-executor workspaces, changelist pinning | [Perforce setup](#perforce-setup), [`seed.sh`](tools/seed.sh) |
| **Scripting and programming** | Groovy, Python, PowerShell, Bash and C#/.NET, each used where it fits | [Languages](#languages-used) |
| **Monitoring and responding to breakages** | Prometheus + Grafana dashboard for duration, queue and executors; an AI step that explains each failure | [Screenshots](#screenshots), [AI triage design](#ai-triage-design) |
| **Reliability and developer productivity** | Reproducible rebuilds (digest/SHA256-pinned), incremental builds, test-before-package guarantee, failure-injection tests | [Experiments](#experiments), [Design decisions](#design-decisions) |
| **Containers** | Six-service Docker Compose stack with health checks, memory limits, named volumes, Docker secrets | [`docker-compose.yml`](docker-compose.yml) |
| **Backlog** | Remaining work kept as a prioritized backlog with reasons | [Backlog](#backlog) |

Not covered yet: Windows agents, Batch scripts, VM provisioning, and CI systems other than Jenkins.

---

## Contents

- [What this project demonstrates](#what-this-project-demonstrates)
- [Architecture](#architecture)
- [Pipeline](#pipeline)
- [Perforce setup](#perforce-setup)
- [Languages used](#languages-used)
- [Screenshots](#screenshots)
- [Experiments](#experiments)
- [AI triage design](#ai-triage-design)
- [Design decisions](#design-decisions)
- [Quickstart](#quickstart)
- [Repository layout](#repository-layout)
- [Problems I hit and how I fixed them](#problems-i-hit-and-how-i-fixed-them)
- [Limitations](#limitations)
- [Backlog](#backlog)

---

## Architecture

```mermaid
flowchart LR
    dev([Developer / bm.py]) -- "p4 submit" --> p4d

    subgraph compose["Docker Compose · buildmedic"]
        p4d[("Perforce P4 2026.2<br/>//game  ·  //build")]
        jenkins["Jenkins controller<br/>JCasC + Job DSL<br/>0 executors"]
        a1["agent-1<br/>.NET 10 · pwsh · p4"]
        a2["agent-2<br/>.NET 10 · pwsh · p4"]
        prom["Prometheus"]
        graf["Grafana"]
    end

    jenkins -- "poll every minute" --> p4d
    jenkins -- "SSH (pinned host keys)" --> a1 & a2
    a1 & a2 -- "p4 sync (incremental)" --> p4d
    jenkins -. "loads trusted shared library<br/>from //build/jenkins-lib" .-> p4d
    a1 & a2 -. "on failure only:<br/>logs + diff, no tools" .-> claude[["Claude API"]]
    prom -- "scrape /prometheus" --> jenkins
    graf --> prom
```

| Service | Image | Role | Host port |
|---|---|---|---|
| `p4d` | built from official Perforce binaries (SHA256-pinned) | Version control: `//game` (game source, `Jenkinsfile`) and `//build` (Jenkins shared library) | `127.0.0.1:1666` |
| `jenkins` | `jenkins/jenkins:2.580.3-lts-jdk21` + pinned plugin set | Controller only (0 executors); config, credentials and the job come from code | `127.0.0.1:8080` |
| `agent-1`, `agent-2` | custom: .NET 10 SDK, PowerShell 7, p4 CLI, triage venv | Build executors, reached over SSH | none |
| `prometheus` | `prom/prometheus:v3.16.0` (digest-pinned) | Scrapes the Jenkins Prometheus plugin | `127.0.0.1:9090` |
| `grafana` | `grafana/grafana:13.3.2` (digest-pinned) | Provisioned BuildMedic dashboard | `127.0.0.1:3002` |
| `tools` | custom, run on demand | `seed.sh` (admin setup) and `bm.py` (publish, break, fix, eval) | none |

Everything binds to `127.0.0.1`. Secrets (passwords, SSH keys, API key) are generated into a
gitignored `.env` and `secrets/` on first run.

## Pipeline

```mermaid
flowchart LR
    P([new changelist<br/>in //game/main]) --> S
    subgraph BT["Build and test · one agent"]
        S["Sync<br/>incremental, returns CL"] --> C["Clean<br/>only if CLEAN_BUILD"] --> B["Build<br/>dotnet build"] --> T["Test<br/>xUnit → JUnit XML"]
    end
    T --> L["Package linux-x64<br/>Bash · pinned to tested CL"]
    T --> W["Package win-x64<br/>PowerShell · pinned to tested CL"]
    L & W --> A[(zip artifacts<br/>fingerprinted)]
    BT & L & W -. "post { failure }" .-> X["AI triage<br/>triage.md · triage.json<br/>build description"]
```

Key points (full source in [`sample-game/Jenkinsfile`](sample-game/Jenkinsfile) and
[`shared-library/vars/`](shared-library/vars)):

- **Changelist-driven**: Jenkins polls Perforce, and each build is named `#<build> @<changelist>`.
- **Incremental sync** (`syncOnly`) keeps `bin/` and `obj/` between builds; only changed files move.
- **Parallel packaging** on both agents, each **pinned to the changelist that passed the tests**, so a
  submit that lands mid-build can never be shipped untested.
- **Same build logic in two shells**: `ci/build.sh` (Bash) and `ci/build.ps1` (PowerShell), both with
  strict error handling and non-zero exit codes on failure.
- **Triage runs in `post { failure }`** and can never change the build result.

## Perforce setup

All of this is created by [`tools/seed.sh`](tools/seed.sh) and [`tools/bm.py`](tools/bm.py), so it
can be rebuilt from scratch with `make clean && make up && make seed`.

**Depots**

| Depot | Content | Who can write |
|---|---|---|
| `//game/main` | Game source, tests, `Jenkinsfile`, build scripts | developers (`dev`) |
| `//build/jenkins-lib` | Jenkins shared library and the triage script | superuser only |

**Protections (least privilege)**

```text
super user admin   * //...
write user dev     * //game/...
read  user dev     * //build/...
open  user jenkins * //game/...      # manage workspaces and sync, never submit
read  user jenkins * //build/...
```

A global Jenkins library runs outside the Groovy sandbox, so write access to `//build` is effectively
Jenkins admin. That is why developers can read it but not change it.

**Typemap for binary assets**

```text
binary+l //....fbx
binary+l //....psd
binary+l //....uasset
```

Unmergeable art files are exclusive-open (`+l`): only one person can check one out at a time, so
two artists never produce changes that cannot be merged.

**How Jenkins uses Perforce**

- One workspace per node, job and executor (`jenkins-${NODE_NAME}-${JOB_NAME}-${EXECUTOR_NUMBER}`),
  so parallel branches on different agents never share a client.
- `syncOnly` populate with `have` list tracking: only changed files are transferred.
- The Sync stage returns the changelist number; the package stages sync **exactly that changelist**
  (`pin`) and do not take part in polling, so Jenkins still sees newer submits.
- The shared library checkout is excluded from changesets, so library edits do not trigger game builds.
- `.p4ignore` keeps `bin/`, `obj/`, `artifacts/` and `TestResults/` out of the depot.

## Languages used

| Language | Used for | Files |
|---|---|---|
| Groovy | Declarative pipeline, shared library steps, Job DSL | `Jenkinsfile`, `shared-library/vars/*.groovy`, `game_build.groovy` |
| Python | Triage script, depot publish / break / fix / eval tool, pytest suite | `triage.py`, `tools/bm.py`, `tests/` |
| PowerShell | Windows packaging (`$ErrorActionPreference = 'Stop'`, native command errors fail the script) | `sample-game/ci/build.ps1` |
| Bash | Linux build/test/package (`set -euo pipefail`), server seeding, secret generation | `sample-game/ci/build.sh`, `tools/seed.sh`, `scripts/` |
| C# / .NET 10 | Sample game logic and xUnit tests | `sample-game/src`, `sample-game/tests` |
| YAML | Jenkins Configuration as Code, Compose, Prometheus, Grafana provisioning | `casc.yaml`, `docker-compose.yml`, `monitoring/` |

## Screenshots

| | |
|---|---|
| ![Agents](docs/screenshots/01-agents.png) | ![Green pipeline](docs/screenshots/02-pipeline-green.png) |
| **Nodes**: two SSH agents online; the built-in node has 0 executors. | **Green build `#11 @12`**: Build and test, then two parallel package branches. |
| ![Stage view](docs/screenshots/03-stage-view.png) | ![Grafana](docs/screenshots/05-grafana.png) |
| **Stage view** across the evaluation run: each red cell is a seeded failure, each green row the restore. Test trend shows the one failing-test case. | **Grafana** during the evaluation: build duration, per-stage duration, executor use, cumulative and failed builds. |

![AI triage on a failing test](docs/screenshots/07-triage-test-failure.png)
<sub>**AI triage on the `failing-test` case:** the description explains that changelist 15 changed the critical-hit multiplier from 2 to 3, so the test expecting 60 now gets 90. `triage.md` and `triage.json` are archived with the build.</sub>

![Perforce history](docs/screenshots/06-p4-changes.png)
<sub>Perforce history produced by `make eval`: each broken changelist is followed by a "Restore known-good state" changelist. `p4 describe` shows changelist 11 touched only `ci/build.ps1`.</sub>

## Experiments

### 1. Failure-injection evaluation (`make eval`)

**Question:** does the pipeline catch realistic bad submits at the right stage, and can the triage
step point at the right file and changelist?

**Method.** [`tools/bm.py`](tools/bm.py) submits each case from [`eval/cases/`](eval/cases) to
`//game/main` as a normal developer user, waits for Jenkins to pick it up by polling, reads the
first failed stage from the Jenkins `wfapi`, reads `triage.json`, then submits the known-good tree
again and waits for a green build before the next case. A diagnosis counts as correct only if
**category, file and changelist all match** `case.json`.

| Case | Injected defect | Expected category | Expected file | Expected stage |
|---|---|---|---|---|
| `compile-error` | missing semicolon | `compile_error` | `DamageCalculator.cs` | Build |
| `failing-test` | critical-hit multiplier changed | `test_failure` | `DamageCalculator.cs` | Test |
| `forgotten-file` | new class referenced but never `p4 add`ed | `compile_error` | `Program.cs` | Build |
| `missing-dependency` | NuGet package version that does not exist | `dependency` | `BuildFarm.App.csproj` | Build |
| `packaging-script` | wrong project path in `build.ps1` | `build_script` | `build.ps1` | win-x64 (PowerShell) |

**Results** (run 2026-12-05 23:10 UTC, Apple Silicon, model `claude-opus-5-5`; full report with
every diagnosis in [`docs/eval-with-claude.md`](docs/eval-with-claude.md)):

| Case | CL | Build | Failed at expected stage | Category | File | CL | Confidence | Model's root cause (abridged) |
|---|---|---|---|---|---|---|---|---|
| `compile-error` | 13 | #12 | ✅ Build | ✅ | ✅ | ✅ | high | Semicolon removed from line 11 of `DamageCalculator.cs`, `CS1002 ; expected` |
| `failing-test` | 15 | #14 | ✅ Test | ✅ | ✅ | ✅ | high | Crit multiplier raised from 2 to 3; test expects 60, gets 90 |
| `forgotten-file` | 17 | #16 | ✅ Build | ✅ | ✅ | ✅ | high | `Program.cs` calls `MatchReport`, which was never submitted, `CS0103` |
| `missing-dependency` | 19 | #18 | ✅ Build | ✅ | ✅ | ✅ | high | `Newtonsoft.Json` 999.0.0 does not exist, `NU1102`; test project fails only as a consequence |
| `packaging-script` | 21 | #20 | ✅ win-x64 | ✅ | ✅ | ✅ | high | `$app` in `build.ps1` points to `src/BuildFarm.Game`, `MSB1009`; Linux branch unaffected |

- **Failure detection: 5/5.** Every broken changelist failed at exactly the expected stage, and every
  restore changelist built green.
- **Diagnosis: 5/5 fully correct** (category, file and changelist all match). The root-cause text,
  which the score does not judge, was also accurate in every case: it separated the first error from
  follow-on errors (e.g. the test project failing restore only because it references the app) and
  suggested a concrete fix.
- An earlier run without an API key ([report](docs/eval-without-api-key.md)) gave the same 5/5
  detection with triage degrading cleanly.
- **Caveat:** five cases written by the same author as the prompt, on a tiny codebase, are a smoke
  test, not a benchmark. Real build logs are longer and failures are messier.

### 2. Fail-safe behaviour of the triage step

| Scenario | Expected | Observed |
|---|---|---|
| No API key configured | build result unchanged, description explains why | ✅ all 5 failed builds kept `FAILURE` and showed *"AI triage unavailable: No API key configured"* |
| Real Claude API | diagnosis written, build result unchanged | ✅ all 5 failed builds kept `FAILURE`; triage added about 5 s (`Post Actions` stage) |
| Triage path against a local **stub** API (`TRIAGE_BASE_URL`) | evidence collected, request sent, structured response parsed, description written | ✅ end to end |
| Malformed model output, API errors, oversize logs, secrets in logs | degrade or redact, never crash | ✅ covered by unit tests (below) |

### 3. Unit tests for the triage script (`make test`)

```text
..............                                                           [100%]
14 passed in 0.04s
```

[`tests/test_triage.py`](tests/test_triage.py) covers response validation (bad JSON, wrong enums,
changelist normalisation), all three output files, API errors, a missing key, secret redaction,
JUnit parsing, log truncation and noise filtering.

### 4. Build timing

Durations from the Jenkins API for both evaluation runs:

| Build type | Builds | Duration |
|---|---|---|
| First build after `make clean` (cold NuGet cache, no `bin/obj`) | #1 | 24.7 s |
| Incremental green builds (sync, build, test, 2× package) | #3 – #21, odd | 8.7 – 14.7 s (mean 11.6 s) |
| Failed builds, triage degraded (no key) | #2 – #10, even | 7.6 – 14.2 s |
| Failed builds, triage calling Claude | #12 – #20, even | 11.3 – 22.2 s |

The sample project is tiny, so these numbers show the pipeline overhead and the effect of keeping
`bin/obj` between builds, not real game build times.

## AI triage design

On failure, [`triage.py`](shared-library/resources/buildmedic/triage.py) collects:

1. the last 200 meaningful console lines (plugin noise filtered out),
2. `p4 describe -s` and the diff of the changelist under test,
3. every changelist since the last green build,
4. failed tests from the JUnit XML,

redacts obvious secrets (API keys, `password=…`, Perforce tickets), and asks Claude
(`claude-opus-5-5` by default, `TRIAGE_MODEL` to change) for a JSON object constrained by a schema:

```json
{
  "category": "compile_error | test_failure | dependency | build_script | infrastructure | unknown",
  "root_cause": "...",
  "suspect_file": "...",
  "suspect_changelist": "...",
  "suggested_fix": "...",
  "confidence": "low | medium | high"
}
```

The result is written to `triage.md`, `triage.json` and the build description.

**Guardrails**

| Risk | Mitigation |
|---|---|
| Prompt injection through logs or diffs | The model gets **no tools**; its output is only displayed, never executed. The prompt marks evidence as data. |
| Developers tampering with the code that holds the API key | The script lives in the trusted shared library in `//build`, writable only by the Perforce superuser. |
| Triage breaking the pipeline | Every error is caught; the script always exits 0; the build result is never changed. |
| Hallucinated file or changelist | The prompt restricts answers to items in the evidence; the code validates the schema and degrades if anything is off. |
| Leaking credentials | Regex redaction before sending. Triage only runs `p4 describe` and `p4 changes`, as a Perforce user that cannot submit. |

> With a key configured, **source diffs and build logs are sent to the Claude API**. Only do that
> with code you are allowed to share.

## Design decisions

| Decision | Why |
|---|---|
| Controller has 0 executors | A build running on the controller could read `JENKINS_HOME`, including secrets. |
| Configuration as Code + Job DSL | The server can be rebuilt from the repo; changes are reviewable. |
| SSH agents with pre-generated host keys | Jenkins verifies it is talking to the intended agent, with no manual trust step. |
| Poll trigger defined in the job, not the `Jenkinsfile` | JCasC re-applies the job on each start, which dropped a pipeline-registered trigger until the next build. |
| Polling instead of a Perforce `change-commit` trigger | No Jenkins credential has to live on the Perforce server. A trigger reacts faster and scales better; that is the next step. |
| `syncOnly` populate | Keeps `bin/` and `obj/` for incremental builds. `CLEAN_BUILD` forces a clean one. |
| Package stages pin the tested changelist | Otherwise a submit between stages would ship code that was never tested. |
| Shared library in `//build`, writable only by the superuser | A global library runs outside the Groovy sandbox, so write access to it is effectively Jenkins admin. |
| `jenkins` Perforce user has `open`, not `write` | It can manage workspaces and sync but cannot submit. |
| Structured output, then validated in code | The API constrains the JSON shape; the script still checks it and degrades if anything is off. |
| P4 server built from official binaries | The Perforce APT repository publishes no arm64 packages. |
| Pinned images (digest), binaries (SHA256), plugins and Python packages | Reproducible rebuilds. (apt packages are not pinned.) |

## Quickstart

Requirements: Docker Desktop on **Apple Silicon**, `make`, `openssl`, `ssh-keygen`.
The Perforce binaries are pinned to `linux/arm64`; x86 hosts are not supported as written.

```bash
make up      # create .env with random passwords, build and start everything
make seed    # depots, users, permissions, sample content, first build
```

| What | Where | Login |
|---|---|---|
| Jenkins | http://localhost:8080 | `JENKINS_ADMIN_*` in `.env` |
| Grafana | http://localhost:3002 | `admin` / `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://localhost:9090 | none |
| Perforce | `localhost:1666` | `dev` / `P4_DEV_PASSWORD` |

```bash
make break CASE=failing-test   # submit a broken change; Jenkins fails within a minute
make fix                       # submit the known-good content again
make eval                      # run all five cases and write a report to eval/results/
make test                      # unit tests for the triage script
make down                      # stop, keep data      (make clean: delete all data)
```

**Enable AI triage:** set `ANTHROPIC_API_KEY=...` in `.env` and run `make up` again. Jenkins stores it
as the credential `anthropic-api-key`; usage is billed to that key. Without a key the pipeline
behaves the same and the build description says triage is unavailable.

## Repository layout

| Path | Content |
|---|---|
| `sample-game/` | Published to `//game/main`: C# app, xUnit tests, `Jenkinsfile`, `ci/build.sh`, `ci/build.ps1` |
| `shared-library/` | Published to `//build/jenkins-lib`: `p4Checkout`, `triageFailure`, `triage.py` |
| `jenkins/` | Controller (JCasC, `plugins.txt`, Job DSL) and agent images |
| `perforce/` | P4 server image and first-start bootstrap |
| `tools/` | `seed.sh` (admin setup) and `bm.py` (publish, break, fix, eval) |
| `eval/cases/` | Five broken changes with the expected diagnosis |
| `eval/results/` | Reports written by `make eval` |
| `monitoring/` | Prometheus config and provisioned Grafana dashboard |
| `tests/` | Unit tests for the triage script |
| `docs/` | Evaluation report and screenshots |

The repo is the source of truth for depot content: `make seed` publishes it, and `make fix` puts
`//game/main` back to what is in `sample-game/`, overwriting other edits made in the depot.

## Problems I hit and how I fixed them

| Symptom | Cause and fix |
|---|---|
| Agents stay offline after a restart: `invalid len argument` while copying `remoting.jar` | Plugins had been resolved with `--latest=false`, which picks the oldest acceptable dependencies, including an old `trilead-api`. Resolved with `--latest=true`, then pinned the result. |
| `P4: Invalid credentials` although `p4 login` works | The P4 plugin credential `timeout` is in **milliseconds**; `30` meant 30 ms. |
| `Your password has expired` for a newly created user | A password set by the superuser must be changed once by the user. `seed.sh` does this. |
| `p4 reconcile` from Python did nothing | `p4` takes the current directory from `PWD`, which `subprocess(cwd=...)` does not update. |
| No builds after restarting Jenkins | The pipeline-registered trigger had been overwritten by Job DSL. The trigger now lives in `game_build.groovy`. |
| Polling error: mapping `...BUILD_NUMBER...` is not under `...` | Jenkins was polling the shared library. Fixed with `includeInChangesets: false`. |
| Skipped stages appear as `FAILED` in `wfapi` | Only the first failed stage is meaningful; the eval uses that. |
| Console warning `duplicate syncID found` | Expected: several checkouts share a workspace name format. Pinned checkouts do not poll. |

To start over completely: `make clean && make up && make seed` (deletes all depot and Jenkins history).

## Limitations

- Linux containers only. `build.ps1` runs under PowerShell on Linux, and `win-x64` output is
  cross-published; nothing has been run on Windows.
- Perforce without a license has soft limits (5 users, 20 workspaces, 1000 files).
- No TLS: `p4d` and the web UIs are plain text, bound to `127.0.0.1`.
- Anyone who can edit the `Jenkinsfile` can use global Jenkins credentials, including the API key.
  A real setup would scope credentials to folders and review pipeline changes.
- Agents are long-lived and shared, so one build can affect the next.
- The API key reaches the controller as an environment variable; the Prometheus endpoint is unauthenticated.

## Backlog

Ordered by priority. Each item says why it matters.

| # | Item | Why | Size |
|---|---|---|---|
| 1 | Windows build agent running `build.ps1` natively | Windows packaging is currently cross-published from Linux and never run on Windows | M |
| 2 | Perforce `change-commit` trigger instead of polling | Builds start in seconds instead of up to a minute, and polling load goes away as jobs grow | M |
| 3 | Ephemeral agents (one container per build) | Long-lived agents let one build affect the next | M |
| 4 | Folder-scoped credentials and reviewed pipeline changes | Today anyone who edits the `Jenkinsfile` can use every global credential | M |
| 5 | Grow the eval set: flaky tests, infrastructure failures, multi-changelist regressions | Five cases by one author are a smoke test, not a benchmark | M |
| 6 | Alerting on failure-rate and queue-time thresholds | The dashboard shows problems but nobody is notified | S |
| 7 | TLS for `p4d` and the web UIs | Everything is plain text today, only acceptable on localhost | S |
