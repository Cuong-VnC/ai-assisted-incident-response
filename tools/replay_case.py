"""Replay the review example with a disposable SQLite database and synthetic logs."""

from contextlib import closing

from soc import cases, intake, review
from soc.db import ROOT, connect


def render():
    with closing(connect(":memory:")) as db:
        run = intake.ingest(db, intake.demo())
        cid = cases.queue(db, run)[0]["id"]
        case = cases.case(db, cid)
        review.add(db, case, review.drafts(db, case), "Lab", "Offline template")
        case = cases.case(db, cid)
        # Fixed choices for a regression example, never applied to the analyst's database.
        for draft in review.findings(db, case):
            accept = draft["kind"] == "Dữ kiện"
            review.review(db, case, draft["id"], "Lab", accept, draft["body"])
            case = cases.case(db, cid)
        return {
            name: "<!-- Synthetic Windows data. Scripted review for testing only. -->\n\n"
            + review.report(db, case, selected)
            for name, selected in (
                ("HS-001.md", ["E1", "E2", "E3"]),
                ("HS-001-without-E3.md", ["E1", "E2"]),
            )
        }


if __name__ == "__main__":
    out = ROOT / "local" / "replay"
    out.mkdir(exist_ok=True, parents=True)
    for name, body in render().items():
        (out / name).write_text(body, encoding="utf8", newline="\n")
        print(out / name)
