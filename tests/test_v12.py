import json
import shutil
import subprocess

import numpy as np
import pytest

from soc.context11 import tree_score
from soc.context12 import EXTRA, NEW, boundary, build_sessions, extend, summarize
from soc.db import ROOT, sha

V = ROOT / "results/v12"


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def test_same_review_budget():
    scores = read(V / "budget.json")
    assert scores["v11"]["review"].keys() == scores["v12"]["review"].keys()
    for item in scores.values():
        assert len(item["ranks"]) == 4
        for limit, row in item["review"].items():
            assert row["tp"] + row["fp"] == int(limit)
            assert row["tp"] == sum(rank <= int(limit) for rank in item["ranks"])
            assert row["sessions"] <= 3


def test_grouping():
    tags = [
        (1, "a", 1, 4),
        (1, "a", 1, 4),
        (900, "a", 1, 2),
        (1800, "a", 1, 4),
        (300, "b", 1, 4),
        (300, "a", 2, 4),
        (300, "b", 1, 5),
    ]
    result = build_sessions(list(reversed(tags)))
    assert len(result) == 4
    assert result[0] == dict(first=1, last=900, host=1, buckets=[0, 2], events=2)
    assert result[1]["events"] == 2
    assert result[-1]["first"] == 1800


def test_session_detection_requires_exact_window():
    rows = build_sessions([(299, "u", 100, 4), (606, "u", 100, 5), (100, "v", 100, 1)])
    assert summarize(rows, {(1, 100), (2, 555)})["found"] == 0
    chosen = summarize(rows, {(0, 100), (2, 100)})
    assert chosen["n"] == chosen["found"] == 2 and chosen["median_seconds"] == 100.5
    assert summarize(rows, {(2, 100)})["median_seconds"] == 601
    assert summarize([], {})["recall"] is None
    assert summarize(build_sessions([(300, "u", 1, 3)]), {(0, 1)})["median_seconds"] == 0


def test_threshold():
    s = np.array([0.9, 0.9, 0.6, 0.5, 0.1])
    assert boundary(s, 0.2)["fp"] == 0
    assert boundary(s, 0.4)["fp"] == 2
    assert boundary(s, 0.000001)["cut"] > 0.9
    for rate in [0.2, 0.4, 0.8]:
        b = boundary(s, rate)
        assert sum(s >= b["cut"]) == b["fp"] <= b["budget"]


@pytest.mark.parametrize("x,r", [([], 0.1), ([np.inf], 0.5), ([0.1], 0), ([0.1], 1)])
def test_bad_reference(x, r):
    with pytest.raises(ValueError):
        boundary(x, r)


def test_new_feature_width_and_rates():
    old = np.zeros((2, 53), np.float32)
    old[1, 11] = 2
    extra = np.zeros((2, len(EXTRA)), np.uint32)
    extra[1, 0] = 1
    ext = extend(old, extra)
    assert ext.shape == (2, 109) and ext[1, 85] == 0.5 and not ext[0].any()
    with pytest.raises(ValueError):
        extend(old, extra[:1])


def test_history_is_prospective(tmp_path):
    if not shutil.which("g++"):
        pytest.skip("C++ compiler optional")
    exe = tmp_path / "history.exe"
    subprocess.run(
        [
            "g++",
            "-O2",
            "-std=gnu++14",
            "-DCONTEXT12",
            str(ROOT / "tools/history.cpp"),
            "-o",
            str(exe),
        ],
        check=True,
    )

    def run(suffix):
        def event(t, h):
            return f"{t},U1@DOM1,U1@DOM1,C{h},C5,NTLM,Network,LogOn,Success\n"

        raw = (
            "".join(event(i, 3) for i in (1, 2, 3))
            + event(4, 1)
            + event(301, 2)
            + suffix
            + event(2592000, 5)
        )
        subprocess.run([str(exe)], cwd=tmp_path, input=raw.encode(), check=True)
        a = np.fromfile(tmp_path / "hist01.bin", dtype="<u4").reshape(-1, 34)
        return [dict(zip(EXTRA, row[2:], strict=True)) for row in a]

    rows = run("")
    later = run("650,U1@DOM1,U1@DOM1,C1,C6,NTLM,Network,LogOn,Fail\n")
    assert rows == later[:3]
    assert rows[1]["guest"] == rows[1]["switched"] == 0
    assert rows[2]["guest"] == rows[2]["switched"] == rows[2]["same_hour"] == 1
    assert rows[2]["guest_familiar_dst"] == rows[2]["guest_net_ok"] == 1


@pytest.fixture(scope="module")
def data():
    return read(V / "evaluation.json")


def test_release_hashes_and_counts(data):
    t = data["train"]
    assert data["protocol"] == sha((ROOT / "docs/protocol-v12.md").read_bytes())
    assert data["baseline"] == sha((ROOT / "results/v11/evaluation.json").read_bytes())
    assert t["model"] == sha((V / "model.npz").read_bytes())
    assert t["positive"] == sum(t["hosts"].values()) == 147
    assert t["background"] == 298000 and len(t["names"]) == 109
    assert t["names"][53:] == NEW
    audit = read(V / "audit.json")
    assert audit["model"] == t["model"]
    assert audit["positives"] == 180 and audit["sessions"] == 183
    assert audit["policies"] == len(data["cuts"]) and audit["checked"] >= 540


def test_cohorts(data):
    v11 = read(ROOT / "results/v11/evaluation.json")
    for subset in ("all", "new", "seen"):
        for k in ("v11", "v11_recall"):
            assert v11[subset][k] == data[subset][k]
    for k, c in data["cuts"].items():
        p = data["all"][k]
        if "budget" in c:
            assert c["fp"] <= c["budget"]
        for col in ["tp", "fp", "tn", "fn", "n"]:
            assert p[col] == data["new"][k][col] + data["seen"][k][col]
            assert p[col] == sum(day["all"][k][col] for day in data["days"])
        assert p["tp"] + p["fn"] == 180
        assert p["hits"] <= p["reviewed"] <= 14 * 18
    assert sum(data["changes"].values()) == 180


def test_source_exclusions(data):
    for host, group in data["folds"]["hosts"].items():
        for version, p in group.items():
            policy = p["policy"]
            assert policy["fp"] <= policy["budget"]
            assert policy["train"] + policy["excluded"] == {"v11": 100041, "v12": 298147}[version]
            assert p["tp"] + p["fn"] == data["by_host"].get(host, {"positive": 0})["positive"]
            if host in data["by_host"] and not data["by_host"][host]["known"]:
                assert not policy["excluded"]
                assert host not in data["train"]["hosts"]


def test_replay_all_positive_windows(data):
    items = read(V / "replay.json")
    assert sum(r["positive"] for r in items) == 180
    with np.load(V / "model.npz", allow_pickle=False) as model:
        assert len(model.files) == 256
        y = tree_score([model[f"t{i}"] for i in range(256)], [r["x"] for r in items])
    np.testing.assert_allclose(y, [r["v12"] for r in items], rtol=0, atol=1e-12)
    for version in ("v11", "v12"):
        positives = {
            (r["bucket"], r["host"])
            for r in items
            if r["positive"] and r[version] >= data["cuts"][version]["cut"]
        }
        assert len(positives) == data["all"][version]["tp"]
        assert summarize(data["timeline"], positives) == data["sessions"][version]
        assert (
            sum(x[version] is not None for x in data["timeline"])
            == data["sessions"][version]["found"]
        )
    assert sum(data["changes_sessions"].values()) == 183
