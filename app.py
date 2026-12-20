"""Ca trực – Windows alert triage."""

import sqlite3

import streamlit as st

from soc import cases, desk, intake
from soc.db import ROOT, connect, load_study, one, rows
from soc.ui import (
    S,
    block,
    card,
    chip,
    details,
    go,
    logo,
    note,
    section,
    stats,
    title,
)
from soc.views import investigation, reporting, study

st.set_page_config(page_title="Ca trực · SOC", layout="wide", initial_sidebar_state="expanded")
block("<style>" + (ROOT / "style.css").read_text(encoding="utf8") + "</style>")


def sidebar(db):
    with st.sidebar:
        logo()

        for name, icon in [
            ("Hàng đợi", "inbox"),
            ("Điều tra", "manage_search"),
            ("Báo cáo", "description"),
            ("Đánh giá ML", "query_stats"),
        ]:
            if st.button(
                name,
                icon=f":material/{icon}:",
                type="primary" if S.page == name else "secondary",
                width="stretch",
                key="nav" + name,
            ):
                go(name)
        st.divider()
        block('<div class="nav-label">Nguồn dữ liệu</div>')
        if st.button(
            "Nhập dữ liệu",
            icon=":material/database:",
            type="primary" if S.page == "Nhập dữ liệu" else "secondary",
            width="stretch",
        ):
            go("Nhập dữ liệu")
        available = rows(
            db,
            "SELECT a.id,b.run_ref,e.mode FROM analyses a JOIN batches b ON b.id=a.batch LEFT JOIN enrichments e ON e.analysis=a.id ORDER BY a.rowid DESC",
        )
        names = {
            a["id"]: ("Windows mẫu" if a["run_ref"] == "portfolio-release-demo" else a["run_ref"])
            + (" · " + a["id"][:5] if len(available) > 1 else "")
            for a in available
        }
        chosen = st.selectbox(
            "Bộ dữ liệu",
            list(names),
            index=list(names).index(S.run),
            format_func=names.get,
            key="batch_" + S.run,
        )
        if chosen != S.run:
            S.run = chosen
            S.cid = None
            go("Hàng đợi")


def inbox(db, cs):
    batch = one(
        db,
        "SELECT b.*,a.policy,e.mode FROM analyses a JOIN batches b ON a.batch=b.id LEFT JOIN enrichments e ON a.id=e.analysis WHERE a.id=?",
        S.run,
    )
    db.create_function("casefold", 1, str.casefold)
    desk.queue(db, cs, batch)
    with st.expander("Nhật ký gốc", expanded=not cs):
        count = one(db, "SELECT count(*) AS n FROM events WHERE batch=?", batch["id"])["n"]
        na = sum(c["n"] for c in cs)
        nr = one(db, "SELECT count(*) AS n FROM assessments WHERE analysis=?", S.run)["n"]
        details(
            [
                ("Windows Threat Hunting", f"{count} sự kiện · {na} cảnh báo"),
                (
                    "Threat Intelligence",
                    f"{nr}/{na} cảnh báo được bổ sung" if batch["mode"] else "Chưa nhập",
                ),
                ("Ghép cảnh báo", "Cùng máy, tài khoản và phiên · 15 phút"),
            ]
        )
        st.dataframe(
            rows(
                db,
                "SELECT stamp AS UTC,host AS Máy,code AS ID,description AS [Sự kiện],ref AS [Mã bằng chứng] FROM events WHERE batch=? ORDER BY tick LIMIT 1000",
                batch["id"],
            ),
            hide_index=True,
            width="stretch",
        )


