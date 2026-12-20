"""Reproducible LANL training, validation and held-out evaluation."""

import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import sklearn

from soc.ml import FEATURES, METHODS, features, fit, metrics, rule, select

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local/windows"
SCORES = ROOT / "local/predictions"
DEST = ROOT / "results"
N = 100_000
EDGE = (8 * 288, 12 * 288)
proc = psutil.Process()
peak = 0


def mem():
    global peak
    info = proc.memory_info()
    peak = max(peak, getattr(info, "peak_wset", info.rss))


def save(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load(day, gaps, summary):
    rows = np.fromfile(OUT / f"day{day:02d}.bin", dtype="<u4").reshape(-1, 12)
    b, h = rows[:, :2].T
    assert np.all(b // 288 == day - 1) and np.all(rows[:, 2] >= rows[:, 3] + rows[:, 4])
    mask = np.ones(len(b), bool)
    for cut in EDGE:
        mask &= (b < cut - 3) | (b >= cut + 3)
    first = (day - 1) * 288
    cross = gaps[(gaps[:, 1] < first + 288) & (gaps[:, 2] >= first)]
    if len(cross):
        # Unique machine index per day keeps memory bounded.
        ids, idx = np.unique(h, return_inverse=True)
        banned = np.zeros((len(ids), 288), dtype=bool)
        for host, start, end in cross:
            j = np.searchsorted(ids, host)
            if j < len(ids) and ids[j] == host:
                banned[j, max(int(start) - first, 0) : int(end) - first + 1] = True
        mask &= ~banned[idx, b - first]
    unknown = (rows[:, 11] > 0) & (rows[:, 10] == 0)
    mask &= ~unknown
    if day <= 8:
        for buck, host in rows[rows[:, 10] > 0, :2]:
            mask &= (h != host) | (np.abs(b.astype("int64") - buck) > 3)
    summary.append(
        dict(
            day=day,
            windows=len(rows),
            events=int(rows[:, 2].sum()),
            known=int((rows[:, 10] > 0).sum()),
            unknown=int(unknown.sum()),
            used=int(mask.sum()),
            positive=int((rows[mask, 10] > 0).sum()),
        )
    )
    mem()
    return rows[mask]


def predict_chunk(rows, model, median):
    # Repeated feature vectors receive exactly the same score.
    packed = np.ascontiguousarray(rows[:, 2:10]).view("V32").ravel()
    _, index, inv = np.unique(packed, return_index=True, return_inverse=True)
    x, _ = features(rows[index], median)
    return -model.score_samples(x)[inv]


def evaluate(days, model, median, gaps, summary):
    stored = []
    for day in days:
        r = load(day, gaps, summary)
        score = np.concatenate(
            [predict_chunk(r[i : i + 120000], model, median) for i in range(0, len(r), 120000)]
        )
        y = r[:, 10] > 0
        a = rule(r)
        frame = pd.DataFrame(
            r[:, :10],
            columns=[
                "bucket",
                "host",
                "total",
                "success",
                "fail",
                "dest",
                "users",
                "types",
                "failed_dest",
                "peak",
            ],
        )
        frame["label"] = y
        frame["rule"] = a
        frame["score"] = score
        frame.to_parquet(SCORES / f"{day:02d}.parquet", compression="zstd", index=False)
        stored.append((y, a, score))
        print("day", day, len(y), "positive", int(y.sum()), flush=True)
        mem()
    return tuple(np.concatenate(ar) for ar in zip(*stored))


def evaluate_test(model, median, threshold, train_hosts, gaps, summary):
    y, a, s = evaluate(range(13, 31), model, median, gaps, summary)
    if not y.any() or y.all():
        raise ValueError("Missing test class")
    b = s >= threshold
    pred = (a, b, a | b)
    result = {k: metrics(y, p) for k, p in zip(METHODS, pred)}
    extra = dict(
        gained=int((~a & b & y).sum()),
        load=int((~a & b & ~y).sum()),
        both=int((a & b).sum()),
        only_rules=int((a & ~b & y).sum()),
    )
    samples = {k: [] for k in ("added", "missed", "background", "rule_only", "both")}
    daily = []
    groups = []
    pos = 0
    for day in range(13, 31):
        df = pd.read_parquet(SCORES / f"{day:02d}.parquet")
        r = df.iloc[:, :10].to_numpy(dtype=np.uint32)
        groups.append(np.isin(r[:, 1], train_hosts))
        cut = slice(pos, pos + len(df))
        pos += len(df)
        truth = y[cut]
        ra = a[cut]
        mb = b[cut]
        daily.append(
            {
                "day": day,
                "hosts": int(df.host.nunique()),
                **{k: metrics(truth, p[cut]) for k, p in zip(METHODS, pred)},
            }
        )
        masks = (
            truth & mb & ~ra,
            truth & ~(ra | mb),
            ~truth & (ra | mb),
            truth & ra & ~mb,
            truth & ra & mb,
        )
        for key, mask in zip(samples, masks):
            candidates = np.flatnonzero(mask)
            if not len(candidates):
                continue
            for i in candidates[:2]:
                x, _ = features(r[i : i + 1], median)
                samples[key].append(
                    dict(
                        day=day,
                        window=int(r[i, 0] % 288) + 1,
                        host=int(r[i, 1]),
                        score=float(s[cut][i]),
                        rule=bool(ra[i]),
                        ml=bool(mb[i]),
                        label=bool(truth[i]),
                        values=x[0].tolist(),
                    )
                )
        mem()
    seen = np.concatenate(groups)
    breakdown = {
        k: {m: metrics(y[part], p[part]) for m, p in zip(METHODS, pred)}
        for k, part in [("seen", seen), ("new", ~seen)]
    }
    return dict(metrics=result, extra=extra, daily=daily, by_host=breakdown, samples=samples)


def run():
    start = time.perf_counter()
    prep = json.loads((OUT / "complete.json").read_text())
    SCORES.mkdir(parents=True, exist_ok=True)
    DEST.mkdir(exist_ok=True)
    matches = np.loadtxt(OUT / "matches.csv", delimiter=",", dtype=int, ndmin=2)
    gaps = np.loadtxt(OUT / "gaps.csv", delimiter=",", dtype=int, ndmin=2)
    if len(gaps):
        gaps[:, 1:] = (gaps[:, 1:] - 1) // 300
    else:
        gaps = np.empty((0, 3), int)
    summary = []
    rng = np.random.default_rng(42)
    hosts = set()
    sample = np.empty((0, 12), np.uint32)
    weights = np.array([])
    for day in range(1, 9):
        batch = load(day, gaps, summary)
        assert not batch[:, 10].any()
        hosts.update(np.unique(batch[:, 1]).tolist())
        keys = np.concatenate((weights, rng.random(len(batch))))
        idx = np.argpartition(keys, min(len(keys) - 1, N - 1))[:N]
        weights = keys[idx]
        sample = np.vstack((sample, batch))[idx]
        print("train pool", day, len(batch), flush=True)
    del batch
    train_start = time.perf_counter()
    model, median, reference = fit(sample)
    fit_seconds = time.perf_counter() - train_start
    # Save only numerical tree data and a training sample for reproducibility.
    np.save(ROOT / "local/training_sample.npy", sample, allow_pickle=False)
    arrays = {
        f"tree_{i}": tree.tree_.__getstate__()["nodes"] for i, tree in enumerate(model.estimators_)
    }
    model_path = ROOT / "local/isolation_forest.npz"
    np.savez_compressed(model_path, **arrays)
    y, a, s = evaluate(range(9, 13), model, median, gaps, summary)
    selected, choices = select(y, s)
    locked = dict(
        review_limit=max(1, int(a.sum() // 4)),
        train=len(sample),
        median=median,
        reference=reference,
        feature_names=FEATURES,
        threshold=selected["threshold"],
        validation=choices,
        seed=42,
        model_hash=digest(model_path),
        protocol_hash=digest(ROOT / "docs/protocol.md"),
        train_hash=digest(ROOT / "local/training_sample.npy"),
    )
    save(ROOT / "local/locked.json", locked)
    print("locked", selected, flush=True)
    del y, a, s
    test = evaluate_test(
        model,
        median,
        selected["threshold"],
        np.array(sorted(hosts), dtype=np.uint32),
        gaps,
        summary,
    )
    meta = dict(
        **locked,
        **test,
        days=summary,
        preprocessing=prep,
        matched=int((matches[:, 2] > 0).sum()),
        multiple=int((matches[:, 2] > 1).sum()),
        tags=len(matches),
        sessions=len(gaps),
        sklearn=sklearn.__version__,
        python=platform.python_version(),
        seconds=round(time.perf_counter() - start, 2),
        fit_seconds=round(fit_seconds, 3),
        peak_mib=round(peak / 2**20, 1),
    )
    (DEST / "isolation_forest.npz").write_bytes(model_path.read_bytes())
    save(DEST / "evaluation.json", meta)
    print(test["metrics"])


if __name__ == "__main__":
    run()
