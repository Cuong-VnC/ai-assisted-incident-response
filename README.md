# AI-Assisted Incident Response

I built **Ca trực** to follow a Windows alert from the first log entry to a short incident report. I also tested how many labelled events would reach an analyst reviewing up to 14 alerts a day.

[Project report](REPORT.md) · [Điều tra HS-001 bằng tiếng Việt](reports/README.md) · [Detection results](reports/benchmark.md)

Python 3.11 · SQLite · Streamlit · scikit-learn

## A task that lasted one second

In the [sample case](examples/demo/), Windows logged the creation of a scheduled task at 09:00:02 and its deletion at 09:00:03. Only the first event triggered a rule. I found the second by looking at nearby events from the same logon session. The two records tell me how long the task existed. I still need evidence that it ran.

You can check what happens to that finding when the deletion record is missing. Compare the [three-event export](reports/HS-001.md) with the [two-event export](reports/HS-001-without-E3.md).

![Windows case queue with the timeline and IOC assessments for HS-001](screenshots/01-hang-doi.png)

## Run locally

Use Python 3.11 in a virtual environment. On Windows, `.\start.ps1` creates the environment and starts the app. For a manual install, run the following from the repository root.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open [Ca trực](http://127.0.0.1:8503). The interface is in Vietnamese. The sample, saved models and report export work offline after installation.

1. Search for `4699`, open **HS-001** and compare E2 and E3 under **Diễn biến**.
2. Check **Cảnh báo và IOC**. The lookup for E2 was restricted, so its IOC score is missing.
3. In **Nhận định**, select **Từ nhật ký → Gửi duyệt**. Review each draft against the log and record a decision under **Xử lý**.
4. In **Báo cáo**, export E1–E3 as Markdown. Remove E3 to see which finding drops out.

## Detection experiment

Under **Đánh giá ML**, I compared a failed-login rule, Isolation Forest and Extra Trees using [LANL authentication logs](https://csr.lanl.gov/data/cyber1/). The Windows sample is synthetic and stays separate from this experiment.

With the daily review limit, v1.2 put **46 labelled windows in 215 selections**, up from 20 in 208 for v1.1. Both default models missed every labelled window on the one new machine with positive labels. [What went wrong](REPORT.md#what-changed-when-i-left-one-machine-out) · [Reproduce the experiment](docs/Reproduce.md)

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q -rs
python -m tools.replay_case
```

The replay writes both reports to `local/replay/` using an in-memory database. The browser test, `python tools/browser_check.py`, requires Edge on Windows. One integration test uses local outputs from the two related projects and skips when they are absent.

## Data and privacy

- [Windows Threat Hunting](https://github.com/Cuong-VnC/windows-threat-hunting) supplies the events and alerts. [Automated Threat Intelligence](https://github.com/Cuong-VnC/automated-threat-intelligence) supplies the optional IOC assessments. See the [source notice](docs/Project1-NOTICE.txt) and [upstream license](docs/Project1-LICENSE.txt).
- Keep the local SQLite database, raw logs and API keys private. The app is designed for a single local user.
- Offline drafts use templates. Gemini is optional. Set `GEMINI_API_KEY` in the process environment and review the outgoing data before sending. The API tests use mocked responses. Proposed containment actions are recorded only.