def imports(db):
    title(
        "",
        "Nhập dữ liệu",
        "",
    )
    with card("files"):
        section("Cảnh báo Windows")
        data = st.file_uploader(
            "Chọn manifest.json, events.json và alerts.json",
            type="json",
            accept_multiple_files=True,
        )
        section("Đối chiếu IOC", chip("Tùy chọn"))
        extra = st.file_uploader(
            "enriched_alerts.json hoặc project1.enriched_alerts.json",
            type=["json"],
        )
        if data:
            try:
                files = {f.name: f.getvalue() for f in data}
                intake.check(
                    len(data) == len(files) == 3,
                    "Chọn đủ manifest.json, events.json và alerts.json, mỗi tệp một lần.",
                )
                if extra:
                    files["enriched_alerts.json"] = extra.getvalue()
                _, events, aa, e = intake.validate(files)
                stats(
                    ("Sự kiện", len(events)),
                    ("Cảnh báo", len(aa)),
                    ("Đã bổ sung", e["count"] if e else 0),
                )
                st.success("Đã kiểm tra các tệp.")
                if st.button("Nhập và mở hàng đợi", type="primary"):
                    S.run = intake.ingest(db, files)
                    S.cid = None
                    go("Hàng đợi")
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OverflowError,
                RecursionError,
                sqlite3.Error,
            ) as err:
                st.error(
                    str(err)
                    if type(err) is ValueError and len(str(err)) < 155
                    else "Kiểm tra tên, kiểu trường và cấu trúc tệp JSON."
                )
    if st.button("Mở dữ liệu mẫu", icon=":material/folder_open:"):
        S.run = intake.ingest(db, intake.demo())
        S.cid = None
        go("Hàng đợi")


def main(db):
    if "run" not in S or not one(db, "SELECT id FROM analyses WHERE id=?", S.run):
        S.run = intake.ingest(db, intake.demo())
    S.setdefault("page", "Hàng đợi")
    sidebar(db)
    if "flash" in S:
        st.success(S.pop("flash"))
    cs = cases.queue(db, S.run)
    if S.page == "Hàng đợi":
        inbox(db, cs)
    elif S.page == "Nhập dữ liệu":
        imports(db)
    elif S.page == "Đánh giá ML":
        from soc import study11, study12

        if (study11.DIR / "evaluation.json").exists():
            mode = st.radio(
                "Bản đánh giá",
                (["Phiên và máy mới"] if study12.FILE.exists() else [])
                + ["Thử nghiệm v1.1", "Quy tắc và ML"],
                horizontal=True,
                label_visibility="collapsed",
            )
            if mode == "Phiên và máy mới":
                study12.display()
                return
            if mode == "Thử nghiệm v1.1":
                study11.display()
                return
        study(load_study(db))
    elif not cs:
        note("Đợt này không có cảnh báo", "Xem các sự kiện ở cuối trang Hàng đợi.")
    else:
        ids = [c["id"] for c in cs]
        if S.get("cid") not in ids:
            S.cid = ids[0]
        a, b = st.columns([1, 2.3], vertical_alignment="center")
        with a:
            if st.button("Hàng đợi", icon=":material/arrow_back:", key="back"):
                go("Hàng đợi")
        with b:
            options = {
                c["id"]: f"HS-{c['id']:03}  ·  {c['host']}  ·  {c['n']} cảnh báo" for c in cs
            }
            selected = st.selectbox(
                "Hồ sơ",
                ids,
                index=ids.index(S.cid),
                format_func=options.get,
                key="select" + S.page + str(S.cid),
                label_visibility="collapsed",
            )
            if selected != S.cid:
                go(S.page, selected)
        c = cases.case(db, S.cid)
        version_key = f"read_version_{S.cid}"
        if version_key in S and S[version_key] != c["version"]:
            S[version_key] = c["version"]
            S.flash = "Hồ sơ vừa thay đổi. Kiểm tra phiên bản mới trước khi tiếp tục."
            st.rerun()
        S[version_key] = c["version"]
        if S.page == "Điều tra":
            investigation(db, c, cs)
        else:
            reporting(db, c)


db = connect()
try:
    main(db)
except ValueError as exc:
    st.error(str(exc))
except sqlite3.OperationalError:
    st.error("Chưa thể truy cập cơ sở dữ liệu. Hãy thử tải lại.")
finally:
    db.close()
