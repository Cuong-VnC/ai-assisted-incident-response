"""Evidence-limited drafts. No log commands, identifiers or user prose go to Gemini."""

import html
import json
import os
import re

import jsonschema
import requests

from .cases import CLOSED, MERGED, audit, guard, task_pairs, timeline
from .db import one, rows, sha
from .intake import LEVELS, check

KINDS = ["Dữ kiện", "Giả thuyết", "Cần xác minh", "Mô phỏng"]
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
INSTRUCTION = "Viết tiếng Việt cho chuyên viên SOC. Chỉ dựa trên sự kiện đã cho. Mỗi mục có mã bằng chứng. Tách dữ kiện và giả thuyết, không quy kết tấn công. Chỉ đề xuất kiểm tra thủ công. Không tạo lệnh, URL hoặc chỉ dẫn thực thi. Giới hạn 5 mục."
SCHEMA = {
    "type": "array",
    "minItems": 1,
    "maxItems": 5,
    "items": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": KINDS[:3]},
            "body": {"type": "string", "minLength": 1, "maxLength": 500},
            "refs": {
                "type": "array",
                "minItems": 1,
                "maxItems": 8,
                "items": {"type": "string", "pattern": "^E[1-9][0-9]*$"},
            },
        },
        "required": ["kind", "body", "refs"],
        "additionalProperties": False,
    },
}


def tag(e):
    return "E" + str(e["seq"])


def evidence(db, c):
    return {tag(e): e for e in timeline(db, c) if e["role"] != "weak"}


