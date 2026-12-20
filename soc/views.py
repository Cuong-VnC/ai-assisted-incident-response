import json
import os
import re

import streamlit as st

from . import cases as cs
from . import review as rev
from .db import ROOT
from .desk import alert_view, assessment
from .intake import LEVELS, check
from .ui import (
    S,
    block,
    card,
    chip,
    details,
    go,
    h,
    level,
    note,
    number,
    pct,
    section,
    stats,
    success,
    table,
    title,
)


def investigation(db, c, all_cases):
    cid = c["id"]
    key = f"{cid}_{c['revision']}"
    ev = cs.timeline(db, c)
    aa = cs.alerts(db, cid)
    focus = [e for e in ev if e["role"] == "main"]
    first = focus[0]
    title(
        f"HS-{cid:03}   /   {first['host']}",
        first["description"],
        f"{first['stamp'][:10]}   ·   {len(aa)} cảnh báo   ·   {c['status']}",
        level(c["priority"]),
    )
    mode = st.segmented_control(
        "Chế độ",
        ["Diễn biến", "Cảnh báo và IOC", "Nhận định", "Xử lý", "Lịch sử"],
        default="Diễn biến",
        key="mode" + key,
        label_visibility="collapsed",
        width="stretch",
    )
    if mode == "Cảnh báo và IOC":
        alert_view(aa, ev)
        return
    if mode == "Nhận định":
        reasoning(db, c, key)
        return
    if mode == "Xử lý":
        actions(db, c, key, all_cases, aa)
        return
    if mode == "Lịch sử":
        with card("history"):
            section("Nhật ký quyết định")
            for r in cs.history(db, cid):
                block(
                    f'<div class="mini">{r["stamp"]} UTC &nbsp; · &nbsp; {h(r["actor"])} &nbsp; · &nbsp; v{r["revision"]}</div><b>{h(r["action"])}</b>'
                )
                st.text(r["reason"])
                st.divider()
        return
    left, right = st.columns([1.35, 1], gap="medium")
    with left, card("events"):
        section("Dòng thời gian", chip("UTC"))
        kind = st.radio(
            "Phạm vi",
            ["Cùng hồ sơ", "Cảnh báo", "Cùng máy"],
            horizontal=True,
            label_visibility="collapsed",
            key="scope" + key,
        )
        events = [
            x
            for x in ev
            if kind == "Cùng máy"
            or x["role"] == "main"
            or (kind == "Cùng hồ sơ" and x["role"] == "context")
        ]
        if len(events) > 20:
            pg = st.number_input("Trang", 1, (len(events) + 19) // 20)
            events = events[(pg - 1) * 20 : pg * 20]
        pos = "event" + key
        if S.get(pos) not in [x["ref"] for x in events]:
            S[pos] = events[0]["ref"]
        with st.container(key="timeline"):
            for e in events:
                text = f"{rev.tag(e)}   ·   {e['stamp'][11:19]}   ·   {e['code']}   ·   {e['description']}"
                symbol = {"main": "flag", "context": "schedule", "weak": "link"}[e["role"]]
                if st.button(
                    text,
                    icon=f":material/{symbol}:",
                    type="primary" if e["ref"] == S[pos] else "secondary",
                    key="event" + key + e["ref"],
                    width="stretch",
                ):
                    S[pos] = e["ref"]
                    st.rerun()
        pairs = cs.task_pairs(ev)
        if pairs:
            x, y = pairs[0]
            note(
                f"{x['task']} · Tạo rồi xóa sau {(y['tick'] - x['tick']) / 1e9:g} giây",
                f"{rev.tag(x)} → {rev.tag(y)} · Chưa rõ tác vụ đã chạy hay chưa.",
            )
        weak = sum(e["role"] == "weak" for e in ev)
        if weak:
            st.caption(f"Cùng máy · {weak} sự kiện chưa ghép")
    with right, card("details"):
        e = next(x for x in events if x["ref"] == S[pos])
        a = next((a for a in aa if e["ref"] in a["refs"].split(",")), None)
        section("Bằng chứng", chip(rev.tag(e), "green"))
        if e["role"] == "weak":
            note("Chưa ghép", "Sự kiện chỉ trùng máy và thời gian.", True)
        block(f"<b>{h(e['description'])}</b>")
        items = [
            ("Event ID", e["code"]),
            ("Giờ UTC", e["stamp"][11:-1]),
            ("Máy", e["host"]),
            ("Chủ thể", e["actor"] or "Thiếu"),
            ("Phiên", e["session"] or "Thiếu"),
        ]
        if e["task"]:
            items.append(("Tác vụ", e["task"]))
        if a:
            items.extend([("Mức gốc", LEVELS[a["level"]]), ("IOC", assessment(a))])
            if a["techniques"]:
                items.append(("ATT&CK", a["techniques"]))
        details(items)
        with st.expander("Thông tin nguồn"):
            st.text(f"Bản ghi {e['record']} · {e['channel']}\n{e['provider']}\n{e['ref']}")
            if a:
                st.text(a["title"] + "\n" + a["rule"])
        if st.button(
            "Lập báo cáo",
            icon=":material/description:",
            type="primary",
            width="stretch",
        ):
            go("Báo cáo", cid)


def reasoning(db, c, key):
    if c["status"] == cs.CLOSED:
        st.info("Hồ sơ đã đóng. Mở lại để chỉnh nhận định.")
    readonly = c["status"] == cs.CLOSED
    actor = st.text_input(
        "Người duyệt",
        value=c["owner"] or "Chuyên viên",
        max_chars=80,
        key="author" + key,
    )
    records = rev.findings(db, c)
    with card("generate"):
        method = st.radio(
            "Nguồn",
            ["Từ nhật ký", "Tự ghi", "Gemini"],
            label_visibility="collapsed",
            horizontal=True,
            key="origin" + key,
        )
        if method == "Từ nhật ký":
            if any(item["author"] in ("Từ nhật ký", "Mẫu ngoại tuyến") for item in records):
                return review_list(db, c, records, actor, readonly)
            data = rev.drafts(db, c)
            for d in data:
                block(
                    f'<div class="finding"><div>{chip(" · ".join(d["refs"]), "green")} <small>{h(d["kind"])}</small></div><div>{h(d["body"])}</div></div>'
                )
            if st.button("Gửi duyệt", type="primary", disabled=readonly):
                rev.add(db, c, data, actor, "Từ nhật ký")
                success("Đã thêm bản nháp.")
        elif method == "Tự ghi":
            kind = st.selectbox("Phân loại", rev.KINDS)
            if kind == "Mô phỏng":
                st.caption("Chỉ mô phỏng, không thay đổi máy trạm.")
            body = st.text_area("Nội dung", max_chars=1200)
            refs = st.multiselect("Bằng chứng liên quan", list(rev.evidence(db, c)))
            if st.button("Lưu nhận định", type="primary", disabled=readonly):
                rev.add(db, c, [dict(kind=kind, body=body, refs=refs)], actor)
                success("Đã lưu nhận định.")
        else:
            payload = rev.package(db, c)
            token = rev.fingerprint(c, payload)
            st.caption(rev.MODEL + " · Dữ liệu gửi đến Google")
            st.json(payload, expanded=3)
            enabled = bool(os.getenv("GEMINI_API_KEY"))
            if not enabled:
                st.info("Chưa cấu hình Gemini.")
            approved = st.checkbox(
                "Cho phép gửi một lần.",
                disabled=not enabled or readonly,
                key=token,
            )
            if st.button(
                "Gửi một lần tới Gemini",
                type="primary",
                disabled=not approved or not enabled or readonly,
            ):
                check(actor.strip(), "Nhập tên người duyệt.")
                result = rev.ask(db, c, token)
                rev.add(db, c, result, actor, rev.MODEL, token)
                success("Đã nhận bản nháp.")
    review_list(db, c, records, actor, readonly)


def review_list(db, c, records, actor, readonly):
    if not records:
        return
    section("Rà soát", chip(f"{sum(i['state'] == 'pending' for i in records)} chờ duyệt"))
    etags = {e["ref"]: k for k, e in rev.evidence(db, c).items()}
    for item in records:
        fid = item["id"]
        with card("f" + str(fid)):
            block(
                f'<div class="split"><b>{h(item["kind"])}</b>{chip({"pending": "Chờ duyệt", "accepted": "Đã duyệt", "rejected": "Bác bỏ"}[item["state"]], "green" if item["state"] == "accepted" else "")}</div>'
            )
            block(
                f'<div class="mini">{h(item["author"])} · {", ".join(etags[x] for x in item["refs"])}</div>'
            )
            if item["state"] == "pending" and not readonly:
                text = st.text_area(
                    "Nội dung",
                    value=item["body"],
                    key=f"edit{fid}",
                    max_chars=1200,
                    label_visibility="collapsed",
                )
                a, b = st.columns(2)
                if a.button("Duyệt", key=f"ok{fid}", type="primary", width="stretch"):
                    rev.review(db, c, fid, actor, True, text)
                    success("Đã duyệt.")
                if b.button("Bác bỏ", key=f"no{fid}", width="stretch"):
                    rev.review(db, c, fid, actor, False, item["body"])
                    success("Đã bác bỏ.")
            else:
                st.text(item["body"])


def actions(db, c, key, all_cases, aa):
    with card("act"):
        section("Quyết định xử lý", chip(c["status"], "blue"))
        actor = st.text_input(
            "Người thực hiện",
            value=c["owner"] or "Chuyên viên",
            max_chars=80,
            key="actor" + key,
        )
        choices = cs.TRANSITIONS[c["status"]] + ([cs.OPEN] if c["status"] == cs.OPEN else [])
        a, b = st.columns(2)
        to = a.selectbox(
            "Chuyển trạng thái",
            choices,
            format_func=lambda s: "Tiếp tục điều tra" if s == cs.OPEN == c["status"] else s,
        )
        priority = b.selectbox(
            "Ưu tiên", range(5), index=c["priority"], format_func=lambda i: LEVELS[i]
        )
        verdict = st.selectbox(
            "Nhận định",
            ["", *cs.VERDICTS],
            index=(["", *cs.VERDICTS]).index(c["disposition"]),
            format_func=lambda x: x or "Chọn nhận định",
        )
        reason = st.text_area("Căn cứ quyết định", max_chars=1500, key="why" + key + c["status"])
        follow = st.text_input(
            "Bàn giao / hẹn kiểm tra lại",
            value=c["followup"],
            max_chars=500,
        )
        if st.button("Lưu quyết định", type="primary"):
            cs.decide(db, c, actor, to, reason, priority, verdict, follow)
            success("Đã cập nhật hồ sơ.")
    if c["status"] in ("Mới", cs.OPEN):
        with st.expander("Tách hoặc ghép cảnh báo"):
            st.caption("Nhận định cũ sẽ ở lại phiên bản trước.")
            why = st.text_input("Lý do thay đổi nhóm")
            if len(aa) > 1:
                labels = {a["ref"]: a["title"] for a in aa}
                selected = st.multiselect(
                    "Chuyển sang hồ sơ mới", list(labels), format_func=labels.get
                )
                if st.button("Tách hồ sơ"):
                    go("Điều tra", cs.regroup(db, c, actor, why, selected=selected))
            targets = {
                r["id"]: r
                for r in all_cases
                if r["id"] != c["id"] and r["status"] in ("Mới", cs.OPEN)
            }
            if targets:
                dst = st.selectbox(
                    "Hồ sơ đích",
                    list(targets),
                    format_func=lambda i: f"HS-{i:03d} · {targets[i]['description']}",
                )
                if st.button("Ghép vào hồ sơ đích"):
                    go("Điều tra", cs.regroup(db, c, actor, why, move_to=targets[dst]))


def reporting(db, c):
    cid = c["id"]
    title(
        "",
        f"Báo cáo HS-{cid:03}",
        f"Phiên bản {c['revision']}   ·   {c['status']}",
        chip("Markdown", "green"),
    )
    options = rev.evidence(db, c)
    labels = {
        key: f"{key}   ·   {ev['code']}   {ev['description']}" for key, ev in options.items()
    }
    left, right = st.columns([1, 1.5], gap="medium")
    with left, card("choices"):
        section("Chọn sự kiện")
        selected = st.multiselect(
            "Tối đa 3 sự kiện",
            list(labels),
            default=list(labels)[:3],
            format_func=labels.get,
            max_selections=3,
            key=f"pick{cid}_{c['revision']}",
        )
        include = st.checkbox("Kèm quyết định đã chốt", disabled=c["status"] != cs.CLOSED)

        if not selected:
            st.info("Chọn ít nhất một sự kiện.")
            return
        included = {options[tag]["ref"] for tag in selected}
        records = rev.findings(db, c)
        ready = sum(
            item["state"] == "accepted" and set(item["refs"]) <= included for item in records
        )
        st.caption(f"{ready} nhận định đã duyệt có đủ bằng chứng")
        body = rev.report(db, c, selected, include)
        if st.download_button(
            "Tải báo cáo .md",
            body.encode("utf8"),
            file_name=f"HS-{cid:03}-{len(selected)}-log.md",
            mime="text/markdown",
            type="primary",
            icon=":material/download:",
            width="stretch",
        ):
            rev.register_export(db, c, body)
        if st.button("Quay lại điều tra", width="stretch"):
            go("Điều tra", cid)
    with right, card("preview"):
        section("Xem trước", chip(str(len(selected)) + " sự kiện"))
        preview = re.sub(r"(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)(?:\.\d+)?Z", r"\1 \2", body)
        st.markdown(re.sub(r"(?m)^#", "###", preview))


def errors(data):
    with card("signal"):
        section("Cửa sổ dương theo ngày", chip("Ngày 13–30", "blue"))
        block(
            '<div class="mute"><span style="color:#017565">● Phát hiện</span> &nbsp; <span style="color:#996023">● Bỏ sót</span></div>'
        )
        top = max(1, max(r["hybrid"]["tp"] + r["hybrid"]["fn"] for r in data["daily"]))
        bars = []
        for day in data["daily"]:
            d = day["day"]
            ok = day["hybrid"]["tp"]
            miss = day["hybrid"]["fn"]
            bars.append(
                f'<div style="flex:1;text-align:center;min-width:23px" title="Ngày {d} · {ok} phát hiện, {miss} bỏ sót"><div style="font-size:13px;font-weight:600">{ok + miss or "·"}</div><div style="background:#edbd78;height:{140 * miss / top:.2f}px;border-radius:4px 4px 0 0"></div><div style="background:#087568;height:{140 * ok / top:.2f}px"></div><div class="mini" style="border-top:1px solid #b7c6d4;padding-top:4px">{d}</div></div>'
            )
        block(
            '<div style="overflow:auto;display:flex;align-items:flex-end;gap:7px">'
            + "".join(bars)
            + "</div>"
        )
        day = st.select_slider("Xem chi tiết ngày", options=[r["day"] for r in data["daily"]])
        daily = next(r for r in data["daily"] if r["day"] == day)
        m = daily["hybrid"]
        st.caption(
            f"Ngày {day} · {number(daily['hosts'])} máy · {m['tp']} phát hiện · {m['fn']} bỏ sót · {number(m['fp'])} cảnh báo nền"
        )
    audit = ROOT / "results/audit.json"
    diag = ROOT / "results/diagnostics.json"
    if not (audit.exists() and diag.exists()):
        return
    a = json.loads(audit.read_text(encoding="utf8"))
    if a["model"] != data["model_hash"]:
        return
    g = json.loads(diag.read_text(encoding="utf8"))
    with card("analysis"):
        section("Vì sao bị bỏ sót?")
        note(
            "Quy tắc cần ít nhất 10 lần thất bại",
            f"{g['under_10']}/{g['n']} cửa sổ dương ở dưới mức này. Trong đó, {g['zero_fail']} cửa sổ không có lần xác thực thất bại.",
            True,
        )
        st.caption(
            f"{g['fewer5']} cửa sổ có tối đa 5 sự kiện · {g['top_host']}/{g['n']} thuộc cùng một máy"
        )
        section(f"Nếu chỉ xem {a['daily_limit']} cảnh báo mỗi ngày")
        table(
            ["Phương pháp", "Đã xem", "Trùng nhãn dương"],
            [
                [label, a["budget"][k]["reviewed"], a["budget"][k]["hits"]]
                for k, label in zip(
                    ("rules", "ml", "hybrid"), ("Quy tắc", "Isolation Forest", "Kết hợp")
                )
            ],
        )


def study(data):
    title(
        "LANL 2015",
        "Quy tắc và mô hình",
        "Xác thực theo máy · 5 phút",
        chip("Isolation Forest", "green"),
    )
    if not data:
        note(
            "Chưa có kết quả đánh giá",
            "Kiểm tra tệp results/evaluation.json.",
        )
        return
    metrics = data["metrics"]
    hybrid = metrics["hybrid"]
    stats(
        ("Cửa sổ kiểm thử", number(hybrid["n"])),
        ("Có nhãn Red Team", number(hybrid["tp"] + hybrid["fn"])),
        ("ML tìm thêm", number(data["extra"]["gained"]), "green"),
        ("Cảnh báo nền thêm", number(data["extra"]["load"])),
    )
    tab = st.segmented_control(
        "Chế độ",
        ["So sánh", "Sai số", "Chọn ngưỡng", "Trường hợp cụ thể", "Dữ liệu", "Thử mô hình"],
        default="So sánh",
        label_visibility="collapsed",
        width="stretch",
    )
    names = {"rules": "Quy tắc", "ml": "Isolation Forest", "hybrid": "Kết hợp"}
    if tab == "Sai số":
        errors(data)
    elif tab == "Thử mô hình":
        from .scoring_ui import scoring

        scoring(data)
    elif tab == "Chọn ngưỡng":
        with card("val"):
            section("Hiệu chỉnh · Ngày 9–12")
            table(
                ["Phân vị", "Ngưỡng", "Recall", "Nền / 1.000", "Trạng thái"],
                [
                    [
                        pct(v["q"]),
                        f"{v['threshold']:.6f}",
                        pct(v["recall"]),
                        f"{v['fpr'] * 1000:.5f}",
                        "Đã chọn"
                        if v["threshold"] == data["threshold"]
                        else ("Vượt mức" if v["fpr"] > 0.005 else "Đạt"),
                    ]
                    for v in data["validation"]
                ],
            )
            note(
                "Tối đa 5 cảnh báo trên 1.000 cửa sổ nền",
                "Ưu tiên Recall, sau đó giảm cảnh báo nền.",
            )
            st.caption("Điểm bất thường không phải xác suất tấn công.")
    elif tab == "Trường hợp cụ thể":
        labels = {
            "added": "ML tìm thêm",
            "missed": "Cả hai bỏ sót",
            "background": "Cảnh báo trên nền",
            "rule_only": "Chỉ quy tắc phát hiện",
            "both": "Cả hai phát hiện",
        }
        k = st.selectbox(
            "Nhóm", [k for k, v in data["samples"].items() if v], format_func=labels.get
        )
        pool = data["samples"][k]
        v = st.selectbox(
            "Ví dụ",
            pool,
            format_func=lambda x: f"Ngày {x['day']} · C{x['host']} · Cửa sổ {x['window']}",
        )
        with card("sample"):
            section(
                f"Máy C{v['host']}",
                chip("Có nhãn Red Team" if v["label"] else "Nền tham chiếu"),
            )
            details(
                [
                    ("Điểm bất thường", round(v["score"], 6)),
                    ("Ngưỡng", round(data["threshold"], 6)),
                    ("Quy tắc", "Có" if v["rule"] else "Không"),
                    ("Mô hình", "Có" if v["ml"] else "Không"),
                ]
            )
            table(
                ["Đặc trưng", "Giá trị", "Trung vị", "P95"],
                [
                    [k, round(x, 3), round(m, 3), round(p, 3)]
                    for k, x, m, p in zip(data["feature_names"], v["values"], *data["reference"])
                ],
            )
            st.caption("Tham chiếu từ tập học.")
    elif tab == "Dữ liệu":
        with card("split"):
            section("Phân chia theo thời gian")
            table(
                ["Giai đoạn", "Sự kiện", "Cửa sổ", "Đủ điều kiện", "Dương"],
                [
                    [label]
                    + [
                        number(sum(r[f] for r in data["days"][i:j]))
                        for f in ("events", "windows", "used", "positive")
                    ]
                    for i, j, label in [
                        (0, 8, "Học · 1–8"),
                        (8, 12, "Hiệu chỉnh · 9–12"),
                        (12, 30, "Kiểm thử · 13–30"),
                    ]
                ],
            )
            details(
                [
                    ("Mẫu nền huấn luyện", number(data["train"])),
                    ("Dòng nhãn ghép được", f"{data['matched']} / {data['tags']}"),
                    ("Khớp nhiều dòng", data["multiple"]),
                    ("Phiên vượt ranh giới", number(data["sessions"])),
                    ("Thời gian học", str(data["fit_seconds"]) + " giây"),
                    ("scikit-learn", data["sklearn"]),
                ]
            )
            st.caption(
                "Ngày 30 là ngày cuối có nhãn dương. Thời gian trong LANL là thời gian tương đối."
            )
    else:
        with card("overall"):
            section("Kết quả kiểm thử", chip("Ngày 13–30", "blue"))
            table(
                ["Phương pháp", "Precision", "Recall", "F1", "FPR nền"],
                [
                    [name] + [pct(metrics[k][m]) for m in ("precision", "recall", "f1", "fpr")]
                    for k, name in names.items()
                ],
            )
            st.caption("FP tính trên các cửa sổ chưa có nhãn dương.")
        with card("matrix"):
            section("Ma trận nhầm lẫn")
            table(
                ["Phương pháp", "TP", "FP", "FN", "TN"],
                [
                    [name] + [number(metrics[k][m]) for m in ("tp", "fp", "fn", "tn")]
                    for k, name in names.items()
                ],
            )
            st.caption(
                "Quy tắc cần ≥10 lần xác thực thất bại trên ≥3 máy đích. Kết hợp lấy cảnh báo từ cả hai nguồn, bỏ trùng."
            )
        st.download_button(
            "Tải kết quả JSON",
            json.dumps(data, ensure_ascii=False, indent=2),
            file_name="LANL-evaluation.json",
            mime="application/json",
        )
