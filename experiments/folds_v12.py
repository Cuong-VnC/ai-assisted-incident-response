"""Exclude one entire source at a time from fitting and threshold selection."""

import time

import numpy as np

from experiments.train_v12 import (
    BASIC,
    RATE,
    D,
    R,
    V,
    calibrate,
    digest,
    fit,
    fit_pair,
    infer,
    read,
    sample,
    save,
    sessions,
)
from soc.context12 import boundary, summarize
from soc.ml import metrics


def train_fold(host, x, h, y, old, known, base):
    take = h != host
    orig = take & old
    assert host not in h[take]
    pair = [[fit(x[orig], y[orig], h[orig], BASIC, 11)], fit_pair(x[take], y[take], h[take])]
    val = calibrate(pair, known, base, host)
    info = {}
    for j, mask in enumerate((orig, take)):
        info[("v11", "v12")[j]] = dict(
            **boundary(val[:, j], RATE),
            train=int(mask.sum()),
            positive=int(y[mask].sum()),
            excluded=int((~take & (old if j == 0 else True)).sum()),
        )
    return pair, info


def run():
    start = time.monotonic()
    base = read(R / "evaluation.json")
    rows, x, y, old, known = sample(base, read(V / "evaluation.json"))
    h = rows[:, 1]
    series, hosts = sessions()
    fitted = {}
    locks = {}
    for host in hosts:
        fitted[host], locks[host] = train_fold(host, x, h, y, old, known, base)
        print("Excluded", host, locks[host], flush=True)
        save(D / f"fold{host}.json", locks[host])
    save(D / "held-lock.json", locks)
    while not (D / "main.json").exists():
        if time.monotonic() - start > 3600:
            raise TimeoutError("Run train_v12.py first")
        time.sleep(3)
    assert read(D / "main.json")["locked"] == digest(D / "locked.json")
    with np.load(D / "held.npz", allow_pickle=False) as archive:
        keys, z, truth = archive["keys"], archive["z"], archive["truth"]
    report = {}
    for host in hosts:
        pick = keys[:, 1] == host
        group = [g for g in series if g["host"] == host]
        report[host] = {}
        for name, m in zip(("v11", "v12"), fitted[host], strict=True):
            policy = locks[host][name]
            mask = infer(m, z[pick]) >= policy["cut"] if pick.any() else np.zeros(0, bool)
            found = set(map(tuple, keys[pick][mask].tolist()))
            report[host][name] = dict(
                **metrics(truth[pick], mask), sessions=summarize(group, found), policy=policy
            )
    save(
        D / "folds.json",
        dict(
            hosts=report,
            lock=digest(D / "held-lock.json"),
            main=digest(D / "locked.json"),
            seconds=round(time.monotonic() - start, 2),
        ),
    )
    print("Folds complete", flush=True)


if __name__ == "__main__":
    run()
