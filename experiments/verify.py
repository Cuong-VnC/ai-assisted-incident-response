"""Independent audit of the frozen evaluation, with equal-budget triage."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from soc.inference import score
from soc.ml import METHODS, features, metrics, select

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "local/predictions"
R = ROOT / "results"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    data = json.loads((R / "evaluation.json").read_text(encoding="utf8"))
    assert data["protocol_hash"] == digest(ROOT / "docs/protocol.md")
    assert data["model_hash"] == digest(R / "isolation_forest.npz")
    sample = np.load(ROOT / "local/training_sample.npy", allow_pickle=False)
    assert not sample[:, 10:].any() and sample[:, 0].max() < 8 * 288 - 3
    assert int(data["preprocessing"]["summary"].split()[1]) == sum(
        d["events"] for d in data["days"]
    )
    limit = data["review_limit"]
    checks = 0
    positive = []
    val = []
    budget = {k: dict(reviewed=0, hits=0) for k in METHODS}
    for day in range(9, 31):
        df = pd.read_parquet(P / f"{day:02}.parquet")
        row = data["days"][day - 1]
        assert len(df) == row["used"] and df.label.sum() == row["positive"]
        assert df.bucket.between((day - 1) * 288, day * 288 - 1).all()
        assert not df.duplicated(["bucket", "host"]).any()
        a = (df.fail >= 10) & (df.failed_dest >= 3)
        assert (a == df.rule).all()
        r = df.iloc[:1, :10].to_numpy(dtype=np.uint32)
        values = features(r, data["median"])[0][0]
        assert (
            abs(score(R / "isolation_forest.npz", data["model_hash"], values) - df.score.iloc[0])
            < 1e-10
        )
        checks += 1
        if day < 13:
            val.append(df[["label", "score", "rule"]])
            continue
        positive.append(df.loc[df.label].copy())
        b = df.score.ge(data["threshold"])
        for method, mask in zip(METHODS, [a, b, a | b]):
            cm = metrics(df.label, mask)
            assert cm == data["daily"][day - 13][method]
            sub = df.loc[mask].copy()
            sub["consensus"] = sub.rule & sub.score.ge(data["threshold"])
            order = {
                "rules": ["fail", "failed_dest"],
                "ml": ["score"],
                "hybrid": ["consensus", "score"],
            }[method]
            picked = sub.sort_values(
                order + ["bucket", "host"], ascending=[False] * len(order) + [True, True]
            ).head(limit)
            budget[method]["reviewed"] += len(picked)
            budget[method]["hits"] += int(picked.label.sum())
    v = pd.concat(val, ignore_index=True)
    assert select(v.label.to_numpy(), v.score.to_numpy())[0]["threshold"] == data["threshold"]
    assert max(1, int(v.rule.sum() // 4)) == limit
    for k, m in data["metrics"].items():
        for key in ("tp", "fp", "tn", "fn", "n"):
            assert sum(d[k][key] for d in data["daily"]) == m[key]
    for group in data["samples"].values():
        for e in group:
            assert (
                abs(
                    score(R / "isolation_forest.npz", data["model_hash"], e["values"]) - e["score"]
                )
                < 1e-10
            )
            checks += 1
    audit = dict(
        days_verified=22,
        tree_checks=checks,
        daily_limit=limit,
        budget=budget,
        model=data["model_hash"],
    )
    (R / "audit.json").write_text(json.dumps(audit, indent=2), encoding="utf8")
    g = pd.concat(positive)
    found = g.score.ge(data["threshold"])
    diagnostic = dict(
        n=len(g),
        zero_fail=int((g.fail == 0).sum()),
        under_10=int((g.fail < 10).sum()),
        under_3=int((g.failed_dest < 3).sum()),
        fewer5=int((g.total <= 5).sum()),
        hosts=int(g.host.nunique()),
        top_host=int(g.host.value_counts().iloc[0]),
        found_hosts=int(g.loc[found, "host"].nunique()),
        found_no_errors=int(((g.fail == 0) & found).sum()),
    )
    (R / "diagnostics.json").write_text(json.dumps(diagnostic, indent=2), encoding="utf8")
    print(audit)


if __name__ == "__main__":
    verify()
