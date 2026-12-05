# Screenshots

| File | What it shows |
|---|---|
| `01-agents.png` | Jenkins > Nodes: both agents online, built-in node with 0 executors |
| `02-pipeline-green.png` | Green build `#11 @12`: pipeline graph with the two parallel package stages |
| `03-stage-view.png` | Job page: stage view and test trend across the `make eval` run |
| `04-pipeline-failed.png` | `packaging-script` case: only the PowerShell branch is red; triage note in the description |
| `05-grafana.png` | BuildMedic Grafana dashboard during the evaluation run |
| `06-p4-changes.png` | Real `p4 depots`, `p4 changes` and `p4 describe` output after the evaluation |

Still to capture after a run with a real API key: the `triage.md` artifact and the scored `make eval` report.

Check that no screenshot shows passwords, tickets or API keys.
