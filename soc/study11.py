"""Compare frozen v1.0 and v1.1 snapshots without a network connection."""

import json

import numpy as np
import streamlit as st

from .context11 import tree_score
from .db import ROOT, sha
from .ui import block, card, chip, details, note, number, pct, section, stats, table, title

DIR = ROOT / "results/v11"
LABELS = {
    "v10": "v1.0 · Isolation Forest",
    "old_cal": "Đổi ngưỡng v1.0",
    "if_context": "Isolation Forest + lịch sử",
    "et_basic": "Extra Trees · 11 đặc trưng",
    "v11": "v1.1 · Extra Trees + lịch sử",
    "v11_recall": "v1.1 · Ưu tiên Recall",
}


def overview(data, audit):
    perf = data["all"]
    first = perf["v10"]
    last = perf["v11"]
    stats(
        ("Cửa sổ kiểm thử", number(first["n"])),
        ("Phát hiện v1.0", str(first["tp"]) + " / " + str(first["tp"] + first["fn"])),
        ("Phát hiện v1.1", str(last["tp"]) + " / " + str(last["tp"] + last["fn"]), "green"),
        ("Cảnh báo nền v1.1", number(last["fp"])),
    )
    with card("compare11"):
        section("Hiệu quả phát hiện", chip("Ngày 13–30", "blue"))
        table(
            ["Mô hình", "Precision", "Recall", "F1", "FPR nền", "TP", "FP nền", "FN"],
            [
                [LABELS[k]]
                + [pct(perf[k][f]) for f in ("precision", "recall", "f1", "fpr")]
                + [number(perf[k][f]) for f in ("tp", "fp", "fn")]
                for k in ("v10", "v11")
            ],
        )
        d = data["delta"]
        st.caption(
            f"Chỉ v1.1 phát hiện {d['added']} · Chỉ v1.0 phát hiện {d['lost']} · Cùng bỏ sót {d['missed']}"
        )
        if audit:
            hosts = audit["by_machine"]
            found = [k for k, v in hosts.items() if v["new"]]
            if len(found) == 1:
                note(
                    "Kết quả tập trung trên một máy",
                    f"Cả {last['tp']} cửa sổ dương được phát hiện đều thuộc C{found[0]}.",
                    True,
                )
    with card("days11"):
        section("Số cửa sổ khớp nhãn theo ngày")
        block(
            '<div class="mini"><span style="color:#56789b">● v1.0</span> &nbsp; <span style="color:#007767">● v1.1</span></div>'
        )
        scale = max(1, max(day["all"][k]["tp"] for day in data["days"] for k in ["v10", "v11"]))
        bars = []
        for item in data["days"]:
            a, b = [item["all"][k]["tp"] for k in ("v10", "v11")]
            n = item["day"]
            bars.append(
                f'<div title="Ngày {n} · v1.0 tìm {a}, v1.1 tìm {b}" style="flex:1;min-width:30px;text-align:center"><div class="mini">{max(a, b) or "·"}</div><div style="display:flex;align-items:end;justify-content:center;gap:3px"><div style="background:#7094b6;width:34%;height:{110 * a / scale}px;border-radius:4px 4px 0 0"></div><div style="background:#087b6a;width:34%;height:{110 * b / scale}px;border-radius:4px 4px 0 0"></div></div><div class="mini" style="border-top:1px solid #cad7df;padding-top:5px">{n}</div></div>'
            )
        block(
            '<div style="display:flex;align-items:end;gap:6px;overflow:auto">'
            + "".join(bars)
            + "</div>"
        )
    with card("budget11"):
        section("Tối đa 14 lượt rà soát mỗi ngày")
        table(
            ["Mô hình", "Lượt xem", "Khớp nhãn", "Cảnh báo cả kỳ"],
            [
                [
                    LABELS[k],
                    perf[k]["reviewed"],
                    perf[k]["hits"],
                    number(perf[k]["tp"] + perf[k]["fp"]),
                ]
                for k in ("v10", "v11")
            ],
        )
    st.download_button(
        "Tải bảng kết quả",
        json.dumps(data, ensure_ascii=False, indent=2),
        file_name="Ca-truc-v1.1.json",
        mime="application/json",
    )


