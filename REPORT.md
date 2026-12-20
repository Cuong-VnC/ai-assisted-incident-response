# Investigating a short-lived scheduled task

**HS-001 · High priority · Execution unconfirmed**

On 12 January 2026, the Security log on PC-01 recorded a log clear, a scheduled task creation and a deletion in three consecutive seconds. The [sample](examples/demo/) contains eight synthetic events. I focused on the three that establish the sequence.

| Time (UTC) | Record | Evidence |
|---|---|---|
| 09:00:01 | E1 · 1102 | The Security log was cleared. |
| 09:00:02 | E2 · 4698 | A hidden task named `\LAB_Demo_Inventory` was registered to run as SYSTEM. |
| 09:00:03 | E3 · 4699 | A task with the same name was deleted. |

The table shows whole seconds. All three [timestamps](examples/demo/events.json) have the same fractional part. The app displays the task as T01.

## How I linked E3 to the alert

The [five alerts](examples/demo/alerts.json) include E2 but omit E3. I grouped alerts by machine, account and logon session, starting a new case after 15 minutes or at a session boundary. Four alerts landed in HS-001. To find nearby activity, I also checked events within five minutes of each alert.

E2 and E3 share a machine, account, logon ID (`0x1234`) and task name. The Registry change three seconds later (E6) shares the machine but has no logon ID. The [correlation code](soc/cases.py) keeps E6 visible under **Cùng máy** and assigns its alert to HS-002. Including every event from the same machine would have tied that change to the session without evidence.

![Task T01 and the Windows event that created it](docs/images/investigation.png)

## What I would hand over

I kept HS-001 at high priority. Both the log clear (E1) and a PowerShell rule match (E5) carried that severity. The [IOC results](examples/demo/enriched_alerts.json) gave no indicator for E1 and a restricted lookup for E2. A missing score gave me no reason to lower the priority.

I would check the change ticket for an inventory job and request Task Scheduler history and process creation logs for PC-01 around 09:00 UTC. A maintenance job could also leave a short-lived task. I would need a run record or a matching process before reporting execution. I took no action on the endpoint.

## What survives the export

I approved the two factual drafts and rejected the suggested follow-up in a [repeatable test](tools/replay_case.py). Then I changed only the evidence selection.

| Evidence included | Finding in the exported file |
|---|---|
| [E1, E2, E3](reports/HS-001.md) | T01 was created and deleted one second later. |
| [E1, E2](reports/HS-001-without-E3.md) | Creation remains in the timeline. The sentence about the one-second lifetime disappears. |

The [exporter](soc/review.py) includes an approved finding only when all its cited records are selected. The [regression test](tests/test_reports.py) checks the text of both files.

I also tested the optional Gemini request and citation checks with mocked responses. A valid event ID can still support the wrong claim. E2 proves registration, for example, but says nothing about a successful run. The reviewer has to check that distinction. I did not evaluate live Gemini responses.

## Results by machine

For a separate ranking experiment, I grouped LANL authentication events by source machine in five-minute windows. A rule requiring ten failures across at least three destinations missed all 180 labelled test windows. [119 had no failures](results/diagnostics.json). I then tested whether account and machine history could help rank the queue.

| Days 13–30 | v1.1 | v1.2 |
|---|---:|---:|
| Labelled windows detected | 79/180 | 128/180 |
| Precision across all alerts | 12.21% | 11.27% |
| Labelled windows among up to 14 reviews per day | 20/208 | 46/215 |

The daily shortlist improved even as precision across the full queue fell. To see where the gains came from, I split the [v1.2 results](results/v12/evaluation.json) by source.

| Source | Seen on days 1–8 | Labelled windows detected | Sessions detected |
|---|---|---:|---:|
| C17693 | Yes | 127/163 | 138/169 |
| C19932 | Yes | 1/13 | 1/11 |
| C22409 | No | 0/4 | 0/3 |

A session groups Red Team events for the same account and source until a gap of at least 15 minutes. Several sessions can share a window. **138 of 139 detected sessions came from C17693.** When I removed that source from training and threshold selection, detection on it fell to 5 of 169 sessions.

I would test the ranking on more unseen machines before using it to prioritise a shift. I would also repeat the simpler 53-feature model on the larger training set. It scored 20.01% F1 here, slightly above the 109-feature model at 19.45%.

[Detailed comparison in Vietnamese](reports/benchmark.md) · [Reproduction steps](docs/Reproduce.md)
