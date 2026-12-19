"""docs/SCAN-QUEUE.csv lists every hosted PDF exactly once (issue #65). scripts/scan_queue.py.

Standard library only. The first test reads the published files; the others build a small site in a
temporary folder.

Run from the repository root:  python3 -m unittest scripts/test_scan_queue.py -v
"""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_queue as sq  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


class PublishedQueue(unittest.TestCase):
    def test_queue_is_current(self):
        self.assertEqual(sq.problems(REPO), [])

    def test_every_hosted_pdf_once(self):
        with open(REPO / sq.QUEUE, encoding="utf-8", newline="") as f:
            paths = [r["path"] for r in csv.DictReader(f)]
        self.assertEqual(sorted(paths), sorted(sq.hosted_pdfs(REPO)))
        self.assertEqual(len(paths), len(set(paths)))


class Stale(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = Path(self.tmp.name)
        shutil.copy(REPO / "bodies.json", self.site / "bodies.json")
        self.pdf = self.site / "council" / "2099-01-01-test" / "legistar" / "a.pdf"
        self.pdf.parent.mkdir(parents=True)
        self.pdf.write_bytes(b"%PDF-1.4 test\n")
        (self.site / "docs").mkdir()
        self.row = {k: "" for k in sq.FIELDS} | {
            "path": "council/2099-01-01-test/legistar/a.pdf", "sha256": sq.sha256(self.pdf), "pages": "2",
            "text_quality": "partial", "ocr_pages": "2", "body": "Council"}
        self.write([self.row])

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows):
        with open(self.site / sq.QUEUE, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=sq.FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

    def test_a_current_queue_passes(self):
        self.assertEqual(sq.problems(self.site), [])

    def test_a_new_pdf_must_be_added(self):
        (self.site / "rabrc" / "2099-01-02" / "documents").mkdir(parents=True)
        (self.site / "rabrc" / "2099-01-02" / "documents" / "b.PDF").write_bytes(b"%PDF")
        self.assertEqual(sq.problems(self.site),
                         [f"{sq.QUEUE}: rabrc/2099-01-02/documents/b.PDF is missing; add its row (see docs/SCAN-QUEUE.md, Method)"])

    def test_a_row_for_a_missing_file_fails(self):
        self.write([self.row, self.row | {"path": "council/2099-01-01-test/legistar/gone.pdf"}])
        self.assertIn("gone.pdf is not a PDF in a body's folder", " ".join(sq.problems(self.site)))

    def test_a_file_listed_twice_fails(self):
        self.write([self.row, self.row])
        self.assertIn("is listed twice", " ".join(sq.problems(self.site)))

    def test_a_replaced_file_must_be_measured_again(self):
        self.pdf.write_bytes(b"%PDF-1.4 a newer copy\n")
        self.assertIn("has changed since it was measured", " ".join(sq.problems(self.site)))

    def test_body_bucket_and_pages_are_checked(self):
        self.write([self.row | {"body": "RABRC", "text_quality": "bad", "ocr_pages": "3"}])
        found = " ".join(sq.problems(self.site))
        for text in ("body is 'RABRC'", "text_quality must be one of", "ocr_pages is malformed"):
            self.assertIn(text, found)

    def test_cli_exit_code(self):
        self.assertEqual(sq.main(["check"]), 0)  # the published queue


if __name__ == "__main__":
    unittest.main()
