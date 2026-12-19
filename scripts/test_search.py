"""The site search (issue #73): scripts/build_search.py's records and search page, the search box in the
top bar, and the --check that CI runs. The fake-body test builds a copy of the site with a third body in
a temporary folder; the others read the published files.

Standard library only. The tests that build a Pagefind index run only where Node.js and Pagefind are
installed (npm ci --prefix scripts); the browser test of the search page is in test_build.py.

Run from the repository root:  python3 -m unittest scripts/test_search.py -v
"""

from __future__ import annotations

import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import names  # noqa: E402
import build_bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import build_search as bs  # noqa: E402
import site_menu  # noqa: E402
from test_bodies import GOOD, copy_site  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
HAS_PAGEFIND = (bs.SCRIPTS / "node_modules" / "pagefind").is_dir() and bool(shutil.which("node") or
                                                                            Path("/opt/homebrew/bin/node").is_file())


def turns(folder: Path) -> list[dict]:
    with open(folder / "transcript" / "turns.csv", encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["text_clean"].strip()]


class Records(unittest.TestCase):
    """The published site's records: everything the issue asks to be searchable, each linking where it should."""

    @classmethod
    def setUpClass(cls):
        with mock.patch.object(bh, "log"):
            cls.recs = bs.records(REPO)
        cls.by_type: dict[str, list[dict]] = {}
        for r in cls.recs:
            cls.by_type.setdefault(r["meta"]["type"], []).append(r)

    def test_every_meeting_on_every_body_page(self):
        for body in bodies.load(REPO):
            with self.subTest(body=body["slug"]):
                _, ctx = build_bodies.page_context(body)
                mine = [r for r in self.by_type["meeting"] if r["meta"]["body"] == body["slug"]]
                self.assertEqual([r["meta"]["title"] for r in mine], [bs.shown_name(body, m) for m in ctx["meetings"]])
                for r, m in zip(mine, ctx["meetings"]):
                    self.assertIn(m["date"], r["content"])
                    self.assertIn(m["when"], r["content"])
                    for _, d in m["documents"]:
                        self.assertIn(d["title"], r["content"])

    def test_every_turn_of_every_transcript_with_speaker_and_time(self):
        for _, slug, folder in bodies.meetings(REPO):
            with self.subTest(meeting=slug):
                page = folder.relative_to(REPO).as_posix() + "/index.html"
                mine = [r for r in self.by_type["turn"] if r["meta"]["href"] == page]
                rows = turns(folder)
                self.assertEqual(len(mine), len(rows))
                for r, row in zip(mine, rows):
                    self.assertIn(row["text_clean"].strip(), r["content"])
                    self.assertEqual(r["meta"]["speaker"], row["speaker_name"].strip())
                    self.assertEqual(r["meta"]["time"], bs.hms(float(row["start_sec"])))
                    self.assertEqual(r["meta"]["time"][:5], row["start_hms"][:5])
                    self.assertEqual(r["meta"]["uncertain"] if "uncertain" in r["meta"] else "", "yes" if row["confidence"] == "low" else "")
                self.assertTrue((REPO / page).is_file())

    def test_documents_link_to_our_copy_or_the_citys(self):
        self.assertTrue(self.by_type["document"])
        for r in self.by_type["document"]:
            href = r["meta"]["href"]
            if "://" in href:
                self.assertTrue(href.startswith("https://"), href)
            else:
                self.assertTrue((REPO / href).is_file(), href)
            self.assertTrue((REPO / r["meta"]["mhref"].split("#")[0]).is_file())
        legistar = [r for r in self.by_type["document"] if "/legistar/" in r["meta"]["href"]]
        self.assertTrue(legistar, "the Council's Legistar attachments are searchable too")

    def test_the_rabrc_reports_table(self):
        with open(REPO / "rabrc" / "reports-reviewed.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        reports = self.by_type["report"]
        self.assertEqual(len(reports), len(rows))
        self.assertEqual({r["meta"]["href"] for r in reports}, {"rabrc/index.html#reports"})
        self.assertIn('id="reports"', (REPO / "rabrc" / "index.html").read_text(encoding="utf-8"))
        for r, row in zip(reports, rows):
            self.assertEqual(r["meta"]["title"], row["report"])
            self.assertIn(row["legal_citation"], r["content"])
            self.assertEqual(r["meta"]["label"], "Report reviewed")

    def test_urls_are_unique_and_no_pagefind_filters(self):
        """No Pagefind filters: 1.3.0 writes them in a different order each run (each body has its own index)."""
        self.assertEqual(len({r["url"] for r in self.recs}), len(self.recs))
        for r in self.recs:
            self.assertNotIn("filters", r)
            self.assertTrue(all(isinstance(v, str) for v in r["meta"].values()))
            self.assertNotIn(str(REPO), json.dumps(r))  # no machine paths in the published index

    def test_engine_files_need_only_exist(self):
        """Pagefind's Mac and Linux binaries ship different bytes for the same version's engine
        (wasm.*.pagefind), so the check asks only that both sides have it; every other file must match."""
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            a.mkdir()
            b.mkdir()
            (a / "wasm.en.pagefind").write_bytes(b"mac engine")
            (b / "wasm.en.pagefind").write_bytes(b"linux engine")
            (a / "pagefind-entry.json").write_text("{}")
            (b / "pagefind-entry.json").write_text("{}")
            self.assertEqual(bs.tree_diff(a, b), [])
            (b / "pagefind-entry.json").write_text('{"x":1}')
            self.assertEqual(bs.tree_diff(a, b), ["changed: pagefind-entry.json"])
            (b / "wasm.en.pagefind").unlink()
            self.assertIn("wasm.en.pagefind", " ".join(bs.tree_diff(a, b)))

    def test_a_council_result_names_its_date(self):
        """A Council hearing's title has no date, so its result adds one; a RABRC name starts with its own."""
        m = {"name": "Oversight - New York City's 311 System", "date": "2026-09-30"}
        self.assertEqual(bs.shown_name({"kind": names.COUNCIL_BODY_KIND}, m),
                         "Oversight - New York City's 311 System, September 30, 2026")
        r = {"name": "December 18, 2026: Public Meeting #16", "date": "2026-12-18"}
        self.assertEqual(bs.shown_name({"kind": "RABRC"}, r), r["name"])

    def test_hrefs_from_the_root(self):
        body = {"slug": "rabrc"}
        self.assertEqual(bs.from_root(body, "2021-01-27/index.html"), "rabrc/2021-01-27/index.html")
        self.assertEqual(bs.from_root(body, "../council/x/index.html"), "council/x/index.html")
        self.assertEqual(bs.from_root(body, "https://example.org/a.pdf"), "https://example.org/a.pdf")
        self.assertEqual(bs.hms(3725.9), "01:02:05")


class SearchPage(unittest.TestCase):
    def test_published_page_is_current(self):
        with mock.patch.object(bh, "log"):
            self.assertEqual((REPO / "search.html").read_text(encoding="utf-8"), bs.page_html())

    def test_bodies_in_registry_order(self):
        page = (REPO / "search.html").read_text(encoding="utf-8")
        data = json.loads(page.split('<script type="application/json" id="search-data">', 1)[1].split("</script>", 1)[0])
        self.assertEqual([b["slug"] for b in data["bodies"]], [b["slug"] for b in bodies.load(REPO)])
        self.assertEqual(set(data["types"]), {"meeting", "document", "turn"})

    def test_old_per_body_search_is_gone(self):
        for name in ("SEARCH_FORM", "SEARCH_JS", "SEARCH_CSS"):
            self.assertFalse(hasattr(build_bodies, name), name)
        for b in bodies.load(REPO):
            text = (REPO / b["slug"] / "index.html").read_text(encoding="utf-8")
            self.assertNotIn('id="site-q"', text)
            self.assertNotIn("form.search", text)

    def test_the_bar_form(self):
        f = site_menu.search_form("../../")
        self.assertIn('action="../../search.html" method="get"', f)
        self.assertIn('role="search"', f)
        self.assertIn('<label class="vh" for="site-search-q">', f)


class FakeBody(unittest.TestCase):
    """A third body is searched with no code change: its meetings, documents and turns, under its own group."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = Path(cls.tmp.name) / "site"
        copy_site(cls.site)
        reg = json.loads((cls.site / "bodies.json").read_text(encoding="utf-8"))
        reg["bodies"].append({**GOOD, "meeting_suffix": "-test-board"})
        (cls.site / "bodies.json").write_text(json.dumps(reg, indent=2), encoding="utf-8")
        cls.folder = cls.site / "test-board" / "2099-01-01"
        shutil.copytree(cls.site / "rabrc" / "2021-01-27", cls.folder, symlinks=True)
        h = json.loads((cls.folder / "hearing.json").read_text(encoding="utf-8"))
        h.update(slug="2099-01-01-test-board", body_kind="TESTB", body="Test Board", date="2099-01-01",
                 title="Fake Meeting #1")
        (cls.folder / "hearing.json").write_text(json.dumps(h, indent=2), encoding="utf-8")
        cls.patches = [mock.patch.object(bh, "REPO", cls.site), mock.patch.object(bh, "log"),
                       mock.patch.object(site_menu, "MENU_REPO", cls.site)]
        for p in cls.patches:
            p.start()
        bh.build_index()
        cls.recs = bs.records()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.tmp.cleanup()

    def mine(self, kind: str) -> list[dict]:
        return [r for r in self.recs if r["meta"]["body"] == "test-board" and r["meta"]["type"] == kind]

    def test_its_meeting_and_turns_are_records(self):
        [meeting] = self.mine("meeting")
        self.assertEqual(meeting["meta"]["href"], "test-board/2099-01-01/index.html")
        self.assertEqual(meeting["meta"]["title"], "January 1, 2099: Fake Meeting #1")
        self.assertIn("Test Board", meeting["content"])
        self.assertEqual(len(self.mine("turn")), len(turns(self.folder)))
        self.assertFalse(self.mine("report"), "only the RABRC adds report records")

    def test_the_search_page_has_its_group_and_lists_it_without_javascript(self):
        page = (self.site / "search.html").read_text(encoding="utf-8")  # written by build_index
        data = json.loads(page.split('id="search-data">', 1)[1].split("</script>", 1)[0])
        self.assertEqual([b["slug"] for b in data["bodies"]], ["council", "rabrc", "test-board"])
        noscript = page.split("<noscript>", 1)[1].split("</noscript>", 1)[0]
        self.assertIn('<a href="test-board/index.html">Test Board</a>', noscript)
        self.assertIn('href="test-board/2099-01-01/index.html">January 1, 2099: Fake Meeting #1</a>', noscript)
        bar = (self.site / "test-board" / "2099-01-01" / "index.html").read_text(encoding="utf-8")
        self.assertIn('action="../../search.html"', bar)

    @unittest.skipUnless(HAS_PAGEFIND, "Pagefind is not installed here (npm ci --prefix scripts)")
    def test_check_fails_when_the_index_is_stale_or_missing(self):
        quiet = io.StringIO()
        with redirect_stderr(quiet), redirect_stdout(quiet):
            self.assertEqual(bs.check(), 1)  # the copy has no pagefind/ folder
            bs.main([])
            self.assertEqual(bs.check(), 0)
            self.assertEqual(sorted(p.name for p in (self.site / "pagefind").iterdir()), ["council", "rabrc", "test-board"])
            self.assertTrue((self.site / "pagefind" / "test-board" / "pagefind.js").is_file())
            bs.main([])  # a second build gives the same bytes
            self.assertEqual(bs.check(), 0)
            p = self.folder / "transcript" / "turns.csv"
            p.write_text(p.read_text(encoding="utf-8").replace("Thank you", "Thanks"), encoding="utf-8")
            self.assertEqual(bs.check(), 1)
        self.assertIn("pagefind/ is stale or missing", quiet.getvalue())
        self.assertNotIn("Pagefind failed", quiet.getvalue())


if __name__ == "__main__":
    unittest.main()
