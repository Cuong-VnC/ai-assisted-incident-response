import numpy as np
import pytest

from experiments.train import predict_chunk
from soc.ml import features, fit, metrics, rule, select


def sample(n=300):
    r = np.zeros((n, 12), np.uint32)
    r[:, 2] = np.arange(1, n + 1)
    r[:, 3] = r[:, 2]
    return r


def test_no_label_leakage():
    r = sample()
    x, m = features(r)
    r[:, [0, 1, 10, 11]] = 33
    np.testing.assert_array_equal(x, features(r, m)[0])


def test_missing():
    r = sample()
    r[0, 3] = 0
    x, m = features(r)
    assert x[0, 5] == 1 and x[0, 3] == 1 and m == 0


def test_metrics():
    assert metrics([1, 0, 1, 0], [1, 0, 0, 1]) == dict(
        n=4, tp=1, tn=1, fp=1, fn=1, recall=0.5, precision=0.5, f1=0.5, fpr=0.5
    )
    assert metrics([0], [0])["precision"] is None


def test_threshold():
    labels = np.arange(10001) == 10000
    best, candidates = select(labels, np.arange(len(labels)) * 0.001)
    assert best["fpr"] <= 0.005 and best["recall"] == 1 and len(candidates) == 3
    with pytest.raises(ValueError):
        select(labels, np.ones(len(labels)))


def test_rule():
    r = sample(4)
    r[:, 4] = [10, 10, 9, 11]
    r[:, 8] = [2, 3, 3, 4]
    assert rule(r).tolist() == [False, True, False, True]


def test_repeat():
    a = sample()
    model, m, _ = fit(a)
    b = np.vstack((a, a[:20]))
    x, _ = features(b, m)
    np.testing.assert_allclose(predict_chunk(b, model, m), -model.score_samples(x))
    assert np.allclose(fit(a)[0].score_samples(x), model.score_samples(x))
