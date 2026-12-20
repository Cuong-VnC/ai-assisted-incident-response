"""Fetch only public log data, verify checksums and reduce it in a stream."""

import gzip
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "local/data"
OUT = ROOT / "local/windows"
BASE = "https://huggingface.co/datasets/Taqui/lanl-cyber-datasets/resolve/26b44e74f7ee7fd76acd37c1bef97064a423c977/lanl-2015/"
HASH = {
    "auth.txt.gz": "9c6b0cc261b0edd19324f6fd1839743224938a7f644ed202ca70bd70a89bf672",
    "redteam.txt.gz": "606635837c684ad11e464075ecf97bc5df325ff7d7f64614d2d8c8af18051669",
}


def prepare():
    DATA.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True, parents=True)
    for name, digest in HASH.items():
        path = DATA / name
        if not path.exists():
            subprocess.run(["curl", "-fSL", BASE + name, "-o", str(path)], check=True)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
    exe = OUT / ("aggregate.exe" if os.name == "nt" else "aggregate")
    subprocess.run(
        ["g++", "-std=c++14", "-O3", str(ROOT / "tools/aggregate.cpp"), "-o", str(exe)],
        check=True,
    )
    with gzip.open(DATA / "redteam.txt.gz", "rb") as f:
        (OUT / "labels.csv").write_bytes(f.read())
    start = time.monotonic()
    peak = 0
    (OUT / "complete.json").unlink(missing_ok=True)
    with (
        gzip.open(DATA / "auth.txt.gz", "rb") as source,
        (OUT / "progress.log").open("wb") as log,
        subprocess.Popen([str(exe)], cwd=OUT, stdin=subprocess.PIPE, stderr=log) as proc,
    ):
        child = psutil.Process(proc.pid)
        try:
            while chunk := source.read(2**22):
                proc.stdin.write(chunk)
                peak = max(
                    peak,
                    psutil.Process().memory_info().rss + child.memory_info().rss,
                )
        except (BrokenPipeError, psutil.NoSuchProcess, OSError):
            if proc.wait(timeout=10) != 0:
                raise
        try:
            proc.stdin.close()
        except OSError:
            pass
        if proc.wait() != 0:
            raise RuntimeError("Check local/windows/progress.log")
    meta = dict(
        seconds=round(time.monotonic() - start, 2),
        peak_mib=round(peak / 2**20, 1),
        sources=HASH,
        summary=(OUT / "progress.log").read_text().splitlines()[-1],
    )
    (OUT / "complete.json").write_text(json.dumps(meta))
    print(meta)


if __name__ == "__main__":
    prepare()
