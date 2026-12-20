import json
import os
from pathlib import Path

import pytest

from soc import cases as c
from soc import review as v
from soc.db import ROOT, connect, one, rows, sha
from soc.intake import demo, from_path, ingest, tick


@pytest.fixture
def data():
    db = connect(":memory:")
    run = ingest(db, demo())
    yield db, run, c.case(db, 1)
    db.close()


def edit(files, name, fn):
    d = json.loads(files[name])
    fn(d)
    files[name] = json.dumps(d).encode()
    if name in ("events.json", "alerts.json"):
        edit(files, "manifest.json", lambda z: z["artifacts"].update({name: sha(files[name])}))


def test_join(data):
    db, run, case = data
    assert ingest(db, demo()) == run
    assert len(c.queue(db, run)) == 2
    assert [x["n"] for x in c.queue(db, run)] == [4, 1]
    assert [x["seq"] for x in c.timeline(db, case) if x["role"] == "main"] == [1, 2, 4, 5]
    assert [x["seq"] for x in c.timeline(db, case) if x["role"] == "weak"] == [6]
    (link,) = c.task_pairs(c.timeline(db, case))
    assert [x["seq"] for x in link] == [2, 3]
    assert link[1]["tick"] - link[0]["tick"] == 10**9
    assert all(x["score"] is None for x in c.alerts(db, 1))
    assert not db.execute("pragma foreign_key_check").fetchall()


def test_live_sources():
    base = Path(os.getenv("PROJECT1_RUNS", ROOT.parent / "windows-threat-hunting/reports/runs"))
    p2 = ROOT.parent / "automated-threat-intelligence/reports/project1.enriched_alerts.json"
    demo_run = base / "portfolio-release-demo"
    validations = sorted(p for p in base.glob("validation-*") if p.is_dir())
    if not demo_run.is_dir() or not validations or not p2.is_file():
        pytest.skip("Local project outputs optional")
    db = connect(":memory:")
    run = ingest(db, from_path(demo_run, p2))
    assert run == ingest(db, demo())
    for path, n in zip(
        ["benign", "case001", "case002", "case003", "case004", "case005"], [0, 1, 1, 2, 1, 1]
    ):
        run = ingest(db, from_path(validations[-1] / path))
        assert sum(x["n"] for x in c.queue(db, run)) == n
    assert one(db, "SELECT count(*) n FROM events")["n"] == 134
    assert not db.execute("pragma foreign_key_check").fetchall()


@pytest.mark.parametrize(
    "name,key,value",
    [
        ("manifest", "state", "failed"),
        ("manifest", "event_count", 0),
        ("manifest", "run_id", "other"),
        ("events", "schema_version", "0.9"),
        ("alerts", "schema_version", "0.9"),
        ("enriched_alerts", "count", 0),
        ("enriched_alerts", "run_status", "stopped"),
        ("enriched_alerts", "source_run_id", "not-the-batch"),
        ("enriched_alerts", "scope", "unknown"),
        ("enriched_alerts", "source_schema_version", "0.1"),
        ("enriched_alerts", "origin", "x"),
        ("enriched_alerts", "schema_version", "1.2"),
    ],
)
def test_bad_header(name, key, value):
    files = demo()
    edit(files, name + ".json", lambda d: d.update({key: value}))
    db = connect(":memory:")
    with pytest.raises(ValueError):
        ingest(db, files)
    assert not rows(db, "SELECT * FROM batches")


def test_conflicts(data):
    db, run, _ = data
    files = demo()
    files["events.json"] += b" "
    with pytest.raises(ValueError, match="SHA-256"):
        ingest(db, files)
    files = demo()
    edit(
        files,
        "events.json",
        lambda d: d["events"][0].update(evidence_id=d["events"][1]["evidence_id"]),
    )
    with pytest.raises(ValueError):
        ingest(db, files)
    files = demo()
    edit(files, "enriched_alerts.json", lambda d: d["alerts"][0].update(evidence_ids=["ev-bad"]))
    with pytest.raises(ValueError):
        ingest(db, files)
    assert len(c.queue(db, run)) == 2


def test_no_p2_or_partial(data):
    db, run, _ = data
    files = demo()
    files.pop("enriched_alerts.json")
    independent = ingest(db, files)
    assert independent != run and len(c.queue(db, independent)) == 2

    def reduce(d):
        d.update(scope="filtered", count=1, alerts=d["alerts"][:1])
        d["alerts"][0]["assessment"].update(score=0, state="scored")

    files = demo()
    edit(files, "enriched_alerts.json", reduce)
    partial = ingest(db, files)
    rs = rows(db, "SELECT score FROM assessments WHERE analysis=?", partial)
    assert rs == [dict(score=0)]
    assert len(c.queue(db, partial)) == 2


@pytest.mark.parametrize(
    "stamp",
    ["2026-01-01", "01-02-23", "2026-01-01T00:00:00+01:00", "2026-01-01T00:00:00.0000000000Z"],
)
def test_utc(stamp):
    with pytest.raises(ValueError):
        tick(stamp)


def test_time_precision():
    assert tick("2026-01-01T00:00:00.000000001Z") - tick("2026-01-01T00:00:00Z") == 1


@pytest.mark.parametrize("time,count", [("09:05:00", 2), ("09:15:01", 3)])
def test_group_boundary(time, count):
    files = demo()
    files.pop("enriched_alerts.json")
    stamp = "2026-01-12T" + time + ".1234567Z"
    edit(files, "events.json", lambda d: d["events"][4].update(timestamp=stamp))
    edit(files, "alerts.json", lambda d: d["alerts"][3].update(timestamp=stamp))
    db = connect(":memory:")
    assert len(c.queue(db, ingest(db, files))) == count


