import streamlit as st

from .db import ROOT
from .ui import card, chip, details, note, section


def scoring(data):
    from .inference import score

    with card("infer"):
        section("Chấm một cửa sổ xác thực", chip("Isolation Forest", "green"))
        st.caption("Một máy nguồn · 5 phút")
        with st.form("auth"):
            a, b = st.columns(2)
            ok = a.number_input("Thành công", 0, 1000000, 21)
            failed = b.number_input("Thất bại", 0, 1000000, 3)
            unknown = a.number_input("Chưa rõ trạng thái", 0, 1000000, 0)
            dest = b.number_input("Số máy đích", 0, 1000000, 5)
            users = a.number_input("Tài khoản khác nhau", 0, 1000000, 2)
            types = b.number_input("Kiểu đăng nhập", 0, 1000000, 2)
            bad = a.number_input("Đích có thất bại", 0, 1000000, 1)
            peak = b.number_input("Số lượt xác thực cao nhất tại một máy đích", 0, 1000000, 11)
            submit = st.form_submit_button("Chạy mô hình", type="primary")
        if submit:
            total = ok + failed + unknown
            if (
                not total
                or max(users, types, dest, peak) > total
                or bad > min(failed, dest)
                or bool(dest) != bool(peak)
                or (dest and peak + dest - 1 > total)
            ):
                st.error("Kiểm tra lại tổng số lần, số đích và số lần trên từng đích.")
                return
            x = [
                total,
                ok,
                failed,
                unknown,
                failed / (ok + failed) if ok + failed else data["median"],
                int(not ok + failed),
                dest,
                users,
                types,
                bad,
                peak,
            ]
            value = score(ROOT / "results/isolation_forest.npz", data["model_hash"], x)
            detected = value >= data["threshold"]
            rule = failed >= 10 and bad >= 3
            details(
                [
                    ("Điểm", f"{value:.6f}"),
                    ("Ngưỡng", f"{data['threshold']:.6f}"),
                    ("Quy tắc", "Phát hiện" if rule else "Không phát hiện"),
                    ("Isolation Forest", "Bất thường" if detected else "Dưới ngưỡng"),
                ]
            )
            note(
                "Cần xem xét" if detected or rule else "Chưa có tín hiệu",
                "Ngưỡng được chọn từ dữ liệu xác thực LANL.",
                detected or rule,
            )
