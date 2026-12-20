"""Pair version decisions and evaluate matched sessions without reading account identifiers into the UI."""

import shutil
from collections import defaultdict

import numpy as np
import pandas as pd

from experiments.train import digest, save
from experiments.train_v11 import rank, total
from experiments.train_v12 import DEST, PREVIOUS, D, V, read, sessions
from soc.context12 import summarize
from soc.ml import metrics


def evaluation():
    meta = read(D / "main.json")
    lock = read(D / "locked.json")
    assert meta["locked"] == digest(D / "locked.json")
    assert lock["baseline"] == digest(V / "evaluation.json")
    assert lock["known"] == digest(D / "known.npy")
    known = np.load(D / "known.npy", allow_pickle=False)
    groups, _ = sessions()
    keyset = {(b, s["host"]) for s in groups for b in s["buckets"]}
    prev = read(V / "evaluation.json")
    cuts = lock["cuts"]
    cuts["v11_recall"] = dict(
        index=0, cut=prev["cuts"]["v11"]["recall"]["t"], origin="v1.1 frozen"
    )
    found = defaultdict(set)
    per_day = []
    positives = {}
    for day in range(13, 31):
        df = pd.read_parquet(D / f"scores{day:02}.parquet")
        previous_day = pd.read_parquet(
            PREVIOUS / f"scores{day:02}.parquet", columns=["bucket", "host", "label", "v11"]
        )
        assert df[previous_day.columns].equals(previous_day)
        r = df[["bucket", "host"]].to_numpy()
        y = df.label.to_numpy()
        idx = np.flatnonzero(y)
        seen = np.isin(r[:, 1], known)
        rec = dict(day=day, all={}, new={}, seen={})
        scores = df[["v11", "expanded", "v12"]].to_numpy()
        for i in idx:
            key = tuple(map(int, r[i]))
            assert key not in positives
            positives[key] = scores[i].tolist()
        for name, c in cuts.items():
            sc = scores[:, c["index"]]
            mask = sc >= c["cut"]
            m = metrics(y, mask)
            m["reviewed"], m["hits"] = rank(y, sc, r, mask)
            rec["all"][name] = m
            for s, z in [("new", ~seen), ("seen", seen)]:
                rec[s][name] = metrics(y[z], mask[z])
            found[name].update(tuple(map(int, r[i])) for i in idx if mask[i])
        per_day.append(rec)
    assert keyset == set(positives)
    result = {part: {k: total(per_day, k, part) for k in cuts} for part in ("all", "seen", "new")}
    for part in result:
        assert result[part]["v11"] == prev[part]["v11"]
        assert result[part]["v11_recall"] == prev[part]["v11_recall"]
    by_host = {}
    for host in sorted({h for b, h in keyset}):
        hs = [s for s in groups if s["host"] == host]
        keys = {k for k in keyset if k[1] == host}
        by_host[host] = {
            "known": bool(host in known),
            "positive": len(keys),
            "counts": {name: len(keys & found[name]) for name in cuts},
            "sessions": {name: summarize(hs, found[name]) for name in cuts},
        }
    new_s = [s for s in groups if not by_host[s["host"]]["known"]]
    per_session = {k: summarize(groups, found[k]) for k in cuts}
    new_sessions = {k: summarize(new_s, found[k]) for k in cuts}
    sessions_out = []
    for i, s in enumerate(groups, 1):
        rec = dict(id=i, day=(s["first"] - 1) // 86400 + 1, **s)
        for name in ("v11", "v12"):
            hits = [b for b in s["buckets"] if (b, s["host"]) in found[name]]
            rec[name] = (hits[0] + 1) * 300 - s["first"] if hits else None
        sessions_out.append(rec)

    def delta(a, b, n):
        return dict(added=len(b - a), lost=len(a - b), both=len(a & b), missed=n - len(a | b))

    changes = delta(found["v11"], found["v12"], len(keyset))
    changes_s = delta(
        *[{s["id"] for s in sessions_out if s[k] is not None} for k in ("v11", "v12")], len(groups)
    )
    assert per_session["v12"]["found"] == changes_s["added"] + changes_s["both"]
    return dict(
        **lock,
        **result,
        main=meta,
        days=per_day,
        sessions=per_session,
        new_sessions=new_sessions,
        changes=changes,
        changes_sessions=changes_s,
        by_host=by_host,
        timeline=sessions_out,
    )


def publish():
    data = read(D / "metrics.json")
    assert data["main"]["locked"] == digest(D / "locked.json")
    audit = read(D / "audit.json")
    assert audit["model"] == data["train"]["model"]
    folds = read(D / "folds.json")
    assert folds["main"] == data["main"]["locked"]
    assert folds["lock"] == digest(D / "held-lock.json")
    data["folds"] = folds
    for host, by_version in folds["hosts"].items():
        if host in data["by_host"] and not data["by_host"][host]["known"]:
            assert by_version["v12"]["policy"]["excluded"] == 0
            assert by_version["v12"]["tp"] == data["by_host"][host]["counts"]["v12"]
    assert data["train"]["model"] == digest(D / "model.npz")
    DEST.mkdir(exist_ok=True)
    shutil.copyfile(D / "model.npz", DEST / "model.npz")
    for name in ("audit.json", "replay.json"):
        shutil.copyfile(D / name, DEST / name)
    save(DEST / "evaluation.json", data)


if __name__ == "__main__":
    data = evaluation()
    save(D / "metrics.json", data)
    print(data["all"], data["sessions"], data["changes"], data["changes_sessions"])
