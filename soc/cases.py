"""Correlation, manual ownership and immutable historical evidence links."""

from .db import one, rows
from .intake import LEVELS, check

MIN = 60 * 10**9
OPEN = "Đang điều tra"
REVIEW = "Chờ duyệt"
CLOSED = "Đã đóng"
MERGED = "Đã ghép"
VERDICTS = [
    "Hoạt động hợp lệ",
    "Cảnh báo sai",
    "Đáng ngờ, cần chuyển cấp",
    "Sự cố đã xác nhận",
    "Chưa đủ bằng chứng",
]
TRANSITIONS = {
    "Mới": [OPEN],
    OPEN: [REVIEW],
    REVIEW: [OPEN, CLOSED],
    CLOSED: [OPEN],
    MERGED: [],
}


def case(db, cid):
    r = one(
        db,
        """SELECT c.*,b.run_ref,b.synthetic FROM cases c JOIN batches b ON b.id=c.batch WHERE c.id=?""",
        cid,
    )
    check(r, "Không tìm thấy hồ sơ.")
    return r


def timeline(db, c):
    return rows(
        db,
        """SELECT e.*,l.role FROM events e JOIN case_events l ON l.event=e.ref AND l.batch=e.batch
     WHERE l.cid=? AND l.revision=? ORDER BY e.tick,e.ref""",
        c["id"],
        c["revision"],
    )


def alerts(db, cid):
    return rows(
        db,
        """SELECT a.*,s.state,s.score,s.priority,s.coverage,s.reasons,
      (SELECT group_concat(z.event) FROM alert_events z WHERE z.batch=a.batch AND z.alert=a.ref) refs
      FROM case_alerts t JOIN alerts a ON t.batch=a.batch AND t.alert=a.ref
      LEFT JOIN assessments s ON s.analysis=t.analysis AND s.alert=t.alert WHERE t.cid=? ORDER BY a.tick,a.ref""",
        cid,
    )


def queue(db, run):
    return rows(
        db,
        """SELECT c.*,e.host,e.stamp,e.description,e.code,
      (SELECT count(*) FROM case_alerts z WHERE z.cid=c.id) AS n,
      (SELECT count(*) FROM case_events z WHERE z.cid=c.id AND z.revision=c.revision) AS n_events
      FROM cases c JOIN events e ON e.batch=c.batch AND e.ref=(
        SELECT x.ref FROM events x JOIN case_events z ON x.ref=z.event AND x.batch=z.batch
        WHERE z.cid=c.id AND z.revision=c.revision AND z.role='main' ORDER BY x.tick,x.ref LIMIT 1)
      WHERE c.analysis=? AND c.status!=? ORDER BY c.status=?,c.priority DESC,e.tick,c.id""",
        run,
        MERGED,
        CLOSED,
    )


def history(db, cid):
    return rows(db, "SELECT * FROM decisions WHERE cid=? ORDER BY id DESC", cid)


def audit(db, c, actor, action, why):
    check(actor.strip() and why.strip(), "Cần người thực hiện và lý do.")
    db.execute(
        "INSERT INTO decisions(cid,revision,actor,action,reason) VALUES(?,?,?,?,?)",
        (c["id"], c["revision"], actor.strip()[:80], action, why.strip()[:1500]),
    )


def new_case(db, run, batch, priority):
    return db.execute(
        "INSERT INTO cases(analysis,batch,priority) VALUES(?,?,?)",
        (run, batch, priority),
    ).lastrowid


def key(e):
    return (
        (e["host"], e["actor"], e["session"])
        if e["session"] and e["actor"] and e["host"]
        else None
    )


def boundaries(events):
    return [
        e
        for e in events
        if (e["code"] == 4634 and e["channel"].lower() == "security")
        or (e["code"] in (6005, 12) and e["channel"].lower() == "system")
    ]


def blocked(breaks, k, t1, t2):
    return any(
        t1 < x["tick"] <= t2 and x["host"] == k[0] and (x["code"] != 4634 or x["session"] == k[2])
        for x in breaks
    )


def link(db, c, events=None):
    aa = alerts(db, c["id"])
    refs = {k for a in aa for k in a["refs"].split(",")}
    if not refs:
        return
    if events is None:
        events = rows(db, "SELECT * FROM events WHERE batch=?", c["batch"])
    main = [e for e in events if e["ref"] in refs]
    breaks = boundaries(events)
    links = []
    for e in events:
        role = "main" if e["ref"] in refs else None
        k = key(e)
        if not role:
            for x in main:
                t, u = sorted([x["tick"], e["tick"]])
                if k and k == key(x) and u - t <= 5 * MIN and not blocked(breaks, k, t, u):
                    role = "context"
                    break
                if e["host"] and e["host"] == x["host"] and u - t <= 5 * MIN:
                    role = "weak"
        if role:
            links.append((c["id"], c["analysis"], c["batch"], c["revision"], e["ref"], role))
    db.executemany("INSERT INTO case_events VALUES(?,?,?,?,?,?)", links)


