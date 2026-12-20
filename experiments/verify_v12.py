"""Independent checks of LANL session coverage, rankings, confusion matrices and saved trees."""

import numpy as np
import pandas as pd

from experiments.train_v12 import OUT, ROOT, D, R, V, digest, matrix, raw, read, save
from soc.context11 import tree_score


def label_series():
    tags = pd.read_csv(OUT / "labels.csv", names=["sec", "user", "src", "dst"])
    tags["host"] = tags.src.str[1:].astype(int)
    matched = pd.read_csv(OUT / "matches.csv", names=["sec", "host", "n"])
    assert tags[["sec", "host"]].equals(matched[["sec", "host"]])
    raw_test = tags.sec > 12 * 86400
    events = tags.loc[raw_test & (matched.n > 0)].drop_duplicates().sort_values("sec")
    events["b"] = (events.sec - 1) // 300
    tag = ["user", "host"]
    events["start"] = (events.groupby(tag).sec.diff().fillna(900) >= 900).astype(int)
    events["group"] = events.groupby(tag).start.cumsum()
    out = []
    for (_, host, _), g in events.groupby([*tag, "group"]):
        out.append(
            (int(host), int(g.sec.min()), int(g.sec.max()), len(g), tuple(sorted(set(g.b))))
        )
    return sorted(out), dict(
        label_rows=int(raw_test.sum()),
        unmatched=int((raw_test & (matched.n == 0)).sum()),
        deduplicated=len(events),
        sessions=len(out),
    )


def check():
    lock = read(D / "locked.json")
    assert lock["protocol"] == digest(ROOT / "docs/protocol-v12.md")
    assert lock["baseline"] == digest(V / "evaluation.json")
    lock["cuts"]["v11_recall"] = dict(
        index=0, cut=read(V / "evaluation.json")["policy"]["v11_recall"][1]
    )
    assert digest(D / "model.npz") == lock["train"]["model"]
    with np.load(D / "model.npz", allow_pickle=False) as file:
        arrays = [file[f"t{i}"] for i in range(len(file.files))]
    assert len(arrays) == 256
    series, counts = label_series()
    known = np.load(D / "known.npy", allow_pickle=False)
    results = {}
    positive = set()
    n = 0
    replay = []
    import duckdb

    db = duckdb.connect()
    db.execute("SET threads=1")
    db.execute("SET memory_limit='220MB'")
    for day in range(13, 31):
        path = D / f"scores{day:02}.parquet"
        src = pd.read_parquet(path)
        r, y = raw(day)
        assert np.array_equal(src[["bucket", "host"]].to_numpy(), r[:, :2])
        assert np.array_equal(y, src.label.to_numpy())
        assert np.all(r[:, 0] // 288 == day - 1)
        n += len(y)
        ix = np.unique(
            np.r_[
                np.flatnonzero(y),
                np.linspace(0, len(y) - 1, 20, dtype=int),
                src.v12.nlargest(6).index.to_numpy(),
            ]
        )
        batch = matrix(day, r[ix], read(R / "evaluation.json")["median"])
        pred = tree_score(arrays, batch)
        target = src.v12.to_numpy()[ix]
        np.testing.assert_allclose(pred, target, atol=1e-12, rtol=0)
        for j, i in enumerate(ix):
            if y[i] or j == 0:
                replay.append(
                    dict(
                        bucket=int(r[i, 0]),
                        host=int(r[i, 1]),
                        positive=bool(y[i]),
                        v11=float(src.v11.iloc[i]),
                        v12=float(target[j]),
                        x=batch[j].tolist(),
                    )
                )
        counts["checked"] = counts.get("checked", 0) + len(ix)
        positive.update(map(tuple, r[y, :2].tolist()))
        src["seen"] = np.isin(r[:, 1], known)
        db.register("pred", src)
        for name, rule in lock["cuts"].items():
            col = ["v11", "expanded", "v12"][rule["index"]]
            t = rule["cut"]
            report = results.setdefault(
                name,
                dict(all=[0] * 4, seen=[0] * 4, new=[0] * 4, hits=0, reviewed=0, matched=set()),
            )
            grouped = db.execute(
                f"""SELECT seen,label, {col} >= ? AS hit, count(*)
                       FROM pred GROUP BY 1,2,3""",
                [t],
            ).fetchall()
            for seen, lbl, hit, num in grouped:
                pos = {(True, True): 0, (False, True): 1, (False, False): 2, (True, False): 3}[
                    lbl, hit
                ]
                for group in ["all", "seen" if seen else "new"]:
                    report[group][pos] += num
            picked = db.execute(
                f"SELECT label FROM pred WHERE {col}>=? ORDER BY {col} DESC,bucket,host LIMIT 14",
                [t],
            ).fetchall()
            report["hits"] += sum(int(v[0]) for v in picked)
            report["reviewed"] += len(picked)
            report["matched"].update(
                db.execute(
                    f"SELECT bucket,host FROM pred WHERE label AND {col}>=?", [t]
                ).fetchall()
            )
        db.unregister("pred")
        del src, r, y
    db.close()
    assert positive == {(b, h) for h, _, _, _, bs in series for b in bs}
    expected = read(D / "metrics.json")
    assert series == sorted(
        (s["host"], s["first"], s["last"], s["events"], tuple(s["buckets"]))
        for s in expected["timeline"]
    )
    for name, row in results.items():
        for group in ("all", "new", "seen"):
            assert row[group] == [
                expected[group][name][field] for field in ("tp", "fp", "tn", "fn")
            ]
        for field in ("hits", "reviewed"):
            assert row[field] == expected["all"][name][field]
        delays = []
        for host, start, _, _, bs in series:
            ends = [(b + 1) * 300 for b in bs if (b, host) in row["matched"]]
            if ends:
                delays.append(min(ends) - start)
        assert len(delays) == expected["sessions"][name]["found"]
        if delays:
            assert np.median(delays) == expected["sessions"][name]["median_seconds"]
    counts.update(
        windows=n,
        positives=len(positive),
        days=18,
        policies=len(results),
        model=lock["train"]["model"],
    )
    save(D / "audit.json", counts)
    save(D / "replay.json", replay)
    print(counts)


if __name__ == "__main__":
    check()
    from experiments.evaluate_v12 import publish

    publish()
