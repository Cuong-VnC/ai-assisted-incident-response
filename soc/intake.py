"""Validate the full evidence chain before any transaction."""

import calendar
import datetime
import hashlib
import json
import re

import jsonschema

from .db import ROOT, one, sha

LEVELS = ["Thông tin", "Thấp", "Trung bình", "Cao", "Khẩn cấp"]
CODES = ["informational", "low", "medium", "high", "critical"]
POLICY = "session-15-v1"
SCHEMA = json.loads((ROOT / "schema/alerts.schema.json").read_text(encoding="utf8"))


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def tick(stamp):
    m = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z", stamp)
    check(m, "Thời gian phải ở dạng UTC.")
    t = calendar.timegm(datetime.datetime.fromisoformat(m[1]).timetuple()) * 10**9 + int(
        (m[2] or "").ljust(9, "0")
    )
    check(0 <= t < 2**63, "Mốc thời gian ngoài phạm vi.")
    return t


def from_path(folder, extra=None):
    data = {
        name: (folder / name).read_bytes()
        for name in ("manifest.json", "events.json", "alerts.json")
    }
    if extra:
        data["enriched_alerts.json"] = extra.read_bytes()
    return data


def demo():
    p = ROOT / "examples/demo"
    return from_path(p, p / "enriched_alerts.json")


def describe(e):
    k = e["event_id"]
    ch = e["channel"].lower()
    p = e["provider"].lower()
    if ch == "security" and p in (
        "microsoft-windows-security-auditing",
        "microsoft-windows-eventlog",
    ):
        return {
            1102: "Xóa nhật ký bảo mật",
            4698: "Tạo tác vụ theo lịch",
            4699: "Xóa tác vụ theo lịch",
            4720: "Tạo tài khoản",
            4624: "Đăng nhập thành công",
            4625: "Đăng nhập thất bại",
            4634: "Kết thúc phiên",
            4663: "Truy cập đối tượng",
            5156: "Cho phép kết nối",
        }.get(k, "Sự kiện bảo mật")
    if k == 4104 and "powershell" in ch and p == "microsoft-windows-powershell":
        return "Ghi nhận nội dung PowerShell"
    if "sysmon" in ch and p == "microsoft-windows-sysmon":
        return {
            13: "Thay đổi giá trị Registry",
            1: "Tạo tiến trình",
            3: "Kết nối mạng",
        }.get(k, "Sự kiện Sysmon")
    return "Sự kiện Windows"


def source_set(s):
    result = {(x["source_id"], x["sha256"].lower(), x["synthetic"]) for x in s}
    check(len(result) == len({x[0] for x in result}) == len(s), "Trùng mã nguồn dữ liệu.")
    return result


def validate(files):
    check(
        set(files) <= set(["manifest.json", "events.json", "alerts.json", "enriched_alerts.json"]),
        "Tên tệp không hợp lệ.",
    )
    check(
        all(len(x) <= 40 * 1024**2 for x in files.values()),
        "Giới hạn mỗi tệp là 40 MiB.",
    )
    docs = {k: json.loads(v.decode("utf-8-sig")) for k, v in files.items()}
    m, ev, a = (docs[n] for n in ("manifest.json", "events.json", "alerts.json"))
    try:
        jsonschema.Draft202012Validator(
            SCHEMA, format_checker=jsonschema.FormatChecker()
        ).validate(a)
    except jsonschema.ValidationError as exc:
        raise ValueError("Cấu trúc alerts.json không hợp lệ tại " + exc.json_path) from None
    check(
        m["schema_version"] == ev["schema_version"] == "1.0"
        and m["state"] == "complete"
        and m["run_id"] == a["run_id"],
        "Sai phiên bản hoặc mã lần chạy.",
    )
    for k in ("alerts.json", "events.json"):
        check(sha(files[k]) == m["artifacts"][k].lower(), "Sai SHA-256 của " + k)
    sources = source_set(a["sources"])
    check(sources == source_set(m["sources"]), "Nguồn trong manifest không khớp.")
    events = ev["events"]
    alerts = a["alerts"]
    check(
        len(events) == m["event_count"] > 0 and len(alerts) == m["alert_count"],
        "Số lượng không khớp.",
    )
    index = {}
    for e in events:
        ref = e["evidence_id"]
        check(
            ref not in index and re.fullmatch("ev-[a-f0-9]{24}", ref),
            "Trùng hoặc sai mã bằng chứng.",
        )
        check(
            (e["source_id"], e["source_sha256"], e["synthetic"]) in sources,
            "Bằng chứng thuộc nguồn khác.",
        )
        check(
            isinstance(e["event_id"], int)
            and isinstance(e["record_id"], int)
            and e["host"]
            and e["channel"]
            and e["provider"],
            "Sự kiện thiếu trường.",
        )
        e["tick"] = tick(e["timestamp"])
        index[ref] = e
    keys = {}
    for r in alerts:
        key = r["alert_id"]
        check(
            key not in keys and all(x in index for x in r["evidence_ids"]),
            "Trùng cảnh báo hoặc thiếu bằng chứng.",
        )
        t = tick(r["timestamp"])
        check(
            any(
                (
                    index[x]["tick"],
                    index[x]["host"],
                    index[x]["event_id"],
                    index[x]["synthetic"],
                )
                == (t, r["host"], r["event_id"], r["synthetic"])
                for x in r["evidence_ids"]
            ),
            "Cảnh báo không khớp thời gian hoặc nguồn.",
        )
        keys[key] = r
    extra = docs.get("enriched_alerts.json")
    if "enriched_alerts.json" in docs:
        check(
            extra
            and (
                extra["schema_version"],
                extra["source_schema_version"],
                extra["origin"],
                extra["run_status"],
            )
            == ("enriched-1.0", "1.0", "project1", "complete"),
            "Tệp đánh giá IOC chưa hoàn tất hoặc sai phiên bản.",
        )
        check(
            extra["source_run_id"] == a["run_id"] and source_set(extra["sources"]) == sources,
            "Tệp đánh giá IOC thuộc lần chạy hoặc nguồn dữ liệu khác.",
        )
        ids = {r["alert_id"] for r in extra["alerts"]}
        check(
            len(ids) == extra["count"] == len(extra["alerts"])
            and ids <= keys.keys()
            and (extra["scope"] == "filtered" or (extra["scope"] == "all" and ids == keys.keys())),
            "Danh sách cảnh báo trong tệp IOC không khớp với alerts.json.",
        )
        for r in extra["alerts"]:
            a0 = keys[r["alert_id"]]
            check(
                all(
                    r[k] == a0[k]
                    for k in ("event_id", "rule_id", "timestamp", "synthetic", "level")
                )
                and sorted(r["evidence_ids"]) == sorted(a0["evidence_ids"]),
                "Thông tin cảnh báo hoặc bằng chứng trong tệp IOC không khớp.",
            )
            score = r["assessment"]["score"]
            check(
                (score is None or (type(score) is int and 0 <= score <= 100))
                and r["suggested_priority"] in CODES,
                "Điểm hoặc mức ưu tiên sai.",
            )
    return m, events, alerts, extra


