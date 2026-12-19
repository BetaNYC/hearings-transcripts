"""The RABRC page (rabrc/index.html, built by scripts/build_bodies.py with the RABRC's sections from
scripts/body_rabrc.py). Issues #48 and #63.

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
import bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import body_rabrc as br  # noqa: E402
import build_bodies as bb  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "rabrc" / "index.html"
BODY = bodies.by_slug(REPO, "rabrc")
RABRC_SLUGS = sorted(slug for b, slug, _ in bodies.meetings(REPO) if b["kind"] == "RABRC")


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
        self.assertEqual(bb.build_page(BODY), PAGE.read_text(encoding="utf-8"),
                         "rabrc/index.html is stale: run python3 scripts/build_hearing.py --index-only")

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
        named = {f for m in bb.read_config(BODY)["meetings"] for f in m["documents"]}
        self.assertEqual(named, listed)
        html_text = PAGE.read_text(encoding="utf-8")
        for f in listed:
            self.assertIn(f'href="documents/{f}" download', html_text, f)
        # The transcribed meetings' documents too: every hosted one is linked from the page.
        for slug in RABRC_SLUGS:
            for d in bh.read_documents(bodies.find(REPO, slug)):
                if d["hosted"] == "yes":
                    self.assertIn(f'href="{slug[:10]}/documents/{d["filename"]}"', html_text, d["filename"])

    def test_every_meeting_newest_first(self):
        cfg = bb.read_config(BODY)
        expected = sorted([s[:10] for s in RABRC_SLUGS] + [m["date"] for m in cfg["meetings"]], reverse=True)
        meetings = [i.removeprefix("m-") for i in parse().h3 if i.startswith("m-")]
        self.assertEqual(meetings, expected)
        self.assertEqual(len(meetings), 18)  # the 17 past meetings on the City's page (copy of 2026-12-17) and #16
        self.assertEqual(meetings[0], "2026-12-18")  # issue #70: Public Meeting #16 is the latest

    def test_transcribed_meetings_link_transcript_recording_and_card(self):
        text = PAGE.read_text(encoding="utf-8")
        for slug in RABRC_SLUGS:
            h = json.loads((bodies.find(REPO, slug) / "hearing.json").read_text(encoding="utf-8"))
            with self.subTest(slug=slug):
                self.assertIn(f'href="{slug[:10]}/transcript/transcript-clean.txt"', text)
                self.assertIn(f'href="{slug[:10]}/index.html">Speakers and downloads</a>', text)
                self.assertIn(f'href="{bh.esc(h["video"]["source_url"])}"', text)

    def test_says_what_is_ai_made_and_not_reviewed(self):
        text = re.sub(r"\s+", " ", PAGE.read_text(encoding="utf-8"))
        self.assertIn("AI assistants compiled this table from the meetings&rsquo; documents and transcripts. "
                      "BetaNYC staff have not reviewed it.", text)
        self.assertIn("Speaker names on every RABRC transcript were assigned by AI assistants and have not been "
                      "reviewed by BetaNYC staff.", text)
        self.assertIn("23 of its 44 turns are low confidence and 10 are Unidentified", text)
        self.assertIn("May 19, 2021", text)
        # The link is the Charter's root (no § 1113 deep link in our sources), so it is on the Charter's name.
        self.assertIn("created by section 1113 of the <a href=", text)
        self.assertIn(">New York City Charter</a>", text)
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

    def test_every_meeting_page_links_to_its_own_body_page(self):
        """Issue #63: each meeting's page links its body's page; a Council hearing's never links the RABRC's."""
        for body, slug, d in bodies.meetings(REPO):
            text = (d / "index.html").read_text(encoding="utf-8")
            with self.subTest(slug=slug):
                self.assertIn(f'href="../../{body["slug"]}/index.html">{bh.esc(body["all_link"])}</a>', text)
                if body["slug"] != "rabrc":
                    self.assertNotIn('href="../../rabrc/index.html">All RABRC', text)
        for slug in RABRC_SLUGS:
            readme = (bodies.find(REPO, slug) / "README.md").read_text(encoding="utf-8")
            self.assertIn("(https://betanyc.github.io/hearings-transcripts/rabrc/)", readme)

    def test_one_meetings_section(self):
        """Issue #63: the RABRC page has one list of meetings, transcribed or not."""
        text = PAGE.read_text(encoding="utf-8")
        self.assertEqual(text.count("<h2 id=\"meetings\">"), 1)
        self.assertEqual(text.count('id="meeting-list"'), 1)
        self.assertNotIn("Speakers and downloads</a>", text.split('id="meeting-list"')[0])

    def test_refuses_a_document_under_no_meeting_or_missing(self):
        docs = bh.read_documents(REPO / "rabrc")
        cfg = bb.read_config(BODY)
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bb.other_meetings(BODY, {"meetings": [m for m in cfg["meetings"] if m["date"] != "2022-09-28"]}, docs)  # its files: no meeting
        bad = {"meetings": [{**cfg["meetings"][0], "documents": ["no-such.pdf"]}]}
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bb.other_meetings(BODY, bad, docs)


    def test_lede_counts_and_wording(self):
        """QA content S1, S2, S6 (issue #70: every meeting the City's page lists, #16 included); transcripts of the
        meetings whose recordings the City posted (10 were recorded, 9 posted); records posted, not
        produced, by Operations, with testimony credited to its authors. Counts come from the data."""
        text = re.sub(r"\s+", " ", PAGE.read_text(encoding="utf-8"))
        cfg = bb.read_config(BODY)
        n = len(cfg["meetings"]) + len(RABRC_SLUGS)
        years = sorted([m["date"][:4] for m in cfg["meetings"]] + [s[:4] for s in RABRC_SLUGS])
        self.assertIn("Every public meeting of the City&rsquo;s Report and Advisory Board Review Commission", text)
        self.assertIn(": 18 meetings from 2012 to 2026,", text)
        self.assertIn(f": {n} meetings from {years[0]} to {years[-1]}, with the City&rsquo;s recordings, our transcripts "
                      f"of the {len(RABRC_SLUGS)} whose recordings the City posted,", text)
        self.assertIn("public records posted by the NYC Mayor&rsquo;s Office of Operations; the testimony was written "
                      "by the agencies and organizations named on it.", text)
        self.assertNotIn("not here yet", text)
        self.assertNotIn("pcoming", text)  # "Latest meeting", never "Upcoming": a static page would go stale
        self.assertNotIn("produced by", text.split("<footer>")[0])
        self.assertNotIn("the 9 that were recorded", text)
        self.assertIn("chaired by the director of the Mayor&rsquo;s Office of Operations", text)

    def test_charter_summary_wording(self):
        """QA content NITs 1 and 3: the Charter requires a yearly public hearing, not public meetings;
        an override takes two-thirds of all Council Members."""
        text = re.sub(r"\s+", " ", PAGE.read_text(encoding="utf-8"))
        self.assertNotIn("It meets in public.", text)
        self.assertIn("<strong>It meets regularly.</strong> It must hold at least one public hearing a year.", text)
        self.assertIn("by a two-thirds vote of all Council Members within 15 days", text)

    def test_2021_waivers_note_keeps_the_decks_apart(self):
        """QA content S5: the March 2022 deck names the two disapprovals of a pending resolution; later
        decks only say 4 of 6 were approved."""
        text = re.sub(r"\s+", " ", PAGE.read_text(encoding="utf-8"))
        self.assertIn("the March 2022 deck says a Council resolution, then pending, would approve 4 of the 6 and "
                      "disapprove 2", text)
        self.assertIn("Later decks say the Council approved 4 of the 6 in an April 2022 vote.", text)
        self.assertNotIn("in April 2022 and disapproved 2", text)

    def test_meeting_without_source_video_gets_no_empty_link(self):
        """QA code N5."""
        m = {"date": "2099-01-01", "title": "T", "slug": "2099-01-01-rabrc", "base": "2099-01-01/", "anchor": "m-2099-01-01",
             "readme": "https://github.com/x", "page": "2099-01-01/index.html", "when": "w", "duration": "00:01:00",
             "recording_url": "", "documents": [], "disclosure": ""}
        card = bb.meeting_html(m)
        self.assertNotIn('href=""', card)
        self.assertNotIn("Watch the City", card)
        self.assertIn("Read the transcript", card)

    def test_document_type_comes_from_the_file(self):
        """QA code N4: not every hosted file need be a PDF."""
        d = {"kind": "minutes", "title": "Approved record", "source_url": "https://www.nyc.gov/m.docx",
             "filename": "m.docx", "bytes": "2048", "hosted": "yes", "note": ""}
        self.assertIn("Minutes, DOCX, ", bb.doc_item("documents/m.docx", d))

    def test_kind_not_repeated_after_the_title(self):
        """Issue #64, nit 26: "December 13, 2024 Recording Recording." read the kind twice."""
        d = {"kind": "recording", "title": "December 13, 2024 Recording", "source_url": "https://drive.google.com/x",
             "filename": "", "bytes": "", "hosted": "no", "note": "a video, kept at its source"}
        item = bb.doc_item("https://drive.google.com/x", d)
        self.assertIn('December 13, 2024 Recording</a> <span class="meta">On drive.google.com', item)
        self.assertNotIn("Recording. On", item)

    def test_missing_one_camera_meeting_says_so(self):
        """QA code N3: a renamed or missing meeting stops the build with a message, not StopIteration."""
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            br.caveats_html([])

    def test_compiles_on_the_oldest_supported_python(self):
        """QA code S2: no PEP 701 nested same-quote f-strings (Python 3.12+) in a 3.11-to-3.14 script.
        ast's feature_version does not catch them, so this compiles with a real 3.11 when there is one;
        CI also runs the whole suite on 3.11."""
        import shutil
        import subprocess
        py311 = sys.executable if sys.version_info[:2] == (3, 11) else shutil.which("python3.11")
        if not py311:
            self.skipTest("no python3.11 on this machine")
        scripts = sorted(str(p) for p in (REPO / "scripts").glob("*.py"))
        r = subprocess.run([py311, "-c", "import sys,ast\nfor f in sys.argv[1:]: compile(open(f,encoding='utf-8').read(),f,'exec')",
                            *scripts], capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])

if __name__ == "__main__":
    unittest.main()
