import json
import re

import pytest

from soc import cases, review
from soc.db import ROOT, connect, load_study, rows, sha
from soc.inference import score
from soc.intake import demo, ingest


def test_local_markdown_links():
    pages = [ROOT / "README.md", ROOT / "REPORT.md"]
    for folder in ("docs", "reports"):
        pages.extend((ROOT / folder).glob("*.md"))
    for page in pages:
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf8")):
            path = link.split("#", 1)[0]
            if path and "://" not in path:
                target = (page.parent / path).resolve()
                assert target.is_relative_to(ROOT) and target.exists(), (page.name, link)


def test_documented_commands_have_sources():
    guide = (ROOT / "docs/Reproduce.md").read_text(encoding="utf8")
    commands = re.findall(r"^python -m ((?:experiments|tools)\.[a-z0-9_]+)$", guide, re.M)
    assert "experiments.budget_v12" in commands
    for module in commands:
        assert (ROOT / (module.replace(".", "/") + ".py")).is_file(), module


def test_release():
    db = connect(":memory:")
    d = load_study(db)
    assert d and d["protocol_hash"] == sha((ROOT / "docs/protocol.md").read_bytes())
    assert d["model_hash"] == sha((ROOT / "results/isolation_forest.npz").read_bytes())
    assert d["train"] == 100000
    assert d["metrics"]["hybrid"]["tp"] == d["metrics"]["rules"]["tp"] + d["extra"]["gained"]
    assert d["metrics"]["hybrid"]["fp"] == d["metrics"]["rules"]["fp"] + d["extra"]["load"]
    assert len(d["days"]) == 30 and len(d["daily"]) == 18
    for method, cm in d["metrics"].items():
        for key in ("tp", "fp", "tn", "fn", "n"):
            assert sum(row[method][key] for row in d["daily"]) == cm[key]
        assert cm["n"] == cm["tp"] + cm["tn"] + cm["fp"] + cm["fn"]
        assert cm["n"] == sum(r["used"] for r in d["days"][12:])
    load_study(db)
    assert len(rows(db, "select * from experiments")) == 1
    assert not rows(db, "PRAGMA foreign_key_check")
    assert len(rows(db, "select * from predictions")) == 3 * len(rows(db, "select * from windows"))


@pytest.mark.parametrize("group", ["added", "missed", "background"])
def test_inference(group):
    d = json.loads((ROOT / "results/evaluation.json").read_text(encoding="utf8"))
    e = d["samples"][group][0]
    out = score(ROOT / "results/isolation_forest.npz", d["model_hash"], e["values"])
    assert abs(out - e["score"]) < 1e-10
    assert bool(out >= d["threshold"]) == e["ml"]
    with pytest.raises(ValueError):
        score(ROOT / "results/isolation_forest.npz", "bad", e["values"])


def test_demo_report_refs():
    db = connect(":memory:")
    ingest(db, demo())
    c = cases.case(db, 1)
    md = (ROOT / "reports/README.md").read_text(encoding="utf8")
    events = review.evidence(db, c)
    assert md.count("ev-") == 3
    for tag in ["E1", "E2", "E3"]:
        assert events[tag]["ref"] in md


def test_validation_budget():
    d = json.loads((ROOT / "results/evaluation.json").read_text(encoding="utf8"))
    assert d["threshold"] == next(v["threshold"] for v in d["validation"] if v["fpr"] <= 0.005)
    assert d["matched"] <= d["tags"]
    assert d["metrics"]["ml"]["n"] == 23165650
    audit = json.loads((ROOT / "results/audit.json").read_text(encoding="utf8"))
    assert audit["model"] == d["model_hash"]
    assert audit["daily_limit"] == d["review_limit"]
