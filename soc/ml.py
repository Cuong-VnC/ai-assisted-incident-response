"""Isolation Forest on aggregated authentication counts, without IDs or labels."""

import numpy as np
from sklearn.ensemble import IsolationForest

FEATURES = [
    "Sự kiện",
    "Thành công",
    "Thất bại",
    "Chưa rõ",
    "Tỷ lệ lỗi",
    "Thiếu tỷ lệ",
    "Máy đích",
    "Tài khoản",
    "Kiểu đăng nhập",
    "Đích có lỗi",
    "Cao nhất một đích",
]
METHODS = ("rules", "ml", "hybrid")


def features(rows, median=None):
    x = rows[:, 2:10].astype("float32")
    total, ok, fail = x[:, :3].T
    missing = ok + fail == 0
    ratio = fail / np.maximum(ok + fail, 1)
    if median is None:
        if missing.all():
            raise ValueError("No usable success/failure values")
        median = float(np.median(ratio[~missing]))
    ratio[missing] = median
    return np.column_stack((total, ok, fail, total - ok - fail, ratio, missing, x[:, 3:])), median


def fit(rows):
    x, median = features(rows)
    model = IsolationForest(
        n_estimators=100,
        max_samples=min(256, len(x)),
        contamination="auto",
        random_state=42,
        n_jobs=1,
    )
    return model.fit(x), median, np.percentile(x, [50, 95], axis=0).tolist()


def rule(r):
    return (r[:, 4] >= 10) & (r[:, 8] >= 3)


def metrics(y, p):
    y = np.asarray(y, dtype=bool)
    p = np.asarray(p, dtype=bool)
    if y.shape != p.shape:
        raise ValueError("Mismatched windows")
    tp = int((p & y).sum())
    fp = int(p.sum()) - tp
    fn = int(y.sum()) - tp
    tn = len(y) - tp - fp - fn

    def div(a, b):
        return a / b if b else None

    return dict(
        n=len(y),
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=div(tp, tp + fp),
        recall=div(tp, tp + fn),
        f1=div(2 * tp, 2 * tp + fp + fn),
        fpr=div(fp, fp + tn),
    )


def select(y, scores):
    if not y.any() or y.all():
        raise ValueError("Validation requires both labels")
    candidates = []
    for q in [0.99, 0.995, 0.999]:
        threshold = float(np.quantile(scores[~y], q))
        candidates.append(dict(q=q, threshold=threshold, **metrics(y, scores >= threshold)))
    valid = [r for r in candidates if r["fpr"] <= 0.005]
    if not valid:
        raise ValueError("No budget-compliant threshold")
    return max(valid, key=lambda r: (r["recall"], -r["fpr"], r["threshold"])), candidates
