"""Train with account and host history using the original data split."""

import os

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, IsolationForest

from experiments import train
from experiments.train import OUT, ROOT, SCORES, digest, mem, save
from soc.context11 import NAMES, align, index_keys, threshold, transform, tree_score
from soc.ml import FEATURES, features, metrics

R = ROOT / "results"
D = ROOT / "local/v11"
H = D / "features"
V = R / "v11"
METHODS = ["old", "if_context", "et_basic", "v11"]


def hist(day):
    return np.fromfile(H / f"hist{day:02}.bin", dtype="<u4").reshape(-1, 32)


def labeled_train(day, gaps):
    src = np.fromfile(OUT / f"day{day:02}.bin", dtype="<u4").reshape(-1, 12)
    pos = src[(src[:, 10] > 0) & (src[:, 0] < 8 * 288 - 3)]
    within = np.array(
        [
            not np.any((gaps[:, 0] == h) & (gaps[:, 1] <= b) & (gaps[:, 2] >= b))
            for b, h in pos[:, :2]
        ],
        bool,
    )
    return pos[within], np.unique(src[:, 1])


def design(rows, history, med):
    a = features(rows, med)[0]
    return np.column_stack((a, transform(history)))


def fit_all(baseline):
    bg = np.load(ROOT / "local/training_sample.npy", allow_pickle=False)
    assert digest(ROOT / "local/training_sample.npy") == baseline["train_hash"]
    gaps = np.loadtxt(OUT / "gaps.csv", delimiter=",", dtype=int, ndmin=2)
    gaps[:, 1:] = (gaps[:, 1:] - 1) // 300
    allrows = []
    allx = []
    seen = set()
    for day in range(1, 9):
        pos, hosts = labeled_train(day, gaps)
        seen.update(hosts.tolist())
        part = np.vstack([bg[bg[:, 0] // 288 == day - 1], pos])
        ctx = align(part, hist(day))
        allrows.append(part)
        allx.append(design(part, ctx, baseline["median"]))
    mat = np.vstack(allrows)
    x = np.vstack(allx)
    y = mat[:, 10] > 0
    assert len(np.unique(index_keys(mat))) == len(x) and not (mat[:, 0] >= 8 * 288 - 3).any()
    assert y.any() and (~y).sum() == len(bg)
    print("Training", len(x), int(y.sum()), flush=True)

    def forest():
        return ExtraTreesClassifier(
            n_estimators=128,
            max_depth=16,
            min_samples_leaf=2,
            class_weight="balanced",
            n_jobs=1,
            random_state=42,
        )

    models = [
        IsolationForest(n_estimators=100, max_samples=256, n_jobs=1, random_state=42).fit(x[~y]),
        forest().fit(x[:, :11], y),
        forest().fit(x, y),
    ]
    trees = []
    for estimator in models[-1].estimators_:
        t = estimator.tree_
        prob = t.value[:, 0, 1] / t.value[:, 0, :].sum(axis=1)
        trees.append(
            np.column_stack((t.children_left, t.children_right, t.feature, t.threshold, prob))
        )
    np.savez_compressed(D / "model.npz", **{f"t{i}": v for i, v in enumerate(trees)})
    check = x[np.r_[np.where(y)[0], np.arange(256)]]
    np.testing.assert_allclose(
        tree_score(trees, check), models[-1].predict_proba(check)[:, 1], atol=1e-12
    )
    return (
        models,
        dict(
            background=int((~y).sum()),
            positive=int(y.sum()),
            train_hosts=len(set(mat[y, 1])),
            names=FEATURES + NAMES,
            model=digest(D / "model.npz"),
            training_keys=__import__("hashlib").sha256(index_keys(mat).tobytes()).hexdigest(),
        ),
        np.asarray(sorted(seen)),
    )


def predict(models, x):
    # Identical feature vectors are scored once per chunk.
    part = np.ascontiguousarray(x)
    key = part.view("V" + str(part.shape[1] * 4)).ravel()
    _, idx, inv = np.unique(key, return_index=True, return_inverse=True)
    sub = part[idx]
    return np.column_stack(
        (
            -models[0].score_samples(sub),
            models[1].predict_proba(sub[:, :11])[:, 1],
            models[2].predict_proba(sub)[:, 1],
        )
    )[inv]


def day_inputs(day):
    df = pd.read_parquet(SCORES / f"{day:02}.parquet")
    r = df.iloc[:, :10].to_numpy(dtype=np.uint32)
    assert list(df.columns[:10]) == [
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
    ]
    return r, align(r, hist(day)), df.label.to_numpy(), df.score.to_numpy()


def process(day, models, baseline):
    r, ctx, y, old = day_inputs(day)
    assert (
        len(y) == baseline["days"][day - 1]["used"]
        and int(y.sum()) == baseline["days"][day - 1]["positive"]
    )
    s = np.empty((len(y), 4))
    s[:, 0] = old
    for i in range(0, len(r), 90000):
        j = i + 90000
        s[i:j, 1:] = predict(models, design(r[i:j], ctx[i:j], baseline["median"]))
        mem()
    table = pd.DataFrame(s, columns=METHODS)
    table["bucket"] = r[:, 0]
    table["host"] = r[:, 1]
    table["label"] = y
    table.to_parquet(D / f"scores{day:02}.parquet", compression="zstd", index=False)
    print("Completed day", day, "n =", len(y), flush=True)
    return r, ctx, y, s


def rank(y, sc, r, mask, k=14):
    ix = np.flatnonzero(mask)
    if len(ix) > k:
        lim = np.partition(sc[ix], len(ix) - k)[-k]
        ix = ix[sc[ix] >= lim]
    top = ix[np.lexsort((r[ix, 1], r[ix, 0], -sc[ix]))[:k]]
    return [len(top), int(y[top].sum())]


def total(daily, key, subset="all"):
    parts = [row[subset][key] for row in daily]
    fields = ("n", "tp", "fp", "tn", "fn") + (("reviewed", "hits") if subset == "all" else ())
    m = {k: sum(p[k] for p in parts) for k in fields}
    tp, fp, tn, fn = (m[k] for k in ("tp", "fp", "tn", "fn"))

    def ratio(a, b):
        return a / b if b else None

    m.update(
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        fpr=ratio(fp, fp + tn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )
    return m


def run():
    start = time.perf_counter()
    V.mkdir(parents=True, exist_ok=True)
    prep = json.loads((H / "complete.json").read_text())
    base = json.loads((R / "evaluation.json").read_text(encoding="utf8"))
    assert prep["source"] == base["preprocessing"]["sources"]["auth.txt.gz"]
    models, info, seen = fit_all(base)
    trained = time.perf_counter()
    val = []
    for day in range(9, 13):
        _, _, y, s = process(day, models, base)
        val.append((y, s))
    y = np.concatenate([a for a, b in val])
    s = np.vstack([b for a, b in val])
    cuts = {k: threshold(y, s[:, i]) for i, k in enumerate(METHODS)}
    policy = {
        "v10": (0, base["threshold"]),
        "old_cal": (0, cuts["old"]["main"]["t"]),
        "if_context": (1, cuts["if_context"]["main"]["t"]),
        "et_basic": (2, cuts["et_basic"]["main"]["t"]),
        "v11": (3, cuts["v11"]["main"]["t"]),
        "v11_recall": (3, cuts["v11"]["recall"]["t"]),
    }
    validation = {k: metrics(y, s[:, j] >= t) for k, (j, t) in policy.items()}
    lock = dict(
        train=info,
        cuts=cuts,
        policy=policy,
        validation=validation,
        protocol=digest(ROOT / "docs/protocol-v11.md"),
        v10=digest(R / "evaluation.json"),
    )
    save(D / "locked.json", lock)
    print("Frozen before testing", cuts, flush=True)
    del val, s, y, _
    daily = []
    examples = {k: [] for k in ["added", "lost", "missed", "background", "both"]}
    delta = dict(added=0, lost=0, missed=0, both=0, added_no_fail=0)
    for day in range(13, 31):
        r, ctx, y, s = process(day, models, base)
        known = np.isin(r[:, 1], seen)
        rec = dict(day=day, all={}, seen={}, new={})
        for k, (j, t) in policy.items():
            sc = s[:, j]
            mask = sc >= t
            for name, part in [("all", slice(None)), ("seen", known), ("new", ~known)]:
                result = metrics(y[part], mask[part])
                if name == "all":
                    result["reviewed"], result["hits"] = rank(y, sc, r, mask)
                rec[name][k] = result
        daily.append(rec)
        a = s[:, 0] >= policy["v10"][1]
        b = s[:, 3] >= policy["v11"][1]
        delta["added_no_fail"] += int((y & b & ~a & (r[:, 4] == 0)).sum())
        for key, mask in [
            ("added", y & b & ~a),
            ("lost", y & a & ~b),
            ("missed", y & ~(a | b)),
            ("both", y & a & b),
            ("background", ~y & b),
        ]:
            if key in delta:
                delta[key] += int(mask.sum())
            for i in np.flatnonzero(mask)[:2]:
                vec = design(r[i : i + 1], ctx[i : i + 1], base["median"])[0]
                examples[key].append(
                    dict(
                        day=day,
                        host=int(r[i, 1]),
                        bucket=int(r[i, 0]),
                        old=float(s[i, 0]),
                        score=float(s[i, 3]),
                        label=bool(y[i]),
                        x=vec.tolist(),
                    )
                )
        mem()
        del r, ctx, y, s
    result = {name: {k: total(daily, k, name) for k in policy} for name in ("all", "seen", "new")}
    for key, value in base["metrics"]["ml"].items():
        assert result["all"]["v10"][key] == value
    meta = dict(
        **lock,
        **result,
        days=daily,
        examples=examples,
        delta=delta,
        history=prep,
        seconds=round(time.perf_counter() - start, 2),
        build_fit=round(trained - start, 2),
        peak_mib=round(train.peak / 2**20, 1),
    )
    (V / "model.npz").write_bytes((D / "model.npz").read_bytes())
    save(V / "evaluation.json", meta)
    print(result["all"])


if __name__ == "__main__":
    run()
