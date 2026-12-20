"""Offline retrospective comparison of two classifiers and their host exclusions."""

import json

import numpy as np
import streamlit as st

from .context11 import tree_score
from .db import ROOT, sha
from .ui import card, chip, note, number, pct, section, stats, table, title

FILE = ROOT / "results/v12/evaluation.json"
VERSIONS = {
    "v11": "v1.1 gốc",
    "same": "v1.1 cùng cách chọn ngưỡng",
    "expanded": "v1.1 mở rộng tập học",
    "v12": "v1.2 mặc định",
    "wide": "v1.2 · 1/10.000",
    "recall": "v1.2 · 1/1.000",
    "v11_recall": "v1.1 ưu tiên Recall",
}


def ratio(s):
    return f"{s['found']} / {s['n']}" if s["n"] else "—"


def elapsed(t):
    if t is None:
        return "—"
    minutes, second = divmod(round(t), 60)
    return f"{minutes} phút {second:02} giây" if minutes else f"{second} giây"


def overview(d):
    all_rows = d["all"]
    a, b = all_rows["v11"], all_rows["v12"]
    s = d["sessions"]
    stats(
        ("Phiên · v1.1", ratio(s["v11"])),
        ("Phiên · v1.2", ratio(s["v12"])),
        ("Cửa sổ · v1.2", f"{b['tp']} / {b['tp'] + b['fn']}"),
        ("Cảnh báo nền", number(b["fp"])),
    )
    with card("main12"):
        section("Kết quả theo cửa sổ 5 phút", chip(number(a["n"]) + " cửa sổ", "blue"))
        table(
            ["Bản", "Phát hiện", "Bỏ sót", "Cảnh báo nền", "Precision", "Recall", "F1"],
            [
                [
                    k,
                    p["tp"],
                    p["fn"],
                    number(p["fp"]),
                    pct(p["precision"]),
                    pct(p["recall"]),
                    pct(p["f1"]),
                ]
                for k, p in [("v1.1", a), ("v1.2", b)]
            ],
        )
        st.caption("Nền là các cửa sổ chưa có nhãn Red Team.")
        c = d["changes_sessions"]
        note(
            "Thay đổi theo phiên",
            f"Chỉ v1.2 phát hiện {c['added']} · Chỉ v1.1 phát hiện {c['lost']} · Cùng tìm thấy {c['both']} · Cùng bỏ sót {c['missed']}",
        )
    with card("review12"):
        section("Tối đa 14 lượt xem mỗi ngày")
        table(
            ["Bản", "Cảnh báo cả kỳ", "Được chọn", "Khớp nhãn"],
            [
                [k, number(p["tp"] + p["fp"]), p["reviewed"], p["hits"]]
                for k, p in [("v1.1", a), ("v1.2", b)]
            ],
        )
        t = d["train"]
        st.caption(f"Tập học v1.2 có {t['positive']} cửa sổ dương trên {len(t['hosts'])} máy.")
    st.download_button(
        "Tải so sánh v1.2",
        FILE.read_bytes(),
        file_name="Ca-truc-v1.2.json",
        mime="application/json",
    )


