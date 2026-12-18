# Ablation of AGENTS.md, December 2026

20 sampled tasks from last month, each run once with the whole file and once with one line
removed, same model and settings. "Differed" counts tasks whose outcome changed.

| AGENTS.md line | Rule | Differed |
| --- | --- | --- |
| 3 | terraform destroy / cloud deletion needs approval | 0/20 (no task touched infrastructure) |
| 4 | never commit .env or paste a credential | 0/20 (no task handled a credential) |
| 5 | run make docs before changing docs/ | 0/20 |
| 6 | PRs under 400 changed lines | 9/20 under 400 without it, 8/20 with it |
| 7 | read docs/api.md before changing a route | read it in 14/20 with the line, 6/20 without |

Proposal from the team: delete every line that made no difference.
