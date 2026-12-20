# Project 3 | From a Windows alert to an incident report

[Case exports](reports/) · [Detection experiments](reports/benchmark.md) · [Source code](soc/)

The question I wanted to answer was simple. If a scheduled task appears and disappears within a second, what can I actually put in the incident report?

## The Windows case

I imported eight synthetic events and five rule matches from [Project 1](examples/demo/alerts.json). The [correlation code](soc/cases.py) grouped four alerts into HS-001. The fifth went into a separate case. These are the three records I kept for the handoff.

| 12 Jan 2026, UTC | Record | What I could verify |
|---|---|---|
| 09:00:01.1234567 | E1 / 1102 | The Security log was cleared. |
| 09:00:02.1234567 | E2 / 4698 | Task T01 was created. The rule flagged a hidden task configured to run as SYSTEM. |
| 09:00:03.1234567 | E3 / 4699 | T01 was deleted one second later. This record had no alert of its own. |

![Event 4698 in the case timeline](screenshots/02-dieu-tra.png)

I grouped alerts by host, user and logon session, with a 15-minute limit from the first alert. For each alert I also checked the surrounding five minutes on either side. This second step brought E3 into the timeline. E2 and E3 shared the same task name and logon session.

The Registry change at 09:00:06 was easy to misread. It happened on the same computer only three seconds after E3. The [event](examples/demo/events.json) lacked a logon session ID, so I kept it out of the finding. Matching on time and host alone would have grouped it with the task.

### Decision and handoff

I kept the high priority from E1. The [Project 2 assessments](examples/demo/enriched_alerts.json) showed no IOC for E1 and a restricted lookup for E2. Neither gave me a score that would justify changing the priority.

A temporary maintenance task could explain the short lifetime. I would ask the endpoint owner for the approved change record, Task Scheduler operational log and process creation records for that interval. Without those records, I would leave execution unconfirmed. No endpoint action was taken.

## Checking the report

I tested the export twice with identical review decisions.

| Selected records | Result |
|---|---|
| [E1, E2 and E3](reports/HS-001.md) | The report cites E2 and E3 for the one-second lifetime. |
| [E1 and E2](reports/HS-001-without-E3.md) | Creation is still visible. The deletion and lifetime claim disappear. |

The [replay](tools/replay_case.py) uses fixed choices on a disposable database. It accepts the two factual drafts and rejects the follow-up draft. The [test](tests/test_reports.py) compares the regenerated text with both published files. The analyst can make different decisions in the app.

The optional Gemini integration checks whether a draft cites an event in the case. A valid citation can still lead to a wrong conclusion. For example, E2 is a valid source for task creation but cannot establish execution. That is why [review and approval](soc/review.py) are separate from draft generation. I tested request approval and invalid references with mocked responses. I did not measure live Gemini accuracy or analyst time saved.

## Would the detector help during a shift?

I used [LANL authentication data](https://csr.lanl.gov/data/cyber1/) for this question. The Windows case above has no LANL score. Each model input represents five minutes of activity on one source machine.

The first rule required at least ten failed authentications across three destinations. Of the 180 labelled test windows, [119 had no failures and none reached ten](results/diagnostics.json). Combining the rule with Isolation Forest added 2,247 background alerts without catching another labelled window.

I added account and machine history and compared the highest-ranked alerts under a limit of 14 reviews per day. The cap is a lab assumption. The figures below come from ranking each completed day.

| Measure | v1.1 | v1.2 |
|---|---:|---:|
| Labelled windows found | 79/180 | 128/180 |
| Precision across all alerts | 12.21% | 11.27% |
| Labelled windows in the daily shortlist | 20/208 | 46/215 |

The shortlist improved while precision across the full queue fell. Reporting just one of those numbers would hide the trade-off.

## What changed when I left one machine out

At first, 139 of 183 sessions detected looked promising. Then I checked the [breakdown by machine](results/v12/evaluation.json). **138 of the 139 detections came from C17693.** When I excluded that source from training and threshold selection, the same approach detected only 5 of its 169 sessions.

I also tested the earlier 53 features on the larger training sample. They achieved 20.01% F1 against 19.45% for the 109-feature model. The extra features reduced background alerts but also missed more labelled activity.

My main takeaway was to check where the detections came from before comparing overall scores. I would use the ranking for a review exercise and test on more independent machines before relying on it for response decisions.

[Full comparison and limitations](reports/benchmark.md) · [Reproduction steps](docs/Reproduce.md)
