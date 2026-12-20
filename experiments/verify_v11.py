"""Independent check of replay scores, counts, feature collisions and review budgets."""

import json

import numpy as np
import pandas as pd

from experiments.train import OUT, digest, save
from experiments.train_v11 import METHODS, ROOT, SCORES, D, R, V, day_inputs, design, labeled_train
from soc.context11 import tree_score
from soc.ml import metrics


def verify():
    data = json.loads((V / "evaluation.json").read_text(encoding="utf8"))
    locked = json.loads((D / "locked.json").read_text(encoding="utf8"))
    for k, v in locked.items():
        assert data[k] == v
    assert data["protocol"] == digest(ROOT / "docs/protocol-v11.md")
    assert data["v10"] == digest(R / "evaluation.json")
    assert data["train"]["model"] == digest(V / "model.npz")
    with np.load(V / "model.npz", allow_pickle=False) as saved:
        trees = [saved[f"t{i}"] for i in range(128)]
    base = json.loads((R / "evaluation.json").read_text(encoding="utf8"))
    basic = []
    extended = []
    checked = 0
    totals = {}
    novel = 0
    novel_bg = 0
    bg_remote = 0
    pos_remote = 0
    gaps = np.loadtxt(OUT / "gaps.csv", delimiter=",", dtype=int, ndmin=2)
    gaps[:, 1:] = (gaps[:, 1:] - 1) // 300
    previous = set()
    for day in range(1, 9):
        positives_train, _ = labeled_train(day, gaps)
        previous.update(positives_train[:, 1].tolist())
    by_machine = {}
    for day in range(9, 31):
        s = pd.read_parquet(D / f"scores{day:02d}.parquet")
        r, h, y, old = day_inputs(day)
        assert np.array_equal(s["label"], y) and np.array_equal(s["old"], old)
        assert np.array_equal(s["bucket"], r[:, 0]) and np.array_equal(s.host, r[:, 1])
        chosen = np.unique(np.r_[np.flatnonzero(y), np.linspace(0, len(y) - 1, 16, dtype=int)])
        x = design(r[chosen], h[chosen], base["median"])
        np.testing.assert_allclose(
            tree_score(trees, x), s.v11.to_numpy()[chosen], rtol=0, atol=1e-12
        )
        checked += len(chosen)
        if day < 13:
            continue
        basic.extend(r[y, 2:10].tolist())
        for j in np.flatnonzero(y):
            host = int(r[j, 1])
            item = by_machine.setdefault(
                str(host), dict(positive_in_train=host in previous, n=0, old=0, new=0)
            )
            item["n"] += 1
            item["old"] += int(old[j] >= data["policy"]["v10"][1])
            item["new"] += int(s.v11.iloc[j] >= data["policy"]["v11"][1])
        extended.extend(design(r[y], h[y], base["median"]).tolist())
        pos_remote += int((y & (h[:, 0] > 0)).sum())
        bg_remote += int((~y & (h[:, 0] > 0)).sum())
        novel += int((y & (h[:, 8] > 0)).sum())
        novel_bg += int((~y & (h[:, 8] > 0)).sum())
        for k, (idx, cut) in data["policy"].items():
            values = s[METHODS[idx]]
            positive = values >= cut
            report = data["days"][day - 13]["all"][k]
            for name, value in metrics(y, positive).items():
                assert value == report[name]
            pick = (
                s.loc[positive]
                .sort_values([METHODS[idx], "bucket", "host"], ascending=[False, True, True])
                .head(14)
            )
            assert report["reviewed"] == len(pick) and report["hits"] == int(pick.label.sum())
            if k not in totals:
                totals[k] = {n: 0 for n in ["tp", "fp", "tn", "fn", "hits", "reviewed", "n"]}
            for n in totals[k]:
                totals[k][n] += report[n]
        del s, r, h
    for k, result in totals.items():
        for n, actual in result.items():
            assert data["all"][k][n] == actual
    # For each positive find all background windows with exactly the same feature values.
    # Prefilter by the raw counts; contextual vectors contain the same baseline features.
    import duckdb

    db = duckdb.connect()
    db.execute("SET threads=1;SET memory_limit='300MB'")
    keys = ["total", "success", "fail", "dest", "users", "types", "failed_dest", "peak"]
    positives = pd.DataFrame(basic, columns=keys, dtype=np.uint32).drop_duplicates()
    db.register("positive_keys", positives)
    other = db.execute(
        "SELECT "
        + ",".join(keys)
        + ",count(*) as copies FROM read_parquet(?) JOIN positive_keys USING ("
        + ",".join(keys)
        + ") WHERE NOT label AND bucket>=3456 GROUP BY ALL",
        [str(SCORES / "*.parquet")],
    ).fetchdf()
    copies = {tuple(row[:-1]): int(row[-1]) for row in other.itertuples(index=False, name=None)}
    same = [copies.get(tuple(k), 0) for k in basic]
    audit = dict(
        by_machine=by_machine,
        model=data["train"]["model"],
        tree_checks=checked,
        days=22,
        n_positive=len(basic),
        unique_basic=len(set(map(tuple, basic))),
        unique_context=len(set(map(tuple, extended))),
        same_as_background=sum(n > 0 for n in same),
        same_at_least_1000=sum(n >= 1000 for n in same),
        remote_positive=pos_remote,
        remote_background=bg_remote,
        new_target_positive=novel,
        new_target_background=novel_bg,
    )
    save(V / "audit.json", audit)
    print(audit)


if __name__ == "__main__":
    verify()