def controls(data, audit):
    with card("explain11"):
        section("Tách ảnh hưởng của từng thay đổi")
        perf = data["all"]
        table(
            ["Phương án", "TP", "FP nền", "Recall", "F1", "Đúng / lượt xem"],
            [
                [
                    LABELS[k],
                    p["tp"],
                    number(p["fp"]),
                    pct(p["recall"]),
                    pct(p["f1"]),
                    f"{p['hits']} / {p['reviewed']}",
                ]
                for k, p in perf.items()
            ],
        )
        st.caption("Chọn ngưỡng ngày 9–12 · Kiểm thử ngày 13–30 · Tối đa 14 lượt/ngày")
        if audit:
            note(
                "Các mẫu có cùng đặc trưng",
                f"{audit['same_as_background']}/{audit['n_positive']} cửa sổ dương có đặc trưng v1.0 giống hệt ít nhất một cửa sổ nền.",
            )
    with card("hosts11"):
        if audit:
            section("Kết quả theo máy có nhãn Red Team")
            table(
                ["Máy", "Dương khi học", "Dương kiểm thử", "v1.0", "v1.1"],
                [
                    [
                        f"C{h}",
                        "Có" if p["positive_in_train"] else "Không",
                        p["n"],
                        p["old"],
                        p["new"],
                    ]
                    for h, p in audit["by_machine"].items()
                ],
            )
        section("Khả năng áp dụng cho máy mới")
        table(
            ["Máy nguồn", "Mô hình", "Dương", "Tìm được", "FP nền", "Recall"],
            [
                [label, k, p["tp"] + p["fn"], p["tp"], number(p["fp"]), pct(p["recall"])]
                for group, label in [("seen", "Đã gặp"), ("new", "Chưa gặp")]
                for k in ("v10", "v11")
                for p in [data[group][k]]
            ],
        )
        st.caption("Máy đã gặp xuất hiện trong ngày 1–8.")
    with card("threshold11"):
        section("Chọn ngưỡng · Ngày 9–12")
        table(
            ["Phương án", "Ngưỡng", "TP", "FP nền", "F1"],
            [
                [LABELS[k], f"{data['policy'][k][1]:.6f}", v["tp"], number(v["fp"]), pct(v["f1"])]
                for k, v in data["validation"].items()
            ],
        )
        st.caption(
            f"Học trên {number(data['train']['background'])} cửa sổ nền và {data['train']['positive']} cửa sổ dương từ {data['train']['train_hosts']} máy."
        )


def example(data):
    choices = {
        "added": "Tìm thêm",
        "lost": "Chỉ v1.0 phát hiện",
        "both": "Cùng phát hiện",
        "missed": "Cùng bỏ sót",
        "background": "Cảnh báo trên nền",
    }
    a, b = st.columns([1, 2])
    k = a.selectbox(
        "Nhóm ví dụ", [k for k in choices if data["examples"][k]], format_func=choices.get
    )
    group = data["examples"][k]
    i = b.selectbox(
        "Cửa sổ",
        range(len(group)),
        format_func=lambda i: (
            f"Ngày {group[i]['day']} · Máy C{group[i]['host']} · Khoảng {group[i]['bucket'] % 288 + 1}"
        ),
    )
    item = group[i]
    x = dict(zip(data["train"]["names"], item["x"], strict=True))
    a, b = st.columns(2)
    with a, card("local11"):
        section("Đối chiếu điểm", chip("Có nhãn Red Team" if item["label"] else "Nền", "blue"))
        table(
            ["Bản", "Điểm", "Ngưỡng", "Kết quả"],
            [
                [v, f"{s:.6f}", f"{t:.6f}", "Cảnh báo" if s >= t else "Dưới ngưỡng"]
                for k, v, s in [("v10", "1.0", item["old"]), ("v11", "1.1", item["score"])]
                for t in [data["policy"][k][1]]
            ],
        )
        st.caption("Mỗi phiên bản có thang điểm riêng.")
        if st.button("Chấm lại tại máy", type="primary", icon=":material/play_arrow:"):
            model = DIR / "model.npz"
            if sha(model.read_bytes()) != data["train"]["model"]:
                raise ValueError("Tệp mô hình không khớp.")
            with np.load(model, allow_pickle=False) as z:
                score = tree_score([z[name] for name in z.files], [item["x"]])[0]
            if abs(score - item["score"]) > 1e-10:
                st.error("Điểm không khớp.")
            else:
                st.success(f"Đã đối chiếu 128 cây · {score:.6f}")
    with b, card("signals11"):
        section("Dữ liệu trong 5 phút")
        level = int(x["recent_remote"])
        low = 2**level - 1
        recent = "0" if not level else ("≥255" if level >= 8 else f"{low}–{2 * low}")
        details(
            [
                (label, int(x[key]))
                for key, label in [
                    ("Sự kiện", "Tất cả sự kiện"),
                    ("Thất bại", "Lần thất bại"),
                    ("remote", "Xác thực người dùng trên máy khác"),
                    ("new_user_src", "Tài khoản mới trên máy nguồn"),
                    ("new_user_dst", "Đích mới của tài khoản"),
                    ("new_src_dst", "Đích mới của máy"),
                    ("no_local", "Chưa thấy xác thực cục bộ thành công"),
                ]
            ]
            + [("Xác thực từ xa trong giờ trước", recent)]
        )
        st.caption("Đếm lượt xác thực, kể cả khi trùng đích.")


def display():
    path = DIR / "evaluation.json"
    data = json.loads(path.read_text(encoding="utf8"))
    audit_path = DIR / "audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf8")) if audit_path.exists() else None
    title(
        "LANL 2015  /  Xác thực Windows",
        "So sánh mô hình",
        "v1.0 và v1.1 · Cửa sổ 5 phút",
    )
    view = st.segmented_control(
        "Phân tích",
        ["Kết quả", "Nguyên nhân", "Chấm lại ví dụ"],
        default="Kết quả",
        width="stretch",
        label_visibility="collapsed",
    )
    if view == "Nguyên nhân":
        controls(data, audit if audit and audit["model"] == data["train"]["model"] else None)
    elif view == "Chấm lại ví dụ":
        example(data)
    else:
        overview(data, audit if audit and audit["model"] == data["train"]["model"] else None)
