"""Prospective signals and evaluation on attributed five-minute windows."""

from collections import defaultdict

import numpy as np

EXTRA = (
    "network_ok ntlm_login kerb unknown fail domain interactive tgt "
    "guest guest_login guest_rare guest_new_dst guest_switch guest_familiar_dst "
    "elsewhere switched same_hour new_for_active little_history unusual_peer "
    "foreign_login guest_net_ok guest_ntlm guest_fail novel_link_login paired "
    "share_guest share_absent share_login share_user max_affinity age"
).split()
RATES = [0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
NEW = EXTRA + [EXTRA[i] + "_fraction" for i in RATES]


def extend(old, extra):
    if len(extra) != len(old) or extra.shape[1] != len(EXTRA):
        raise ValueError("misaligned relations")
    n = old[:, 11:12]
    return np.column_stack(
        [old, extra.astype(np.float32), extra[:, RATES].astype(np.float32) / np.maximum(n, 1)]
    )


def boundary(background, rate):
    # Strictly above the first excluded point. Never split ties.
    scores = np.asarray(background, dtype=np.float64)
    if not 0 < rate < 1 or not len(scores) or not np.isfinite(scores).all():
        raise ValueError("invalid reference")
    k = int(len(scores) * rate)
    ix = len(scores) - k - 1
    cut = float(np.nextafter(np.partition(scores, ix)[ix], np.inf))
    return {"cut": cut, "n": len(scores), "fp": int(np.count_nonzero(scores >= cut)), "budget": k}


def build_sessions(tags):
    """Input rows are (time, user, source, destination), with exact matches only."""
    groups = defaultdict(list)
    for sec, user, host, dest in sorted(set(tags)):
        groups[(user, host)].append(sec)
    out = []
    for (_, host), times in groups.items():
        prev = None
        for sec in times:
            if prev is None or sec - prev >= 900:
                session = {"host": host, "first": sec, "buckets": [], "events": 0}
                out.append(session)
            b = (sec - 1) // 300
            if not session["buckets"] or b != session["buckets"][-1]:
                session["buckets"].append(b)
            session.update(last=sec, events=session["events"] + 1)
            prev = sec
    return sorted(out, key=lambda s: (s["first"], s["host"]))


def summarize(sessions, found):
    delays = []
    for row in sessions:
        hit = next((b for b in row["buckets"] if (b, row["host"]) in found), None)
        if hit is not None:
            delays.append(300 * (hit + 1) - row["first"])
    return dict(
        n=len(sessions),
        found=len(delays),
        missed=len(sessions) - len(delays),
        recall=len(delays) / len(sessions) if sessions else None,
        median_seconds=float(np.median(delays)) if delays else None,
        p90_seconds=float(np.percentile(delays, 90)) if delays else None,
    )
