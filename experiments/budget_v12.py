"""Retrospective ranking diagnostic, independent of production thresholds."""

import numpy as np
import pandas as pd

from experiments.train_v12 import DEST, D, digest, read, save, sessions
from soc.context12 import summarize


def run():
    known = np.load(D / "known.npy", allow_pickle=False)
    snapshot = read(DEST / "evaluation.json")
    assert digest(D / "known.npy") == snapshot["known"]
    frames = []
    for day in range(13, 31):
        frame = pd.read_parquet(D / f"scores{day:02}.parquet")
        frames.append(frame.loc[~frame.host.isin(known)])
    raw = pd.concat(frames, ignore_index=True)
    groups = [g for g in sessions()[0] if g["host"] not in known]
    assert len(raw) == snapshot["new"]["v12"]["n"]
    data = {}
    for name in ("v11", "v12"):
        ranked = raw.sort_values(
            [name, "bucket", "host"], ascending=[False, True, True], ignore_index=True
        )
        ranks = ranked.index[ranked.label].to_numpy() + 1
        data[name] = dict(ranks=ranks.tolist(), review={})
        for k in (260, 327, 1000, 4138, 6341):
            selected = ranked.head(k)
            found = set(
                map(tuple, selected.loc[selected.label, ["bucket", "host"]].to_numpy().tolist())
            )
            data[name]["review"][k] = dict(
                tp=len(found), fp=k - len(found), sessions=summarize(groups, found)["found"]
            )
    save(DEST / "budget.json", data)
    print(data)


if __name__ == "__main__":
    run()
