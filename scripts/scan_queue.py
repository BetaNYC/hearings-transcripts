#!/usr/bin/env python3
"""Keep docs/SCAN-QUEUE.csv, the list of hosted PDFs and which pages need OCR, in step with the files.

Python 3.11 to 3.14, standard library only. No network access.

    python3 scripts/scan_queue.py check     # exit 1, naming each problem, when the queue is stale

The check fails when a PDF in a body's folder (bodies.json) is missing from the CSV, when the CSV
names a file that does not exist or names one twice, when a file's sha256 no longer matches its row
(the file was replaced, so its pages must be measured again), or when a row's body, bucket or page
numbers are malformed. scripts/test_scan_queue.py runs it on every pull request, so adding a body or
a meeting with PDFs means adding their rows. docs/SCAN-QUEUE.md says how the rows were measured.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
QUEUE = "docs/SCAN-QUEUE.csv"
FIELDS = ["path", "sha256", "pages", "bytes", "has_fonts", "text_chars", "chars_per_page", "text_quality",
          "pages_without_text", "ocr_pages", "has_images_with_text_likely", "body", "dup_count", "note"]
BUCKETS = ("none", "partial", "poor", "good")


def hosted_pdfs(repo: Path) -> dict[str, str]:
    """Every PDF under a body's folder, as {path relative to the repo: body kind}."""
    out = {}
    for b in bodies.load(repo):
        for p in sorted((repo / b["slug"]).rglob("*")):
            if p.is_file() and p.suffix.lower() == ".pdf":
                out[p.relative_to(repo).as_posix()] = b["kind"]
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pages_ok(value: str, pages: int) -> bool:
    nums = value.split()
    return all(n.isdigit() and 1 <= int(n) <= pages for n in nums) and len(set(nums)) == len(nums)


def problems(repo: Path) -> list[str]:
    """Everything wrong with the queue, one line each; empty when it is current."""
    path = repo / QUEUE
    if not path.is_file():
        return [f"{QUEUE} is missing"]
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            return [f"{QUEUE}: columns must be {', '.join(FIELDS)}; got {', '.join(reader.fieldnames or [])}"]
        rows = list(reader)
    hosted = hosted_pdfs(repo)
    out, seen = [], set()
    for n, r in enumerate(rows, start=2):
        p = r["path"]
        if p in seen:
            out.append(f"{QUEUE}:{n}: {p} is listed twice")
            continue
        seen.add(p)
        if p not in hosted:
            out.append(f"{QUEUE}:{n}: {p} is not a PDF in a body's folder")
            continue
        if sha256(repo / p) != r["sha256"]:
            out.append(f"{QUEUE}:{n}: {p} has changed since it was measured (sha256 differs); measure it again")
        if r["body"] != hosted[p]:
            out.append(f"{QUEUE}:{n}: {p} body is {r['body']!r}, but its folder is {hosted[p]!r}'s")
        if r["text_quality"] not in BUCKETS:
            out.append(f"{QUEUE}:{n}: text_quality must be one of {', '.join(BUCKETS)}")
        if not r["pages"].isdigit() or not pages_ok(r["ocr_pages"], int(r["pages"] or 0)):
            out.append(f"{QUEUE}:{n}: pages or ocr_pages is malformed")
    for p in sorted(set(hosted) - seen):
        out.append(f"{QUEUE}: {p} is missing; add its row (see docs/SCAN-QUEUE.md, Method)")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["check"])
    ap.parse_args(argv)
    found = problems(REPO)
    for line in found:
        print(line, file=sys.stderr)
    print(f"scan_queue: {QUEUE}: {len(found)} problem(s) -> {'FAIL' if found else 'OK'}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
