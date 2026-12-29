"""A City board meeting lists its documents from a hand-built documents/manifest.csv. Issue #47.

Council hearings get their documents from scripts/fetch_legistar.py (legistar/). A board meeting has
no Legistar event, so documents/manifest.csv lists them instead. Builds a synthetic RABRC meeting into
a temporary copy of the site, so nothing in the repository is written. Standard library only.

Run from the repository root:  python3 -m unittest scripts/test_board_documents.py -v
"""

from __future__ import annotations

import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402
from test_board_meeting import SLUG, board_meta, write_inputs  # noqa: E402

DECK = "https://www.nyc.gov/assets/operations/downloads/pdf/rabrc/test-meeting-deck.pdf"
RECORDING = "https://www.nyc.gov/assets/operations/rabrc/test-recording.mp4"
PDF = b"%PDF-1.4 test\n"


def manifest_text(rows: list[dict]) -> str:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=bh.DOCUMENT_FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def good_rows() -> list[dict]:
    return [
        {"kind": "deck", "title": "Test Meeting Deck", "source_url": DECK, "last_modified_utc": "2023-06-15 19:00",
         "retrieved": "2026-12-17", "filename": "test-meeting-deck.pdf", "bytes": str(len(PDF)), "hosted": "yes",
         "note": ""},
        {"kind": "recording", "title": "Test Recording", "source_url": RECORDING, "last_modified_utc": "",
         "retrieved": "2026-12-17", "filename": "", "bytes": "72429229", "hosted": "no",
         "note": "a video, kept at its source"},
    ]


def write_documents(hdir: Path, rows: list[dict], files: dict[str, bytes] | None = None) -> None:
    d = hdir / "documents"
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.csv").write_text(manifest_text(rows), encoding="utf-8")
    for name, data in (files if files is not None else {"test-meeting-deck.pdf": PDF}).items():
        (d / name).write_bytes(data)


class SiteCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "site").mkdir()
        (self.root / "in").mkdir()
        self.patch = mock.patch.object(bh, "REPO", self.root / "site")
        self.patch.start()
        self.h = self.root / "site" / "rabrc" / SLUG

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()


class BoardDocumentsBuild(SiteCase):
    def setUp(self):
        super().setUp()
        write_documents(self.h, good_rows())
        bh.build_hearing(write_inputs(self.root / "in", board_meta()))

    def test_hearing_json_counts_hosted_documents(self):
        h = json.loads((self.h / "hearing.json").read_text(encoding="utf-8"))
        self.assertEqual(h["stats"]["documents"], 1)
        self.assertNotIn("legistar_documents", h["stats"])
        self.assertEqual(h["license"]["public_records"], "Video, audio and documents are public records "
                         "posted by the NYC Mayor's Office of Operations.")

    def test_testimony_is_credited_to_its_authors(self):
        """QA S2: a City office posted the testimony; it did not write it."""
        rows = good_rows() + [{**good_rows()[0], "kind": "testimony", "title": "Testimony", "filename": "t.pdf"}]
        line = bh.public_records_line(board_meta(), rows)
        self.assertEqual(line, "Video, audio and documents are public records posted by the NYC Mayor's Office of "
                               "Operations; the testimony was written by the agencies and organizations named on it.")
        self.assertNotIn("produced", line)

    def test_index_only_refuses_a_bad_manifest(self):
        """QA code N6: --index-only reads every manifest; a bad one stops it with a message naming the
        folder, not a ValueError traceback."""
        bh.hearing_card(SLUG)
        rows = good_rows()
        rows[0]["bytes"] = ""
        write_documents(self.h, rows)
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit) as cm:
            bh.hearing_card(SLUG)
        self.assertEqual(cm.exception.code, 1)

    def test_readme_lists_the_documents_folder(self):
        readme = (self.h / "README.md").read_text(encoding="utf-8")
        self.assertIn("| `documents/` | 1 document copied from the meeting's source page plus `manifest.csv`", readme)
        self.assertIn("1 more is listed in `manifest.csv` and links to the source", readme)
        self.assertNotIn("legistar/", readme)

    def test_card_lists_documents_from_the_manifest(self):
        card = bh.hearing_card(SLUG)
        self.assertIn("<summary>Documents (1 file, 1 more on www.nyc.gov)</summary>", card)
        # A title that already ends with its kind is not followed by the kind again (issue #64, nit 26).
        self.assertIn(f'<a href="documents/test-meeting-deck.pdf" download>Test Meeting Deck</a> '
                      f'<span class="meta">PDF, {len(PDF)} B</span>', card)
        self.assertIn(f'<a href="{RECORDING}">Test Recording</a> <span class="meta">On www.nyc.gov '
                      "(not copied here: a video, kept at its source)</span>", card)
        self.assertIn(f'<a href="documents/manifest.csv" download>Document list</a>', card)
        self.assertNotIn("Legistar", card)

    def test_build_refuses_a_bad_manifest(self):
        rows = good_rows()
        rows[0]["bytes"] = "1"
        write_documents(self.h, rows)
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bh.build_hearing(write_inputs(self.root / "in", board_meta()))


