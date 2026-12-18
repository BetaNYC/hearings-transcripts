"""The RABRC page (rabrc/index.html, built by scripts/build_rabrc.py). Issue #48.

Checks that the page is up to date, that every link on it goes to a file in the repository or to an
https URL, that every PDF in rabrc/documents/ is in a valid manifest and listed under a meeting, that
every meeting is there newest first, and that the page says the AI-made parts are not staff-reviewed.

Reads the published files; writes nothing. Standard library only.

Run from the repository root:  python3 -m unittest scripts/test_rabrc_page.py -v
"""

from __future__ import annotations

import csv
import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402
import build_rabrc as br  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "rabrc" / "index.html"
RABRC_SLUGS = sorted(p.parent.name for p in (REPO / "hearings").glob("*/hearing.json")
                     if bh.body_kind(json.loads(p.read_text(encoding="utf-8"))) == "RABRC")


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.h3: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
            if tag == "h3":
                self.h3.append(a["id"])
        for key in ("href", "src"):
            if a.get(key):
                self.links.append(a[key])


def parse() -> Links:
    p = Links()
    p.feed(PAGE.read_text(encoding="utf-8"))
    return p


class RabrcPage(unittest.TestCase):
    def test_page_is_up_to_date(self):
        self.assertEqual(br.build_page(), PAGE.read_text(encoding="utf-8"),
                         "rabrc/index.html is stale: run python3 scripts/build_rabrc.py")

    def test_every_link_is_local_and_exists_or_https(self):
        p = parse()
        self.assertGreater(len(p.links), 50)
        for href in p.links:
            with self.subTest(href=href):
                if href.startswith(("https://", "mailto:")):
                    continue
                self.assertFalse(href.startswith(("http:", "//", "/")), href)
                path, _, anchor = href.partition("#")
                if not path:
                    self.assertIn(anchor, p.ids)
                    continue
                target = (PAGE.parent / path).resolve()
                self.assertTrue(target.is_file(), href)
                self.assertTrue(target.is_relative_to(REPO.resolve()), href)

    def test_every_hosted_pdf_is_in_a_manifest_and_under_a_meeting(self):
        out = REPO / "rabrc"
        docs = bh.read_documents(out)
        self.assertEqual(bh.document_errors(out, docs), [])
        listed = {d["filename"] for d in docs if d["hosted"] == "yes"}
        on_disk = {f.name for f in (out / "documents").glob("*.pdf")}
        self.assertEqual(listed, on_disk)
        named = {f for m in br.read_config()["meetings"] for f in m["documents"]}
        self.assertEqual(named, listed)
        html_text = PAGE.read_text(encoding="utf-8")
        for f in listed:
            self.assertIn(f'href="documents/{f}" download', html_text, f)
        # The transcribed meetings' documents too: every hosted one is linked from the page.
        for slug in RABRC_SLUGS:
            for d in bh.read_documents(REPO / "hearings" / slug):
                if d["hosted"] == "yes":
                    self.assertIn(f'href="../hearings/{slug}/documents/{d["filename"]}"', html_text, d["filename"])

    def test_every_meeting_newest_first(self):
        cfg = br.read_config()
        expected = sorted([s[:10] for s in RABRC_SLUGS] + [m["date"] for m in cfg["meetings"]], reverse=True)
        meetings = [i.removeprefix("m-") for i in parse().h3 if i.startswith("m-")]
        self.assertEqual(meetings, expected)
        self.assertEqual(len(meetings), 17)  # every past meeting on the City's page (copy of 2026-12-17)

    def test_transcribed_meetings_link_transcript_recording_and_card(self):
        text = PAGE.read_text(encoding="utf-8")
        for slug in RABRC_SLUGS:
            h = json.loads((REPO / "hearings" / slug / "hearing.json").read_text(encoding="utf-8"))
            with self.subTest(slug=slug):
                self.assertIn(f'href="../hearings/{slug}/transcript/transcript-clean.txt"', text)
                self.assertIn(f'href="../index.html#h-{slug}"', text)
                self.assertIn(f'href="{bh.esc(h["video"]["source_url"])}"', text)

    def test_says_what_is_ai_made_and_not_reviewed(self):
        text = re.sub(r"\s+", " ", PAGE.read_text(encoding="utf-8"))
        self.assertIn("AI assistants compiled this table from the meetings&rsquo; documents and transcripts. "
                      "BetaNYC staff have not reviewed it.", text)
        self.assertIn("Speaker names on every RABRC transcript were assigned by AI assistants and have not been "
                      "reviewed by BetaNYC staff.", text)
        self.assertIn("23 of its 44 turns are low confidence and 10 are Unidentified", text)
        self.assertIn("May 19, 2021", text)
        self.assertIn("section 1113 of the New York City Charter", text)
        self.assertIn("NYC Charter § 1113", text)
        self.assertIn("BetaNYC, which built these pages, submitted written testimony for this hearing.", text)

    def test_no_311_claims(self):
        """The page is about the commission; it makes no claim about 311 (the brief for #48)."""
        visible = re.sub(r"<[^>]+>", " ", PAGE.read_text(encoding="utf-8"))
        self.assertNotIn("311", visible)

    def test_reports_table_sources_link_to_local_copies(self):
        with open(REPO / "rabrc" / "reports-reviewed.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 141)
        self.assertNotIn("notes", rows[0])
        text = PAGE.read_text(encoding="utf-8")
        for r in rows:
            for fname in (s.strip() for s in r["source_pdf"].split(";")):
                self.assertRegex(text, rf'href="[^"]*/{re.escape(fname)}">{re.escape(fname)}</a>', fname)

    def test_every_rabrc_meeting_links_to_the_page(self):
        index = (REPO / "index.html").read_text(encoding="utf-8")
        cards = index.split('<article class="card"')
        for slug in RABRC_SLUGS:
            with self.subTest(slug=slug):
                card = next(c for c in cards if f'id="h-{slug}"' in c)
                self.assertIn('href="rabrc/index.html"', card)
                readme = (REPO / "hearings" / slug / "README.md").read_text(encoding="utf-8")
                self.assertIn("(https://betanyc.github.io/hearings-transcripts/rabrc/)", readme)
        council = [c for c in cards[1:] if not any(f'id="h-{s}"' in c for s in RABRC_SLUGS)]
        self.assertTrue(council)
        for c in council:
            self.assertNotIn('href="rabrc/index.html"', c)

    def test_refuses_a_document_under_no_meeting_or_missing(self):
        docs = bh.read_documents(REPO / "rabrc")
        cfg = br.read_config()
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            br.other_meetings({"meetings": cfg["meetings"][1:]}, docs)  # the Sept 2022 files: no meeting
        bad = {"meetings": [{**cfg["meetings"][0], "documents": ["no-such.pdf"]}]}
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            br.other_meetings(bad, docs)


if __name__ == "__main__":
    unittest.main()
