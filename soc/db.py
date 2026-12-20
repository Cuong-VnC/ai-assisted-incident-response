import hashlib
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def connect(path=None):
    if not path:
        (ROOT / "local").mkdir(exist_ok=True)
        path = ROOT / "local/cases.sqlite"
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    db.executescript((ROOT / "schema/db.sql").read_text(encoding="utf8"))
    return db


def rows(db, sql, *params):
    return [dict(x) for x in db.execute(sql, params)]


def one(db, sql, *params):
    r = db.execute(sql, params).fetchone()
    return dict(r) if r is not None else None


def load_study(db):
    path = ROOT / "results/evaluation.json"
    if not path.exists():
        return None
    raw = path.read_bytes()
    data = json.loads(raw)
    eid = sha(raw)
    if one(db, "SELECT id FROM experiments WHERE id=?", eid):
        return data
    with db:
        dataset = data["preprocessing"]["sources"]["auth.txt.gz"]
        db.execute(
            "INSERT OR IGNORE INTO datasets VALUES (?,?,?)",
            (dataset, "LANL 2015", "https://csr.lanl.gov/data/cyber1/"),
        )
        db.execute(
            "INSERT OR IGNORE INTO models VALUES (?,?,?)",
            (
                data["model_hash"],
                dataset,
                json.dumps(
                    {
                        k: data[k]
                        for k in (
                            "feature_names",
                            "seed",
                            "train",
                            "sklearn",
                            "protocol_hash",
                        )
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        db.execute(
            "INSERT INTO experiments VALUES (?,?,?,?)",
            (eid, data["model_hash"], data["threshold"], json.dumps(data["metrics"])),
        )
        for group in data["samples"].values():
            for s in group:
                wid = f"{dataset}/{s['day']}/{s['window']}/{s['host']}"
                db.execute(
                    "INSERT OR IGNORE INTO windows VALUES (?,?,?,?,?,?)",
                    (
                        wid,
                        dataset,
                        s["day"],
                        s["host"],
                        s["window"],
                        json.dumps(s["values"]),
                    ),
                )
                db.execute("INSERT OR IGNORE INTO labels VALUES (?,?)", (wid, s["label"]))
                for method in ("rule", "ml", "hybrid"):
                    decision = (s["ml"] or s["rule"]) if method == "hybrid" else s[method]
                    db.execute(
                        "INSERT INTO predictions VALUES (?,?,?,?,?)",
                        (
                            eid,
                            wid,
                            method,
                            decision,
                            None if method == "rule" else s["score"],
                        ),
                    )
    return data