class DocumentErrors(SiteCase):
    def errors(self, rows: list[dict], files: dict[str, bytes] | None = None) -> list[str]:
        write_documents(self.h, rows, files)
        return bh.document_errors(self.h, bh.read_documents(self.h))

    def test_good_manifest(self):
        self.assertEqual(self.errors(good_rows()), [])

    def test_no_manifest_means_no_documents(self):
        self.assertEqual(bh.read_documents(self.h), [])

    def test_each_bad_row_is_named(self):
        cases = [
            ({"kind": "slides"}, "kind 'slides'"),
            ({"title": " "}, "no title"),
            ({"source_url": "http://www.nyc.gov/x.pdf"}, "https URL"),
            ({"last_modified_utc": "June 2023"}, "last_modified_utc"),
            ({"retrieved": ""}, "retrieved"),
            ({"bytes": "12 KB"}, "whole number"),
            ({"hosted": "maybe"}, "hosted must be yes or no"),
            ({"filename": "../x.pdf"}, "plain file name"),
            ({"filename": "../x.pdf", "hosted": "no", "note": "kept at the source"}, "plain file name"),
            ({"filename": "", "hosted": "yes"}, "a hosted document needs a plain filename"),
        ]
        for change, expected in cases:
            rows = good_rows()
            rows[0].update(change)
            self.assertTrue(any(expected in e for e in self.errors(rows)), (change, self.errors(rows)))

    def test_files_must_match_the_manifest(self):
        self.assertTrue(any("is missing" in e for e in self.errors(good_rows(), files={})))
        self.assertTrue(any("not in manifest.csv" in e for e in
                            self.errors(good_rows(), files={"test-meeting-deck.pdf": PDF, "stray.pdf": PDF})))
        rows = good_rows()
        rows[1]["note"] = ""
        self.assertTrue(any("needs a note" in e for e in self.errors(rows)))

    def test_wrong_columns_are_refused(self):
        d = self.h / "documents"
        d.mkdir(parents=True)
        (d / "manifest.csv").write_text("url,link_text\nhttps://x,y\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            bh.read_documents(self.h)


def council_slugs() -> list[str]:
    """The published Council hearings (the RABRC meetings, issue #51, have documents/ on purpose)."""
    return [s for s in bh.hearing_slugs()
            if bh.is_council(json.loads((bh.meeting_dir(s) / "hearing.json").read_text(encoding="utf-8")))]


class CouncilHearingsUnchanged(unittest.TestCase):
    def test_published_hearings_have_no_documents_folder(self):
        self.assertEqual(len(council_slugs()), 10)
        for slug in council_slugs():
            self.assertEqual(bh.read_documents(bh.meeting_dir(slug)), [], slug)

    def test_council_license_line(self):
        """Every Council hearing's license line is what the build writes now (a control-flow slip
        while adding documents once changed it)."""
        for slug in bh.hearing_slugs():
            h = json.loads((bh.meeting_dir(slug) / "hearing.json").read_text(encoding="utf-8"))
            docs = bh.read_documents(bh.meeting_dir(slug))
            self.assertEqual(bh.public_records_line(h, docs), h["license"]["public_records"], slug)
            if slug in council_slugs():
                self.assertIn("Legistar documents", h["license"]["public_records"], slug)


if __name__ == "__main__":
    unittest.main()