def identify(files):
    b = sha(b"".join(hashlib.sha256(files[n]).digest() for n in ("events.json", "alerts.json")))
    run = sha((b + sha(files.get("enriched_alerts.json", b"")) + POLICY).encode())
    return b, run


def ingest(db, files):
    m, events, alerts, extra = validate(files)
    batch, run = identify(files)
    if one(db, "SELECT id FROM analyses WHERE id=?", run):
        return run
    aliases = {}

    def anon(s, kind):
        if not s or str(s).strip().lower() in ("-", "?", "0", "0x0", "unknown"):
            return None
        key = (kind, str(s).strip().lower())
        if key not in aliases:
            aliases[key] = kind + f"{sum(k[0] == kind for k in aliases) + 1:02}"
        return aliases[key]

    with db:
        if not one(db, "SELECT id FROM batches WHERE id=?", batch):
            db.execute(
                "INSERT INTO batches(id,run_ref,synthetic) VALUES(?,?,?)",
                (batch, m["run_id"], int(any(x["synthetic"] for x in events))),
            )
            for i, e in enumerate(sorted(events, key=lambda x: (x["tick"], x["evidence_id"])), 1):
                sid = e.get("user_sid")
                session = e.get("logon_id")
                if str(sid).upper() in ("S-1-5-18", "S-1-5-19", "S-1-5-20") or str(
                    session
                ).lower() in ("0x3e7", "0x3e4", "0x3e5", "999", "996", "997"):
                    session = None
                task = anon((e.get("data") or {}).get("TaskName"), "T")
                db.execute(
                    "INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        batch,
                        e["evidence_id"],
                        i,
                        e["tick"],
                        e["timestamp"],
                        anon(e["host"], "PC-"),
                        anon(sid, "U"),
                        anon(session, "S"),
                        e["channel"],
                        e["provider"],
                        e["event_id"],
                        str(e["record_id"]),
                        task,
                        describe(e),
                    ),
                )
            for a in alerts:
                db.execute(
                    "INSERT INTO alerts VALUES(?,?,?,?,?,?,?)",
                    (
                        batch,
                        a["alert_id"],
                        a["rule_id"],
                        a["rule_title"][:240],
                        CODES.index(a["level"]),
                        tick(a["timestamp"]),
                        ", ".join(a["attack_techniques"]),
                    ),
                )
                db.executemany(
                    "INSERT INTO alert_events VALUES(?,?,?)",
                    [(batch, a["alert_id"], x) for x in a["evidence_ids"]],
                )
        db.executemany(
            "INSERT OR IGNORE INTO artifacts VALUES(?,?,?)",
            [(batch, name, sha(data)) for name, data in files.items()],
        )
        db.execute("INSERT INTO analyses(id,batch,policy) VALUES(?,?,?)", (run, batch, POLICY))
        if extra:
            db.execute(
                "INSERT INTO enrichments VALUES(?,?,?,?,?,?)",
                (
                    run,
                    extra["mode"],
                    extra["scope"],
                    extra["policy_version"],
                    extra["generated_at"],
                    extra["enrichment_run_id"],
                ),
            )
            for r in extra["alerts"]:
                v = r["assessment"]
                level = (
                    r["level"]
                    if extra["mode"] == "fixture" and not r["synthetic"]
                    else r["suggested_priority"]
                )
                db.execute(
                    "INSERT INTO assessments VALUES(?,?,?,?,?,?,?,?)",
                    (
                        run,
                        batch,
                        r["alert_id"],
                        v["score"],
                        v["state"],
                        json.dumps(v["coverage"]),
                        CODES.index(level),
                        json.dumps(v["reasons"], ensure_ascii=False),
                    ),
                )
        from .cases import correlate

        correlate(db, run, batch)
    return run
