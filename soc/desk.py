"""Case preview shared by the queue and the alert detail view."""

import json

import streamlit as st

from . import cases, review
from .db import rows
from .intake import LEVELS
from .ui import S, block, card, chip, go, h, level, section, table, title


def assessment(alert):
    if alert["score"] is not None:
        return f"{alert['score']}/100"
    return {
        "restricted": "Hạn chế tra cứu",
        "no_ioc": "Không có IOC",
        None: "Chưa bổ sung",
        "unavailable": "Chưa có dữ liệu",
        "unknown": "Chưa rõ",
    }.get(alert["state"], "Chưa có điểm")


def alert_rows(alerts, events):
    tags = {e["ref"]: review.tag(e) for e in events}
    return [
        [
            ", ".join(sorted(tags[r] for r in a["refs"].split(",") if r in tags)),
            a["techniques"] or "—",
            LEVELS[a["level"]],
            assessment(a),
            LEVELS[a["priority"]] if a["priority"] is not None else "—",
        ]
        for a in alerts
    ]


def alert_view(alerts, events):
    with card("rules"):
        section("Đối chiếu cảnh báo", chip(f"{len(alerts)} cảnh báo"))
        table(
            ["Mã log", "ATT&CK", "Mức gốc", "IOC", "Ưu tiên sau đối chiếu"],
            alert_rows(alerts, events),
        )
    for alert, fields in zip(alerts, alert_rows(alerts, events), strict=True):
        with st.expander(f"{fields[0]}  ·  {alert['title']}"):
            st.text(f"Rule ID  {alert['rule']}\nAlert ID  {alert['ref']}")
            if alert["coverage"]:
                coverage = json.loads(alert["coverage"])
                if (
                    isinstance(coverage, list)
                    and len(coverage) == 2
                    and all(type(v) is int for v in coverage)
                    and coverage[1]
                ):
                    st.caption(f"Nguồn phản hồi  {coverage[0]}/{coverage[1]}")
            if alert["reasons"]:
                for reason in json.loads(alert["reasons"]):
                    st.text(str(reason))


def event_list(events):
    lines = []
    for ev in events:
        ref = review.tag(ev)
        style = "context" if ev["role"] == "context" else "main"
        lines.append(
            f'<div class="moment {style}"><time>{h(ev["stamp"][11:19])}</time>'
            f'<span class="mark"></span><span class="eid">{h(ref)}</span>'
            f'<span class="description">{h(ev["description"])}</span><code>{int(ev["code"])}</code></div>'
        )
    return '<div class="track">' + "".join(lines) + "</div>"


def preview(db, c):
    cid = c["id"]
    events = [e for e in cases.timeline(db, c) if e["role"] != "weak"]
    alerts = cases.alerts(db, cid)
    left, right = st.columns([1.36, 1], gap="medium")
    with left, card("sequence"):
        section(f"Diễn biến HS-{cid:03}", chip("UTC"))
        block(event_list(events[:7]))
        pairs = cases.task_pairs(events)
        if pairs:
            a, b = pairs[0]
            block(
                f'<div class="trace"><b>{review.tag(a)} → {review.tag(b)}</b> &nbsp; {h(a["task"])} · tạo rồi xóa sau {(b["tick"] - a["tick"]) / 1e9:g} giây</div>'
            )
        if len(events) > 7:
            st.caption(f"Còn {len(events) - 7} sự kiện trong hồ sơ")
    with right, card("join"):
        section("Cảnh báo và IOC")
        table(
            ["Mã log", "ATT&CK", "Mức gốc", "IOC"], [r[:4] for r in alert_rows(alerts, events)[:6]]
        )
        linked = sum(a["state"] is not None for a in alerts)
        if 0 < linked < len(alerts):
            st.caption(f"Còn {len(alerts) - linked} cảnh báo chưa đối chiếu IOC.")
        if len(alerts) > 6:
            st.caption(f"Còn {len(alerts) - 6} cảnh báo")
        findings = review.findings(db, c)
        if findings:
            accepted = sum(x["state"] == "accepted" for x in findings)
            pending = sum(x["state"] == "pending" for x in findings)
            st.caption(f"{accepted} nhận định đã duyệt · {pending} chờ duyệt")


