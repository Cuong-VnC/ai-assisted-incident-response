from soc.db import ROOT
from tools.replay_case import render


def test_published_reports_match_reviewed_evidence():
    outputs = render()
    for name, body in outputs.items():
        assert body == (ROOT / "reports" / name).read_text(encoding="utf8")
        assert "Đối chiếu lịch sử chạy tác vụ" not in body
    full = outputs["HS-001.md"]
    partial = outputs["HS-001-without-E3.md"]
    assert full.count("ev-") == 3 and partial.count("ev-") == 2
    assert "1 giây" in full and "1 giây" not in partial
    assert "4699" in full and "4699" not in partial
    assert "1102" in partial and "4698" in partial
