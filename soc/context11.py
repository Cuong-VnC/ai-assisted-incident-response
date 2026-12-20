"""Frame construction shared by training, verification and offline scoring."""

import numpy as np

CONTEXT = (
    "remote success logins network ntlm tgs changed new_user_src new_user_dst new_src_dst "
    "all_new new_success rare_source young_source young_target host_fanout user_fanout "
    "prior_host prior_user prior_pair dest_popularity unfamiliar unusual_login "
    "new_target_success no_local min_src min_dest recent_remote recent_new cold_user"
).split()
BINS = [15, 16, 17, 18, 19, 20, 25, 26, 27, 28]
RATIOS = [1, 3, 4, 7, 8, 9, 10, 11, 21, 22, 23, 24]
NAMES = CONTEXT + [CONTEXT[j] + "_ratio" for j in RATIOS]


def transform(raw):
    x = raw.astype(np.float32, copy=True)
    # Coarse history bins reduce the risk of indirectly memorizing individual machines.
    x[:, BINS] = np.floor(np.log2(1 + np.minimum(x[:, BINS], 255)))
    rates = x[:, RATIOS] / np.maximum(1, x[:, 0:1])
    return np.column_stack((x, rates))


def index_keys(rows):
    return rows[:, 0].astype(np.int64) * 100000 + rows[:, 1]


def align(r, hist):
    # Source files need not place hosts in the same order within a bucket.
    dst = np.zeros((len(r), len(CONTEXT)), np.uint32)
    if len(hist):
        keys = index_keys(hist)
        order = np.argsort(keys)
        sorted_keys = keys[order]
        if (np.diff(sorted_keys) == 0).any():
            raise ValueError("duplicate history")
        target = index_keys(r)
        pos = np.minimum(np.searchsorted(sorted_keys, target), len(order) - 1)
        hits = sorted_keys[pos] == target
        dst[hits] = hist[order[pos[hits]], 2:]
        if np.any(dst[:, 0] > r[:, 2]):
            raise ValueError("remote count exceeds all events")
    return dst


def threshold(y, s, cap=0.001):
    y = np.asarray(y, bool)
    if not y.any() or y.all() or not np.isfinite(s).all():
        raise ValueError("unusable validation")
    n = int(y.sum())
    bg = len(y) - n
    # At most budget + positive_count rows can be above an admissible cut.
    limit = int(cap * bg)
    top = min(len(y), limit + n + 1)
    pos = np.argpartition(s, len(s) - top)[-top:]
    pos = pos[np.argsort(-s[pos])]
    scores = s[pos]
    tp = y[pos].cumsum()
    eligible = np.flatnonzero(np.r_[scores[1:] != scores[:-1], top == len(y)])
    opts = [dict(t=float(np.nextafter(float(scores[0]), np.inf)), tp=0, fp=0, f1=0.0)]
    for j in eligible:
        k = int(tp[j])
        fp = int(j + 1 - k)
        if fp <= limit:
            opts.append(dict(t=float(scores[j]), tp=k, fp=fp, f1=2 * k / (int(j) + 1 + n)))
    if not any(r["tp"] for r in opts):
        return dict(main=opts[-1], recall=opts[-1])
    return {
        "main": max(opts, key=lambda z: (z["f1"], -z["fp"], z["t"])),
        "recall": max(opts, key=lambda z: (z["tp"], -z["fp"], z["t"])),
    }


def tree_score(trees, x):
    """Numerical export of Extra Trees, no pickle or code evaluation."""
    x = np.asarray(x, np.float32)
    scores = np.zeros(len(x))
    for tree in trees:
        node = np.zeros(len(x), np.int32)
        for _ in range(17):
            a = tree[node]
            active = a[:, 0] >= 0
            if not active.any():
                break
            f = a[active, 2].astype(int)
            left = x[active, f] <= a[active, 3]
            node[active] = np.where(left, a[active, 0], a[active, 1])
        if (tree[node, 0] >= 0).any():
            raise ValueError("bad model depth")
        scores += tree[node, 4]
    return scores / len(trees)