def queue(db, cs, batch):
    totals = rows(
        db,
        """SELECT count(*) AS n
                        FROM events WHERE batch=?""",
        batch["id"],
    )[0]
    n = sum(c["n"] for c in cs)
    ioc = rows(
        db,
        "SELECT count(*) AS linked,count(score) AS scored FROM assessments WHERE analysis=?",
        S.run,
    )[0]
    title(
        "",
        "Hàng đợi điều tra",
        "",
        chip("Windows mẫu" if batch["synthetic"] else "Windows", "blue"),
    )
    counts = [
        ("Sự kiện", totals["n"]),
        ("Cảnh báo", n),
        ("Hồ sơ", len(cs)),
        ("Ưu tiên cao", sum(c["priority"] >= 3 and c["status"] != cases.CLOSED for c in cs)),
        ("Có điểm IOC", f"{ioc['scored']}/{n}" if ioc["linked"] else "—"),
    ]
    block(
        '<div class="counts">'
        + "".join(
            f"<div><span>{name}</span><strong>{value}</strong></div>" for name, value in counts
        )
        + "</div>"
    )
    a, b, d = st.columns([2, 1, 1])
    query = (
        a.text_input(
            "Tìm hồ sơ",
            placeholder="Mã hồ sơ, máy, sự kiện…",
            label_visibility="collapsed",
            key="search" + S.run,
        )
        .casefold()
        .strip()
    )
    state = b.selectbox(
        "Trạng thái",
        ["Mọi trạng thái", "Mới", cases.OPEN, cases.REVIEW, cases.CLOSED, "Chưa có người nhận"],
        label_visibility="collapsed",
    )
    priority = d.selectbox(
        "Ưu tiên", ["Mọi ưu tiên", *reversed(LEVELS)], label_visibility="collapsed"
    )
    matches = None
    if query:
        matches = {
            row["cid"]
            for row in rows(
                db,
                """SELECT DISTINCT ce.cid FROM case_events ce
           JOIN cases c ON c.id=ce.cid AND c.revision=ce.revision
           JOIN events e ON e.ref=ce.event AND e.batch=ce.batch
           WHERE ce.analysis=? AND ce.role!='weak' AND
           instr(casefold(e.host||' '||e.code||' '||e.description||' '||coalesce(e.actor,'')||' '||coalesce(e.session,'')),?)>0""",
                S.run,
                query,
            )
        }
    shown = [
        c
        for c in cs
        if (
            state in ("Mọi trạng thái", c["status"])
            or state == "Chưa có người nhận"
            and not c["owner"]
        )
        and priority in ("Mọi ưu tiên", LEVELS[c["priority"]])
        and (
            matches is None
            or c["id"] in matches
            or query in f"hs-{c['id']:03} {c['owner']}".casefold()
        )
    ]
    if not shown:
        st.info("Không có hồ sơ phù hợp.")
        return
    start = 0
    if len(shown) > 10:
        page = st.selectbox("Trang", range(1, 1 + (len(shown) + 9) // 10))
        start = 10 * (page - 1)
    visible = shown[start : start + 10]
    active = next((c for c in visible if c["id"] == S.get("cid")), visible[0])
    with card("queue"):
        widths = [1.05, 3.5, 1.25, 1.5, 1.05]
        header = st.columns(widths)
        for col, label in zip(
            header, ["Hồ sơ", "Cảnh báo đầu tiên", "Ưu tiên", "Trạng thái", ""], strict=True
        ):
            with col:
                block(f'<div class="colhead">{label}</div>')
        for c in visible:
            cid = c["id"]
            with st.container(key=f"caseRow{cid}"):
                pick, info, sev, status, action = st.columns(widths, vertical_alignment="center")
                if pick.button(
                    f"HS-{cid:03}",
                    key=f"peek{cid}",
                    type="primary" if c == active else "secondary",
                    width="stretch",
                ):
                    S.cid = cid
                    st.rerun()
                with info:
                    block(
                        f'<div class="case-name">{h(c["description"])}</div><div class="mini">{h(c["host"])} · {h(c["stamp"][11:19])} UTC · {c["n"]} cảnh báo</div>'
                    )
                with sev:
                    block(level(c["priority"]))
                with status:
                    block(
                        chip(c["status"], "green" if c["status"] == cases.CLOSED else "blue")
                        + (f'<div class="mini">{h(c["owner"])}</div>' if c["owner"] else "")
                    )
                if action.button(
                    "Mở", key=f"open{cid}", icon=":material/arrow_forward:", width="stretch"
                ):
                    go("Điều tra", cid)
    preview(db, active)
