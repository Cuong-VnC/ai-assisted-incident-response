"""Train and score the predeclared v1.2 comparison. No changes to v1.1 artifacts."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
import csv
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier

from experiments import train
from experiments.train import OUT, ROOT, SCORES, digest, mem, save
from experiments.train_v11 import D as PREVIOUS
from experiments.train_v11 import R, V, design, hist, labeled_train
from soc.context11 import index_keys, tree_score
from soc.context12 import NEW, boundary, build_sessions, extend

D = ROOT / "local/v12"
F = D / "features"
DEST = R / "v12"
RATE = 96 / 3742771
SEED = 120
# Full old vector. Second branch restricts itself to event/scaled account signals.
BASIC = np.arange(53)
FULL = np.arange(53 + len(NEW))
BEHAVIOR = np.r_[11:26, 32:36, 40:79, 82:84, 85 : len(FULL)]


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def sessions():
    lab = list(csv.reader((OUT / "labels.csv").read_text().splitlines()))
    match = np.loadtxt(OUT / "matches.csv", dtype=int, delimiter=",")
    tagged = []
    for (sec, user, src, dst), (s, h, n) in zip(lab, match, strict=True):
        assert int(sec) == s and int(src[1:]) == h
        if n:
            tagged.append((int(sec), user, int(src[1:]), dst))
    groups = build_sessions(tagged)
    assert not any(
        x["first"] <= cut < x["last"] for cut in (9 * 86400, 12 * 86400) for x in groups
    )
    testing = [g for g in groups if g["first"] > 12 * 86400]
    return testing, sorted({g["host"] for g in groups if g["last"] <= 12 * 86400})


def matrix(day, rows, median):
    old = hist(day)
    new = np.fromfile(F / f"hist{day:02}.bin", dtype="<u4").reshape(-1, 34)
    assert np.array_equal(old[:, :2], new[:, :2])
    keys = index_keys(old)
    order = np.argsort(keys)
    keys = keys[order]
    if (np.diff(keys) <= 0).any():
        raise ValueError("duplicate key")
    target = index_keys(rows)
    idx = np.minimum(np.searchsorted(keys, target), len(keys) - 1)
    take = keys[idx] == target
    src = order[idx[take]]
    ctx = np.zeros((len(rows), 30), np.uint32)
    ctx[take] = old[src, 2:]
    assert (ctx[:, 0] <= rows[:, 2]).all()
    extra = np.zeros((len(rows), 32), np.uint32)
    extra[take] = new[src, 2:]
    return extend(design(rows, ctx, median), extra)


def raw(day):
    df = pd.read_parquet(SCORES / f"{day:02}.parquet")
    return df.iloc[:, :10].to_numpy(dtype=np.uint32), df.label.to_numpy(bool)


def sample(base, previous):
    assert digest(ROOT / "local/training_sample.npy") == base["train_hash"]
    orig = np.load(ROOT / "local/training_sample.npy", allow_pickle=False)[:, :10]
    gaps = np.loadtxt(OUT / "gaps.csv", delimiter=",", dtype=int, ndmin=2)
    gaps[:, 1:] = (gaps[:, 1:] - 1) // 300
    known = set()
    rng = np.random.default_rng(SEED)
    chunks = []
    for day in range(1, 10):
        bg = orig[orig[:, 0] // 288 == day - 1]
        if day <= 8:
            pos, machines = labeled_train(day, gaps)
            known.update(machines.tolist())
            pos = pos[:, :10]
            pool = train.load(day, gaps, [])[:, :10]
        else:
            r, y = raw(day)
            take = np.isin(r[:, 1], sorted(known)) & (r[:, 0] < 9 * 288 - 3)
            pos = r[take & y]
            pool = r[take & ~y]
        pool = pool[~np.isin(index_keys(pool), index_keys(bg))]
        near = index_keys(pos)[:, None] + np.arange(-3, 4) * 100000
        pool = pool[~np.isin(index_keys(pool), near.ravel())]
        candidate = np.isin(index_keys(pool), index_keys(hist(day)))
        hard = rng.choice(np.flatnonzero(candidate), min(candidate.sum(), 6000), replace=False)
        pick = np.ones(len(pool), bool)
        pick[hard] = False
        more = rng.choice(np.flatnonzero(pick), min(pick.sum(), 16000), replace=False)
        rows = np.vstack((bg, pos, pool[hard], pool[more]))
        x = matrix(day, rows, base["median"])
        y = np.zeros(len(rows), bool)
        y[len(bg) : len(bg) + len(pos)] = True
        old = (np.arange(len(y)) < len(bg) + len(pos)) & (day <= 8)
        chunks.append((rows, x, y, old))
        mem()
        print("Sample", day, len(rows), len(pos), flush=True)
    rows, x, y, old = [np.concatenate(p) for p in zip(*chunks)]
    assert len(np.unique(index_keys(rows))) == len(rows)
    assert (
        hashlib.sha256(index_keys(rows[old]).tobytes()).hexdigest()
        == previous["train"]["training_keys"]
    )
    assert y[old].sum() == 41 and (~y[old]).sum() == 100000
    return rows, x, y, old, np.array(sorted(known))


def fit(x, y, h, cols, version):
    w = None
    if version == 12:
        _, idx, n = np.unique(h[y], return_inverse=True, return_counts=True)
        wt = 1 / np.sqrt(n[idx])
        w = np.ones(len(y))
        w[y] = wt * (~y).sum() / wt.sum()
    model = ExtraTreesClassifier(
        n_estimators=128,
        max_depth=16,
        min_samples_leaf=2,
        n_jobs=2,
        class_weight="balanced" if version == 11 else None,
        random_state=42 if version == 11 else SEED + len(cols),
    )
    model.fit(np.asfortranarray(x[:, cols]), y, sample_weight=w)
    model.n_jobs = 1
    return (model, cols)


def fit_pair(x, y, h):
    return [fit(x, y, h, c, 12) for c in (FULL, BEHAVIOR)]


def infer(models, x):
    # Same rounding for sklearn and the portable numeric tree export.
    out = np.zeros(len(x))
    for model, cols in models:
        out += model.predict_proba(np.ascontiguousarray(x[:, cols]))[:, 1]
    return np.round(out / len(models), 12)


def pack(models, x):
    trees = []
    for model, cols in models:
        for tree in model.estimators_:
            t = tree.tree_
            prob = t.value[:, 0, 1] / t.value[:, 0, :].sum(axis=1)
            feature = np.where(t.feature < 0, -2, cols[np.maximum(t.feature, 0)])
            trees.append(
                np.column_stack((t.children_left, t.children_right, feature, t.threshold, prob))
            )
    np.savez_compressed(D / "model.npz", **{f"t{i}": v for i, v in enumerate(trees)})
    np.testing.assert_allclose(tree_score(trees, x), infer(models, x), atol=1e-12, rtol=0)


def unique(x):
    data = np.ascontiguousarray(x)
    _, i, inv = np.unique(
        data.view("V" + str(x.shape[1] * x.itemsize)).ravel(),
        return_index=True,
        return_inverse=True,
    )
    return data[i], inv


def old_scores(day, r, y):
    df = pd.read_parquet(
        PREVIOUS / f"scores{day:02}.parquet", columns=["bucket", "host", "label", "v11"]
    )
    assert np.array_equal(df[["bucket", "host"]].to_numpy(), r[:, :2])
    assert np.array_equal(df["label"], y)
    return df.v11.to_numpy()


def calibrate(models, known, base, held=None):
    parts = []
    for day in range(10, 13):
        r, y = raw(day)
        use = (~y) & (r[:, 0] >= 9 * 288 + 144) & np.isin(r[:, 1], known)
        if held is not None:
            use &= r[:, 1] != held
        old = old_scores(day, r, y)[use] if held is None else None
        r = r[use]
        for j in range(0, len(r), 250000):
            x = matrix(day, r[j : j + 250000], base["median"])
            for i in range(0, len(x), 125000):
                z, inv = unique(x[i : i + 125000])
                block = [infer(m, z)[inv] for m in models]
                if old is not None:
                    block.insert(0, old[j + i : j + i + 125000])
                parts.append(np.column_stack(block))
            del x
        mem()
        print("Calibrated day", day, "held", held, flush=True)
    return np.vstack(parts)


def run():
    start = time.monotonic()
    D.mkdir(exist_ok=True, parents=True)
    base = read(R / "evaluation.json")
    prev = read(V / "evaluation.json")
    assert read(F / "complete.json")["source"] == prev["history"]["source"]
    assert digest(V / "model.npz") == prev["train"]["model"]
    sess, hosts = sessions()
    rows, x, y, old, known = sample(base, prev)
    np.save(D / "known.npy", known)
    h = rows[:, 1]
    models = [[fit(x, y, h, BASIC, 11)], fit_pair(x, y, h)]
    pack(models[1], x[np.r_[np.flatnonzero(y), np.arange(1000)]])
    info = dict(
        background=int((~y).sum()),
        positive=int(y.sum()),
        names=prev["train"]["names"] + NEW,
        hosts={str(i): int((h[y] == i).sum()) for i in np.unique(h[y])},
        old_positive=int(y[old].sum()),
        old_background=int((~y[old]).sum()),
        key_hash=hashlib.sha256(index_keys(rows).tobytes()).hexdigest(),
        model=digest(D / "model.npz"),
        seconds=round(time.monotonic() - start, 2),
    )
    print("Fitted", info["hosts"], info["seconds"], flush=True)
    ref = calibrate(models, known, base)
    cuts = {
        name: dict(index=i, **boundary(ref[:, i], rate))
        for name, i, rate in [
            ("same", 0, RATE),
            ("expanded", 1, RATE),
            ("v12", 2, RATE),
            ("wide", 2, 0.0001),
            ("recall", 2, 0.001),
        ]
    }
    t = prev["cuts"]["v11"]["main"]["t"]
    cuts["v11"] = dict(index=0, cut=t, n=len(ref), fp=int((ref[:, 0] >= t).sum()))
    del ref
    lock = dict(
        train=info,
        cuts=cuts,
        protocol=digest(ROOT / "docs/protocol-v12.md"),
        baseline=digest(V / "evaluation.json"),
        source=read(F / "complete.json"),
        known=digest(D / "known.npy"),
    )
    save(D / "locked.json", lock)
    print("Locked", cuts, flush=True)
    # Persist held-out host inputs for independent refits without rescanning full matrices.
    host_rows = []
    for day in range(13, 31):
        r, truth = raw(day)
        scores = np.empty((len(r), 3))
        scores[:, 0] = old_scores(day, r, truth)
        pick = np.isin(r[:, 1], hosts)
        for j in range(0, len(r), 400000):
            # Avoid a large dense 109-column matrix on smaller laptops.
            batch = r[j : j + 400000]
            z = matrix(day, batch, base["median"])
            idx = pick[j : j + len(z)]
            host_rows.append((batch[idx, :2], truth[j : j + len(z)][idx], z[idx]))
            for i in range(0, len(z), 100000):
                a, inv = unique(z[i : i + 100000])
                for k, m in enumerate(models, 1):
                    scores[j + i : j + i + len(inv), k] = infer(m, a)[inv]
            del z
        df = pd.DataFrame(
            dict(
                bucket=r[:, 0],
                host=r[:, 1],
                label=truth,
                v11=scores[:, 0],
                expanded=scores[:, 1],
                v12=scores[:, 2],
            )
        )
        assert np.isfinite(scores).all()
        df.to_parquet(D / f"scores{day:02}.parquet", index=False, compression="zstd")
        mem()
        print("Scored", day, len(r), round(time.monotonic() - start, 1), flush=True)
    keys, truth, z = [np.concatenate(p) for p in zip(*host_rows)]
    np.savez_compressed(D / "held.npz", keys=keys, truth=truth, z=z)
    save(
        D / "main.json",
        dict(
            seconds=round(time.monotonic() - start, 2),
            peak_mib=round(train.peak / 2**20, 1),
            locked=digest(D / "locked.json"),
        ),
    )
    print("Main complete", flush=True)


if __name__ == "__main__":
    run()
