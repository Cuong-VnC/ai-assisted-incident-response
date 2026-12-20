import json
import shutil
import subprocess

import numpy as np
import pytest

from soc.context11 import CONTEXT, NAMES, align, threshold, transform, tree_score
from soc.db import ROOT, sha

R = ROOT / "results/v11"


def test_no_future(tmp_path):
    if not shutil.which("g++"):
        pytest.skip("C++ compiler optional")
    exe = tmp_path / "test.exe"
    subprocess.run(
        ["g++", "-O2", "-std=gnu++14", str(ROOT / "tools/history.cpp"), "-o", str(exe)], check=True
    )

    def line(time, src=100, dst=101, acc="U1", status="Success"):
        return f"{time},{acc}@DOM1,{acc}@DOM1,C{src},C{dst},Kerberos,Network,LogOn,{status}\n"

    def run(extra):
        content = (
            line(1)
            + line(2)
            + line(300, dst=100)
            + line(301)
            + line(302, dst=102)
            + line(303, acc="C9$")
            + extra
            + line(2592000)
        )
        subprocess.run([str(exe)], input=content.encode(), cwd=tmp_path, check=True)
        return np.fromfile(tmp_path / "hist01.bin", dtype="<u4").reshape(-1, 32)

    base = run("")
    future = run(line(601, dst=101, acc="U7", status="Fail") + line(601, src=202))
    np.testing.assert_array_equal(base, future[:2])
    first, next_row = [dict(zip(CONTEXT, r[2:], strict=True)) for r in base]
    assert (
        first["remote"] == first["new_user_dst"] == first["new_user_src"] == first["no_local"] == 2
    )
    assert (
        next_row["remote"] == 2 and next_row["new_user_dst"] == 1 and next_row["new_user_src"] == 0
    )
    assert (
        next_row["no_local"] == 0
        and next_row["recent_remote"] == 2
        and next_row["recent_new"] == 1
    )


def test_align():
    r = np.array([[0, 9, 3], [0, 10, 2], [1, 9, 1]], np.uint32)
    h = np.zeros((2, 32), np.uint32)
    h[:, :3] = [[1, 9, 1], [0, 9, 2]]
    out = align(r, h)
    assert out[:, 0].tolist() == [2, 0, 1]
    with pytest.raises(ValueError):
        align(r, np.vstack((h, h)))


def test_unseen_features():
    x = np.zeros((3, len(CONTEXT)), np.uint32)
    x[1, 0] = 3
    x[1, 1] = 2
    vec = transform(x)
    assert vec.shape == (3, len(NAMES)) and np.isfinite(vec).all()
    assert vec[0].sum() == 0 and vec[1, len(CONTEXT)] == pytest.approx(2 / 3)


def test_threshold_ties():
    y = np.array([True, False, False, False, False])
    s = np.array([0.9, 0.9, 0.9, 0.4, 0.1])
    res = threshold(y, s, cap=0.25)
    assert res["main"]["tp"] == 0 and res["main"]["fp"] <= 1
    res = threshold(y, s, cap=0.5)
    assert res["main"]["tp"] == 1 and res["main"]["fp"] == 2


def test_threshold_no_test_data():
    for bad in [np.zeros(5, dtype=bool), np.ones(5, dtype=bool)]:
        with pytest.raises(ValueError):
            threshold(bad, np.zeros(5))


@pytest.fixture(scope="module")
def snap():
    return json.loads((R / "evaluation.json").read_text(encoding="utf8"))


def test_frozen(snap):
    assert snap["protocol"] == sha((ROOT / "docs/protocol-v11.md").read_bytes())
    assert snap["v10"] == sha((ROOT / "results/evaluation.json").read_bytes())
    assert snap["train"]["model"] == sha((R / "model.npz").read_bytes())
    assert snap["train"]["background"] == 100000 and snap["train"]["positive"] == 41
    for k, cm in snap["validation"].items():
        if k != "v10":
            assert cm["fpr"] <= 0.001
    assert snap["train"]["names"][11:] == NAMES


def test_scores(snap):
    with np.load(R / "model.npz", allow_pickle=False) as f:
        trees = [f[n] for n in f.files]
    assert len(trees) == 128
    cases = sum(snap["examples"].values(), [])
    assert cases
    np.testing.assert_allclose(
        tree_score(trees, [c["x"] for c in cases]), [c["score"] for c in cases], atol=1e-12, rtol=0
    )


def test_counts(snap):
    assert len(snap["days"]) == 18
    for k, m in snap["all"].items():
        assert m["n"] == 23165650 and m["tp"] + m["fn"] == 180 and m["reviewed"] <= 252
        for field in ["tp", "fp", "tn", "fn", "n", "reviewed", "hits"]:
            assert m[field] == sum(d["all"][k][field] for d in snap["days"])
        for field in ["tp", "fp", "tn", "fn", "n"]:
            assert m[field] == snap["seen"][k][field] + snap["new"][k][field]
    assert snap["all"]["v10"]["tp"] == 5 and snap["all"]["v10"]["fp"] == 66135
    assert snap["all"]["v11"]["tp"] == 5 + snap["delta"]["added"] - snap["delta"]["lost"]
    assert (
        snap["delta"]["added"]
        + snap["delta"]["missed"]
        + snap["delta"]["both"]
        + snap["delta"]["lost"]
        == 180
    )
