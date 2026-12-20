"""Score the saved 100 isolation trees without loading executable pickle files."""

import numpy as np

from .db import sha


def path_adjust(n):
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2 * (np.log(n - 1) + np.euler_gamma) - 2 * (n - 1) / n


def score(path, expected, x):
    x = np.asarray(x, dtype=np.float32)
    if x.shape != (11,) or not np.all(np.isfinite(x)):
        raise ValueError("Sai bộ đặc trưng.")
    if sha(path.read_bytes()) != expected:
        raise ValueError("Mô hình không trùng bản đánh giá.")
    total = 0.0
    with np.load(path, allow_pickle=False) as trees:
        if len(trees.files) != 100:
            raise ValueError("Thiếu cây quyết định.")
        for name in trees.files:
            nodes = trees[name]
            index = 0
            for depth in range(12):
                node = nodes[index]
                if node["left_child"] < 0:
                    total += depth + path_adjust(int(node["n_node_samples"]))
                    break
                index = int(
                    node["left_child"]
                    if float(x[node["feature"]]) <= float(node["threshold"])
                    else node["right_child"]
                )
            else:
                raise ValueError("Cây không hợp lệ.")
    return float(2 ** (-total / (100 * path_adjust(256))))