def test_break():
    files = demo()
    files.pop("enriched_alerts.json")
    edit(files, "events.json", lambda d: d["events"][2].update(event_id=4634))
    db = connect(":memory:")
    assert len(c.queue(db, ingest(db, files))) == 3


def test_report(data):
    db, run, case = data
    v.add(db, case, v.drafts(db, case), "A")
    case = c.case(db, 1)
    for item in v.findings(db, case):
        v.review(db, case, item["id"], "A", item["kind"] != "Cần xác minh", item["body"])
        case = c.case(db, 1)
    for selected in [["E2", "E3"], ["E1", "E2", "E3"]]:
        md = v.report(db, case, selected)
        assert md.count("ev-") == len(selected) and "1 giây" in md
        assert "Đối chiếu lịch sử" not in md
        v.register_export(db, case, md)
    assert "1 giây" not in v.report(db, case, ["E1", "E2"])
    assert len(rows(db, "SELECT * FROM exports")) == 2


@pytest.mark.parametrize("sel", [[], ["E6"], ["E1", "E1"], ["E1", "E2", "E3", "E4"], ["E999"]])
def test_report_invalid(data, sel):
    db, run, case = data
    with pytest.raises(ValueError):
        v.report(db, case, sel)


def test_optimistic_and_state(data):
    db, run, case = data
    with pytest.raises(ValueError):
        c.decide(db, case, "A", c.CLOSED, "no", 3)
    with pytest.raises(ValueError):
        c.decide(db, case, "A", c.OPEN, "", 3)
    assert c.case(db, 1) == case
    c.decide(db, case, "A", c.OPEN, "review", 3)
    with pytest.raises(ValueError):
        c.decide(db, case, "B", c.OPEN, "old tab", 1)
    with pytest.raises(ValueError):
        c.decide(db, c.case(db, 1), "A", c.REVIEW, "check", 3, c.VERDICTS[-1])
    for state in (c.REVIEW, c.CLOSED):
        c.decide(db, c.case(db, 1), "A", state, "verify", 3, c.VERDICTS[-1], "tomorrow")
    with pytest.raises(ValueError):
        v.add(db, c.case(db, 1), v.drafts(db, case), "A")
    c.decide(db, c.case(db, 1), "A", c.OPEN, "reopen", 3)
    assert c.case(db, 1)["status"] == c.OPEN and len(c.history(db, 1)) == 5
    assert c.case(db, 1)["revision"] == 2


def test_pending_blocks_close(data):
    db, run, case = data
    v.add(db, case, v.drafts(db, case), "A")
    c.decide(db, c.case(db, 1), "A", c.OPEN, "review", 3)
    c.decide(db, c.case(db, 1), "A", c.REVIEW, "check", 3, c.VERDICTS[0])
    with pytest.raises(ValueError, match="chưa duyệt"):
        c.decide(db, c.case(db, 1), "A", c.CLOSED, "check", 3, c.VERDICTS[0])


def test_split_and_merge(data):
    db, run, case = data
    v.add(db, case, v.drafts(db, case), "A")
    target = c.regroup(db, c.case(db, 1), "A", "reason", selected=[c.alerts(db, 1)[0]["ref"]])
    assert len(c.queue(db, run)) == 3 and not v.findings(db, c.case(db, 1))
    assert len(v.findings(db, case)) == 3
    c.regroup(db, c.case(db, target), "A", "reason", move_to=c.case(db, 1))
    assert len(c.queue(db, run)) == 2 and len(c.alerts(db, 1)) == 4
    assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_ai_consent_and_safety(data, monkeypatch):
    db, run, case = data
    payload = v.package(db, case)
    raw = json.dumps(payload)
    for s in ("ScriptBlockText", "TaskContent", "LAB-WIN", "S-1-5", "ev-", "0x1234", "E6"):
        assert s not in raw
    token = v.fingerprint(case, payload)
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    calls = []

    class Fake:
        status_code = 200
        content = b""
        bad = False

        def json(self):
            content = json.dumps(
                [{"kind": "Dữ kiện", "body": "Ghi nhận E1", "refs": ["E99" if self.bad else "E1"]}]
            )
            return {"candidates": [{"content": {"parts": [{"text": content}]}}]}

    response = Fake()

    def send(url, **kw):
        calls.append(kw["json"])
        return response

    monkeypatch.setattr(v.requests, "post", send)
    with pytest.raises(ValueError):
        v.ask(db, case, None)
    assert not calls
    result = v.ask(db, case, token)
    assert result[0]["refs"] == ["E1"] and calls == [payload]
    response.bad = True
    with pytest.raises(ValueError):
        v.ask(db, case, token)
    v.add(db, case, result, "A")
    with pytest.raises(ValueError):
        v.ask(db, case, token)
    assert len(calls) == 2


def test_fail_closed(data, monkeypatch):
    db, run, case = data
    token = v.fingerprint(case, v.package(db, case))
    monkeypatch.setenv("GEMINI_API_KEY", "only-a-test")

    def timeout(*a, **kw):
        raise v.requests.Timeout()

    monkeypatch.setattr(v.requests, "post", timeout)
    with pytest.raises(ValueError, match="ngoại tuyến"):
        v.ask(db, case, token)
    assert len(v.drafts(db, case)) == 3
    assert "https://" not in v.safe("![x](https://example.invalid) <script>")
