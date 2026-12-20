"""Streaming feature pass over the same LANL input as v1.0."""

import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "local/data/auth.txt.gz"


def main(extended=False):
    OUT = ROOT / "local/v12/features" if extended else ROOT / "local/v11/features"
    OUT.mkdir(exist_ok=True, parents=True)
    exe = OUT / ("history.exe" if os.name == "nt" else "history")
    subprocess.run(
        [
            "g++",
            "-O3",
            "-std=gnu++14",
            *(["-DCONTEXT12"] if extended else []),
            str(ROOT / "tools/history.cpp"),
            "-o",
            str(exe),
        ],
        check=True,
    )
    t = time.monotonic()
    peak = 0
    with F.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if (
        digest
        != json.loads((ROOT / "results/evaluation.json").read_text(encoding="utf8"))[
            "preprocessing"
        ]["sources"]["auth.txt.gz"]
    ):
        raise ValueError("Source digest changed")
    (OUT / "complete.json").unlink(missing_ok=True)
    with (
        gzip.open(F, "rb") as stream,
        (OUT / "progress.log").open("wb") as log,
        subprocess.Popen([str(exe)], cwd=OUT, stderr=log, stdin=subprocess.PIPE) as p,
    ):
        cp = psutil.Process(p.pid)
        try:
            while buf := stream.read(2**22):
                p.stdin.write(buf)
                peak = max(peak, cp.memory_info().rss + psutil.Process().memory_info().rss)
        except (BrokenPipeError, psutil.NoSuchProcess, OSError):
            if p.wait(timeout=15):
                raise
        try:
            p.stdin.close()
        except OSError:
            pass
        if p.wait():
            raise RuntimeError("History pass failed")
    summary = (OUT / "progress.log").read_text().splitlines()[-1]
    assert summary.split()[1] == "508854306"
    result = dict(
        source=digest,
        summary=summary,
        peak_mib=round(peak / 2**20, 2),
        seconds=round(time.monotonic() - t, 2),
    )
    (OUT / "complete.json").write_text(json.dumps(result))
    print(result)


if __name__ == "__main__":
    main("--v12" in sys.argv)