def package(db, c):
    records = list(evidence(db, c).values())
    check(0 < len(records) <= 60, "Phạm vi gửi cần từ 1 tới 60 sự kiện.")
    start = records[0]["tick"]
    data = [
        dict(
            ref=tag(e),
            event_id=e["code"],
            seconds=round((e["tick"] - start) / 1e9, 6),
            type=e["description"],
            machine=e["host"],
            session=e["session"],
            task=e["task"],
            role=e["role"],
        )
        for e in records
    ]
    return {
        "contents": [
            {
                "parts": [
                    {"text": INSTRUCTION},
                    {"text": json.dumps(data, ensure_ascii=False)},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": SCHEMA,
        },
    }


def fingerprint(c, payload):
    return sha(
        json.dumps([c["id"], c["revision"], c["version"], MODEL, payload], sort_keys=True).encode()
    )


def ask(db, c, approved_digest):
    check(c["status"] not in (CLOSED, MERGED), "Hồ sơ đã đóng.")
    current = one(db, "SELECT * FROM cases WHERE id=?", c["id"])
    payload = package(db, current)
    check(
        approved_digest and fingerprint(current, payload) == approved_digest,
        "Cần duyệt lại nội dung gửi.",
    )
    key = os.getenv("GEMINI_API_KEY")
    check(
        key and re.fullmatch(r"gemini-[a-z0-9.-]+", MODEL),
        "Thiếu khóa hoặc tên mô hình không hợp lệ.",
    )
    try:
        response = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + MODEL
            + ":generateContent",
            json=payload,
            headers={"x-goog-api-key": key},
            allow_redirects=False,
            timeout=(5, 30),
        )
        if response.status_code != 200 or len(response.content) > 128000:
            raise ValueError
        text = response.json()["candidates"][0]["content"]["parts"][-1]["text"]
        data = json.loads(text)
        jsonschema.validate(data, SCHEMA)
        allowed = evidence(db, current)
        for item in data:
            if (
                not set(item["refs"]) <= allowed.keys()
                or not item["body"].strip()
                or re.search(r"https?://|<[^>]*>|\x60", item["body"], re.IGNORECASE)
            ):
                raise ValueError
        return data
    except (
        requests.RequestException,
        ValueError,
        IndexError,
        TypeError,
        KeyError,
        jsonschema.ValidationError,
    ):
        raise ValueError(
            "Gemini không phản hồi hợp lệ. Vẫn có thể lập báo cáo ngoại tuyến."
        ) from None


def drafts(db, c):
    data = list(evidence(db, c).values())
    out = []
    for left, right in task_pairs(data):
        delta = (right["tick"] - left["tick"]) / 1e9
        ids = [tag(left), tag(right)]
        out.extend(
            [
                dict(
                    kind=KINDS[0],
                    body=f"Tác vụ {left['task']} được tạo rồi bị xóa sau {delta:g} giây.",
                    refs=ids,
                ),
                dict(
                    kind=KINDS[2],
                    body="Đối chiếu lịch sử chạy tác vụ với phiếu thay đổi.",
                    refs=ids,
                ),
            ]
        )
    e = next(ev for ev in data if ev["role"] == "main")
    out.append(
        dict(
            kind=KINDS[0],
            body=f"{e['host']} ghi nhận sự kiện “{e['description']}” lúc {e['stamp'][11:19]} UTC.",
            refs=[tag(e)],
        )
    )
    if not task_pairs(data):
        out.append(
            dict(
                kind=KINDS[2],
                body="Đối chiếu với lịch bảo trì, chủ thể và các thay đổi được phê duyệt trong cùng thời gian.",
                refs=[tag(e)],
            )
        )
    return out[:5]


def add(db, c, items, actor, source="Chuyên viên", token=""):
    with db:
        guard(db, c)
        check(c["status"] not in (CLOSED, MERGED), "Cần mở lại hồ sơ.")
        allowed = evidence(db, c)
        check(items, "Thiếu nhận định.")
        for r in items:
            check(
                r["kind"] in KINDS and r["body"].strip() and len(r["body"]) <= 1200,
                "Nội dung không hợp lệ.",
            )
            check(
                r["refs"] and set(r["refs"]) <= allowed.keys(),
                "Bằng chứng không thuộc hồ sơ.",
            )
            fid = db.execute(
                "INSERT INTO findings(cid,revision,kind,body,author,state,package) VALUES(?,?,?,?,?,'pending',?)",
                (c["id"], c["revision"], r["kind"], r["body"].strip(), source, token),
            ).lastrowid
            db.executemany(
                "INSERT INTO finding_events VALUES(?,?,?,?)",
                [(fid, c["id"], c["revision"], allowed[k]["ref"]) for k in sorted(set(r["refs"]))],
            )
        audit(db, c, actor, "Thêm nhận định", f"{len(items)} mục · {source}")


def findings(db, c):
    result = rows(
        db,
        "SELECT * FROM findings WHERE cid=? AND revision=? ORDER BY id",
        c["id"],
        c["revision"],
    )
    for r in result:
        r["refs"] = [
            x["event"]
            for x in rows(
                db,
                "SELECT event FROM finding_events WHERE fid=? ORDER BY event",
                r["id"],
            )
        ]
    return result


def review(db, c, fid, actor, approve, body):
    with db:
        guard(db, c)
        check(c["status"] not in (CLOSED, MERGED), "Cần mở lại hồ sơ.")
        f = one(
            db,
            "SELECT * FROM findings WHERE id=? AND cid=? AND revision=? AND state='pending'",
            fid,
            c["id"],
            c["revision"],
        )
        check(f and body.strip() and len(body) <= 1200, "Mục không hợp lệ hoặc đã xử lý.")
        state = "accepted" if approve else "rejected"
        edited = body != f["body"] and approve
        db.execute(
            "UPDATE findings SET state=?,body=? WHERE id=?",
            (state, body if approve else f["body"], fid),
        )
        audit(
            db,
            c,
            actor,
            "Duyệt" if approve else "Bác bỏ",
            f"Mục {fid} · {f['kind']}" + (" · Bản gốc " + f["body"] if edited else ""),
        )


def safe(value):
    s = " ".join(str(value).split())
    s = re.sub(r"(?i)\b(https?|ftp|file)://", r"\1[:]//", s)
    s = re.sub(r"\.(?=[a-zA-Z])", "[.]", s)
    return re.sub(r"([\\\x60*\[\]()_!|#>~])", r"\\\1", html.escape(s))


def report(db, c, selected, include_decision=False):
    allowed = evidence(db, c)
    check(
        len(selected) == len(set(selected))
        and 1 <= len(selected) <= 3
        and set(selected) <= allowed.keys(),
        "Chọn một tới ba sự kiện phù hợp.",
    )
    selected = sorted(selected, key=lambda x: allowed[x]["tick"])
    events = [allowed[x] for x in selected]
    labels = {e["ref"]: tag(e) for e in events}
    lines = [
        f"# Hồ sơ HS-{c['id']:03d} · Phiên bản {c['revision']}",
        "",
        "Nhật ký Windows mẫu" if c["synthetic"] else "Nhật ký Windows",
        "",
        f"Ưu tiên {LEVELS[c['priority']].lower()} · {c['status']}",
        "",
        "## Diễn biến",
        "",
        "| Mã | Thời điểm (UTC) | Máy | Event ID | Sự kiện |",
        "|---|---|---|---:|---|",
    ]
    for e in events:
        task = f" · {e['task']}" if e["task"] else ""
        lines.append(
            f"| {tag(e)} | {e['stamp']} | {e['host']} | {e['code']} | {e['description']}{task} |"
        )
    items = [
        f for f in findings(db, c) if f["state"] == "accepted" and set(f["refs"]) <= labels.keys()
    ]
    for kind in KINDS:
        group = [f for f in items if f["kind"] == kind]
        if group:
            lines += ["", "## " + kind, ""]
            for f in group:
                lines.append(
                    "- "
                    + safe(f["body"])
                    + " ("
                    + ", ".join(sorted(labels[r] for r in f["refs"]))
                    + ")"
                )
    if include_decision and c["status"] == CLOSED:
        lines += [
            "",
            "## Quyết định của chuyên viên",
            "",
            safe(c["disposition"]),
            "",
            safe(c["reason"]),
            "",
            safe(c["followup"]),
        ]
    lines += ["", "## Bằng chứng", ""] + [f"- {k} · {v}" for v, k in labels.items()]
    if any(item["kind"] == "Mô phỏng" for item in items):
        lines += ["", "Phương án chưa thực thi."]
    lines.append("")
    return "\n".join(lines)


def register_export(db, c, body):
    with db:
        check(
            one(db, "SELECT version FROM cases WHERE id=?", c["id"])["version"] == c["version"],
            "Tải lại trước khi xuất.",
        )
        db.execute(
            "INSERT OR IGNORE INTO exports(cid,revision,digest) VALUES(?,?,?)",
            (c["id"], c["revision"], sha(body.encode())),
        )