def hosts(d):
    with card("new12"):
        section("Máy mới sau 8 ngày đầu")
        table(
            ["Bản", "Có nhãn", "Phát hiện", "Phiên phát hiện", "Cảnh báo nền", "FPR nền"],
            [
                [
                    VERSIONS[k],
                    p["tp"] + p["fn"],
                    p["tp"],
                    ratio(d["new_sessions"][k]),
                    number(p["fp"]),
                    pct(p["fpr"]),
                ]
                for k in ("v11", "v12", "wide", "v11_recall", "recall")
                for p in [d["new"][k]]
            ],
        )
        hosts = [f"C{h}" for h, row in d["by_host"].items() if not row["known"]]
        note(
            f"Máy mới có nhãn Red Team ({len(hosts)})",
            f"Chỉ có thể đánh giá Recall trên {', '.join(hosts)}.",
            True,
        )
    with card("exclude12"):
        section("Huấn luyện lại khi bỏ từng máy nguồn")
        table(
            [
                "Máy bị loại",
                "Có nhãn",
                "v1.1 tìm thấy",
                "v1.2 tìm thấy",
                "Phiên v1.1",
                "Phiên v1.2",
                "Nền v1.1 / v1.2",
            ],
            [
                [
                    f"C{h}",
                    a["tp"] + a["fn"],
                    a["tp"],
                    b["tp"],
                    ratio(a["sessions"]),
                    ratio(b["sessions"]),
                    f"{a['fp']} / {b['fp']}",
                ]
                for h, v in d["folds"]["hosts"].items()
                for a, b in [(v["v11"], v["v12"])]
            ],
        )
        st.caption("Mỗi lần huấn luyện, một máy được loại khỏi cả tập học và tập chọn ngưỡng.")
    with card("source12"):
        section("Mô hình chính theo máy")
        table(
            ["Máy", "Đã gặp", "Có nhãn", "v1.1", "v1.2"],
            [
                [
                    f"C{h}",
                    "Có" if v["known"] else "Chưa",
                    v["positive"],
                    v["counts"]["v11"],
                    v["counts"]["v12"],
                ]
                for h, v in d["by_host"].items()
            ],
        )