def correlate(db, run, batch):
    events = rows(db, "SELECT * FROM events WHERE batch=? ORDER BY tick,ref", batch)
    lookup = {e["ref"]: e for e in events}
    breaks = boundaries(events)
    aa = rows(
        db,
        """SELECT a.*,max(a.level,coalesce(r.priority,a.level)) AS rank
        FROM alerts a LEFT JOIN assessments r ON a.ref=r.alert AND r.analysis=?
        WHERE a.batch=? ORDER BY a.tick,a.ref""",
        run,
        batch,
    )
    groups = {}
    for a in aa:
        links = rows(
            db,
            "SELECT event FROM alert_events WHERE batch=? AND alert=?",
            batch,
            a["ref"],
        )
        keys = {key(lookup[x["event"]]) for x in links}
        k = next(iter(keys)) if len(keys) == 1 else None
        if k and k in groups:
            cid, start = groups[k]
            if a["tick"] - start >= 15 * MIN or blocked(breaks, k, start, a["tick"]):
                groups.pop(k)
        if not k or k not in groups:
            cid = new_case(db, run, batch, a["rank"])
            if k:
                groups[k] = (cid, a["tick"])
        db.execute("UPDATE cases SET priority=max(priority,?) WHERE id=?", (a["rank"], cid))
        db.execute("INSERT INTO case_alerts VALUES(?,?,?,?)", (run, batch, cid, a["ref"]))
    for c in rows(db, "SELECT * FROM cases WHERE analysis=?", run):
        link(db, c, events)
        audit(
            db,
            c,
            "Hệ thống",
            "Tạo hồ sơ",
            " · ".join(x["ref"] for x in alerts(db, c["id"])),
        )


def guard(db, c):
    cur = db.execute(
        "UPDATE cases SET version=version+1,updated=CURRENT_TIMESTAMP WHERE id=? AND version=? AND status!=?",
        (c["id"], c["version"], MERGED),
    )
    check(cur.rowcount == 1, "Hồ sơ vừa thay đổi. Hãy tải lại trước khi lưu.")


def decide(db, c, actor, to, reason, priority, verdict="", followup=""):
    with db:
        guard(db, c)
        check(0 <= priority < len(LEVELS), "Mức ưu tiên không hợp lệ.")
        check(
            to in TRANSITIONS[c["status"]] or (to == c["status"] == OPEN),
            "Không được chuyển sang trạng thái này.",
        )
        if to in (REVIEW, CLOSED):
            check(verdict in VERDICTS, "Chọn nhận định.")
            if verdict in (VERDICTS[2], VERDICTS[4]):
                check(
                    followup.strip(),
                    "Cần ghi bước tiếp theo và người nhận hoặc thời gian xem lại.",
                )
        if to == CLOSED:
            check(any(e["role"] == "main" for e in timeline(db, c)), "Thiếu bằng chứng.")
            check(
                not one(
                    db,
                    "SELECT id FROM findings WHERE cid=? AND revision=? AND state='pending'",
                    c["id"],
                    c["revision"],
                ),
                "Còn nội dung chưa duyệt.",
            )
        if c["status"] == CLOSED:
            # Keep past approvals on the closed revision only.
            db.execute("UPDATE cases SET revision=revision+1 WHERE id=?", (c["id"],))
            c = case(db, c["id"])
            link(db, c)
            verdict = followup = ""
        db.execute(
            """UPDATE cases SET status=?,priority=?,owner=?,disposition=?,reason=?,followup=? WHERE id=?""",
            (
                to,
                priority,
                actor.strip()[:80],
                verdict,
                reason.strip()[:1500],
                followup[:500],
                c["id"],
            ),
        )
        audit(
            db,
            c,
            actor,
            f"{c['status']} → {to} · {LEVELS[priority]}",
            " · ".join(x for x in (reason.strip(), verdict, followup.strip()) if x)
            if reason.strip()
            else "",
        )


def regroup(db, c, actor, why, move_to=None, selected=None):
    with db:
        check(c["status"] in ("Mới", OPEN), "Mở lại hồ sơ trước khi thay đổi.")
        guard(db, c)
        aa = {a["ref"] for a in alerts(db, c["id"])}
        if move_to:
            check(
                move_to["analysis"] == c["analysis"]
                and c["id"] != move_to["id"]
                and move_to["status"] in ("Mới", OPEN),
                "Hồ sơ đích không hợp lệ.",
            )
            guard(db, move_to)
            target = move_to["id"]
            selected = aa
        else:
            check(
                selected and set(selected) < aa,
                "Phải còn ít nhất một cảnh báo trong mỗi hồ sơ.",
            )
            target = new_case(db, c["analysis"], c["batch"], c["priority"])
        for ref in selected:
            db.execute(
                "UPDATE case_alerts SET cid=? WHERE analysis=? AND alert=?",
                (target, c["analysis"], ref),
            )
        for cid in (c["id"], target):
            left = alerts(db, cid)
            priority = max(
                [max(r["level"], r["priority"] or 0) for r in left],
                default=c["priority"],
            )
            db.execute(
                """UPDATE cases SET revision=revision+1,priority=?,status=?,disposition='',reason='',followup='',owner=? WHERE id=?""",
                (priority, OPEN if left else MERGED, actor[:80], cid),
            )
            updated = case(db, cid)
            link(db, updated)
            audit(
                db,
                updated,
                actor,
                f"Chuyển HS-{c['id']:03} → HS-{target:03} · " + ", ".join(sorted(selected)),
                why,
            )
    return target


def task_pairs(events):
    result = []
    for e in events:
        if e["role"] == "weak" or not e["task"] or not key(e) or e["code"] != 4699:
            continue
        matches = [
            x
            for x in events
            if x["role"] != "weak"
            and x["code"] == 4698
            and x["task"] == e["task"]
            and key(x) == key(e)
            and x["tick"] < e["tick"]
            and x["channel"] == e["channel"] == "Security"
        ]
        if len(matches) == 1:
            result.append((matches[0], e))
    return result
