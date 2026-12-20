from soc import cases
from soc.db import connect
from soc.desk import alert_rows, assessment, event_list
from soc.intake import demo, ingest


def test_score_zero_is_distinct_from_missing():
    assert assessment({"score": 0}) == "0/100"
    assert assessment({"score": None, "state": None}) == "Chưa bổ sung"
    assert assessment({"score": None, "state": "restricted"}) == "Hạn chế tra cứu"


def test_case_preview_preserves_context():
    db = connect(":memory:")
    ingest(db, demo())
    events = cases.timeline(db, cases.case(db, 1))
    data = alert_rows(cases.alerts(db, 1), events)
    assert [r[0] for r in data] == ["E1", "E2", "E4", "E5"]
    assert data[1][1] == "T1053.005"
    assert data[1][3] == "Hạn chế tra cứu"
    linked = [e for e in events if e["role"] != "weak"]
    output = event_list(linked)
    assert "4699" in output and "E3" in output and "E6" not in output
    db.close()


def test_untrusted_text_is_escaped():
    output = event_list(
        [
            dict(
                role="context",
                seq=3,
                stamp="2026-01-12T09:00:03Z",
                description="<b>note</b>",
                code=4699,
            )
        ]
    )
    assert "&lt;b&gt;note" in output and "<b>note" not in output
