# Ca trực · Windows incident investigation

I built Ca trực to investigate Windows alerts and write incident reports from the original logs. It runs locally with Python, SQLite and Streamlit.

In [case HS-001](REPORT.md), a rule flagged the creation of a hidden scheduled task. The Windows Security log recorded its deletion one second later. That second event never appeared in the alert list. Neither record tells us whether the task ran.

[Investigation report](REPORT.md) · [Phân tích ba bản ghi](reports/README.md) · [Kết quả thử nghiệm ML](reports/benchmark.md)

![Case queue with the task creation and deletion one second apart](docs/images/queue.png)

## Run the sample

Use Python 3.11. On Windows, run `.\start.ps1` to create a virtual environment and start the app. To install manually, activate a virtual environment and run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open [Ca trực](http://127.0.0.1:8503). The interface is in Vietnamese. The [eight sample events](examples/demo/events.json) are synthetic. The sample runs offline after installation.

1. Search for `4699` in **Hàng đợi**. Click **Mở** on HS-001.
2. Compare E2 and E3 in **Diễn biến**, then check which one appears in **Cảnh báo và IOC**.
3. Under **Nhận định**, choose **Từ nhật ký** and **Gửi duyệt**. Approve the two factual findings.
4. In **Báo cáo**, select E1, E2 and E3. Remove E3 and check which sentence disappears.

[Export with E3](reports/HS-001.md) · [Export without E3](reports/HS-001-without-E3.md)

## Detection experiment

I used [LANL authentication logs](https://csr.lanl.gov/data/cyber1/) to compare a failed-login rule, Isolation Forest and Extra Trees. Each model ranks five minutes of activity on one source machine. This experiment runs separately from the Windows investigation.

With a limit of 14 reviews per day, the v1.2 shortlist included 46 labelled windows out of 215, up from 20 out of 208 for v1.1. Both models missed all four labelled windows on C22409, the only new machine with Red Team labels. See the [breakdown by machine](REPORT.md#results-by-machine).

## Data and setup

- [Windows Threat Hunting](https://github.com/Cuong-VnC/windows-threat-hunting) supplies the event and alert files. [Automated Threat Intelligence](https://github.com/Cuong-VnC/automated-threat-intelligence) supplies optional IOC assessments. See the [source notice](docs/Project1-NOTICE.txt) and [license](docs/Project1-LICENSE.txt).
- The app stores case decisions in `local/cases.sqlite`. Keep this database, private logs and API keys out of Git.
- Offline drafts use templates. To try Gemini, set `GEMINI_API_KEY` in the process environment. Review the outgoing fields before approving a request. The app records proposed actions without running them.

[Run the tests and reproduce the experiments](docs/Reproduce.md)