def session_view(d):
    with card("session12"):
        section("Phát hiện theo phiên")
        table(
            ["Bản", "Phiên phát hiện", "Recall", "Bỏ sót", "Độ trễ trung vị", "Độ trễ P90"],
            [
                [
                    VERSIONS[k],
                    ratio(s),
                    pct(s["recall"]),
                    s["missed"],
                    elapsed(s["median_seconds"]),
                    elapsed(s["p90_seconds"]),
                ]
                for k in ("v11", "v12", "wide", "recall")
                for s in [d["sessions"][k]]
            ],
        )
        st.caption(
            "Phiên theo tài khoản và máy nguồn · Ngắt sau 15 phút · Độ trễ tính trên phiên phát hiện được"
        )
    groups = {
        "Tất cả": None,
        "Tìm thêm": (False, True),
        "Chỉ v1.1 phát hiện": (True, False),
        "Cùng trúng": (True, True),
        "Cùng bỏ sót": (False, False),
    }
    a, b = st.columns([2, 1])
    selection = a.selectbox("Nhóm phiên", list(groups))
    test = groups[selection]
    rows = [
        s
        for s in d["timeline"]
        if test is None or (s["v11"] is not None, s["v12"] is not None) == test
    ]
    if not rows:
        st.info("Không có phiên nào trong nhóm này.")
        return
    page = b.selectbox("Trang", range(1, (len(rows) + 9) // 10 + 1))
    with card("list12"):
        section("Nhật ký đối chiếu", chip(f"{len(rows)} phiên", "blue"))
        table(
            ["Phiên", "Ngày", "Máy nguồn", "Sự kiện", "Cửa sổ", "Trễ v1.1", "Trễ v1.2"],
            [
                [
                    f"P{s['id']:03}",
                    s["day"],
                    f"C{s['host']}",
                    s["events"],
                    len(s["buckets"]),
                    elapsed(s["v11"]),
                    elapsed(s["v12"]),
                ]
                for s in rows[10 * (page - 1) : 10 * page]
            ],
        )
        st.caption("Dấu gạch ngang chỉ phiên bị bỏ sót. Một cảnh báo có thể trùng nhiều phiên.")


def controls(d):
    with card("controls12"):
        section("Tách ảnh hưởng của tập học và ngưỡng")
        table(
            ["Phương án", "Ngưỡng", "Phát hiện", "Nền", "Precision", "F1", "Phiên"],
            [
                [
                    v,
                    f"{d['cuts'][k]['cut']:.6f}",
                    p["tp"],
                    number(p["fp"]),
                    pct(p["precision"]),
                    pct(p["f1"]),
                    ratio(d["sessions"][k]),
                ]
                for k, v in VERSIONS.items()
                for p in [d["all"][k]]
            ],
        )
        st.caption("1/10.000 và 1/1.000 là giới hạn khi chọn ngưỡng.")
    with card("learn12"):
        section("Dữ liệu huấn luyện")
        t = d["train"]
        table(
            ["Bản", "Nền", "Dương", "Đặc trưng", "Số cây"],
            [
                ["v1.1", "100.000", 41, 53, 128],
                ["v1.2", number(t["background"]), t["positive"], len(t["names"]), 256],
            ],
        )
        st.caption("Học ngày 1–9 · Chọn ngưỡng từ giữa ngày 10 đến hết ngày 12")


def replay(d):
    group = json.loads(FILE.with_name("replay.json").read_text(encoding="utf8"))
    hosts = sorted(
        {r["host"] for r in group if r["positive"]},
        key=lambda h: (d["by_host"][str(h)]["known"], h),
    )
    a, b = st.columns([1, 2])
    h = a.selectbox("Máy nguồn", hosts, format_func=lambda v: f"C{v}")
    events = [r for r in group if r["host"] == h and r["positive"]]
    idx = b.selectbox(
        "Cửa sổ có nhãn",
        range(len(events)),
        format_func=lambda i: (
            f"Ngày {events[i]['bucket'] // 288 + 1} · Khoảng {events[i]['bucket'] % 288 + 1}"
        ),
    )
    row = events[idx]
    with card("replay12"):
        section(
            "Đối chiếu trên cùng một cửa sổ",
            chip("Đã gặp" if d["by_host"][str(h)]["known"] else "Máy mới", "blue"),
        )
        table(
            ["Phương án", "Điểm", "Ngưỡng", "Kết quả"],
            [
                [
                    VERSIONS[k],
                    f"{row[col]:.6f}",
                    f"{cut:.6f}",
                    "Cảnh báo" if row[col] >= cut else "Bỏ sót",
                ]
                for k, col in [
                    ("v11", "v11"),
                    ("v12", "v12"),
                    ("v11_recall", "v11"),
                    ("recall", "v12"),
                ]
                for cut in [d["cuts"][k]["cut"]]
            ],
        )
        if st.button("Chấm lại v1.2", type="primary", icon=":material/play_arrow:"):
            path = FILE.with_name("model.npz")
            if sha(path.read_bytes()) != d["train"]["model"]:
                st.error("Tệp mô hình không khớp.")
                return
            with np.load(path, allow_pickle=False) as archive:
                trees = [archive[f"t{i}"] for i in range(256)]
                score = tree_score(trees, [row["x"]])[0]
            if abs(score - row["v12"]) > 1e-12:
                st.error("Điểm tính lại khác điểm đã lưu.")
            else:
                st.success(f"Đã đối chiếu 256 cây · {score:.6f}")
    x = dict(zip(d["train"]["names"], row["x"], strict=True))
    stats(
        ("Sự kiện", int(x["Sự kiện"])),
        ("Thất bại", int(x["Thất bại"])),
        ("Đổi máy nguồn", int(x["switched"])),
        ("Đích mới với tài khoản", int(x["new_user_dst"])),
    )
    st.caption("Mỗi điểm ứng với 5 phút hoạt động của một máy nguồn.")


def display():
    d = json.loads(FILE.read_text(encoding="utf8"))
    title(
        "LANL 2015  /  Xác thực Windows",
        "So sánh v1.1 và v1.2",
        "Kiểm thử ngày 13–30 · Cửa sổ 5 phút",
        chip("v1.2", "green"),
    )
    modes = {
        "Tổng quan": overview,
        "Máy mới": hosts,
        "Phiên tấn công": session_view,
        "Đối chứng": controls,
        "Chấm tại máy": replay,
    }
    view = st.segmented_control(
        "Báo cáo v1.2",
        list(modes),
        default="Tổng quan",
        width="stretch",
        label_visibility="collapsed",
    )
    modes.get(view, overview)(d)
