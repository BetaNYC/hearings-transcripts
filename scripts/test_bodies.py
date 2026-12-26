"""The body registry (bodies.json, scripts/bodies.py), the per-body folders, the forwarding pages at
the old hearings/ addresses (moved.json) and the site's internal links. Issue #62.

Standard library only. The fake-body test builds a copy of the site in a temporary folder; the other
tests read the published files and write nothing.

Run from the repository root:  python3 -m unittest scripts/test_bodies.py -v
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import check_links  # noqa: E402
import site_menu  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
MOVED = json.loads((REPO / "moved.json").read_text(encoding="utf-8"))["moved"]
REFRESH = re.compile(r'<meta http-equiv="refresh" content="0; url=([^"]+)">')
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)">')
GOOD = {"slug": "test-board", "kind": "TESTB", "name": "Test Board", "short_name": "Test Board",
        "meeting_noun": "meeting", "source": "https://example.org/test-board", "source_name": "its page",
        "description": "A body for the tests.", "order": 9, "all_link": "All Test Board meetings"}


def registry() -> list[dict]:
    return json.loads((REPO / "bodies.json").read_text(encoding="utf-8"))["bodies"]


class Registry(unittest.TestCase):
    def test_published_registry_is_valid(self):
        rows = bodies.load(REPO)
        self.assertEqual([b["slug"] for b in rows], ["council", "rabrc"])
        self.assertEqual(bodies.by_kind(REPO, "Council")["slug"], "council")
        self.assertEqual(bodies.by_kind(REPO, "RABRC")["meeting_suffix"], "-rabrc")

    def test_refuses_bad_rows(self):
        council = registry()[0]
        bad = [
            [],
            [{**GOOD}],  # no Council body
            [council, {**GOOD, "slug": "council"}],  # slug used twice
            [council, {**GOOD, "kind": "Council"}],  # kind used twice
            [council, {**GOOD, "order": council["order"]}],
            [council, {**GOOD, "slug": "Test Board"}],
            [council, {**GOOD, "slug": "hearings"}],  # the old folder, now forwarding pages only
            [council, {**GOOD, "source": "http://example.org"}],
            [council, {**GOOD, "meeting_suffix": "rabrc"}],
            [council, {k: v for k, v in GOOD.items() if k != "name"}],
            [council, {**GOOD, "colour": "blue"}],
            [council, {**GOOD, "order": "9"}],
        ]
        for rows in bad:
            with self.subTest(rows=rows[-1] if rows else rows), self.assertRaises(bodies.RegistryError):
                bodies.check(rows)
        self.assertEqual(len(bodies.check([council, GOOD])), 2)

    def test_folder_name_strips_only_a_trailing_suffix(self):
        rabrc = bodies.by_slug(REPO, "rabrc")
        self.assertEqual(bodies.folder_name(rabrc, "2021-01-27-rabrc"), "2021-01-27")
        self.assertEqual(bodies.folder_name(rabrc, "2099-01-01-rabrc-test"), "2099-01-01-rabrc-test")
        council = bodies.by_slug(REPO, "council")
        self.assertEqual(bodies.folder_name(council, "2026-09-30-technology-311"), "2026-09-30-technology-311")

    def test_unknown_body_kind_names_the_fix(self):
        with self.assertRaisesRegex(bodies.RegistryError, "add a row for the body first"):
            bodies.meeting_rel(REPO, {"slug": "2099-01-01-x", "body_kind": "NOPE"})


class Folders(unittest.TestCase):
    def test_every_meeting_is_in_its_own_bodys_folder(self):
        found = bodies.meetings(REPO)  # raises on a meeting in the wrong body's folder
        self.assertEqual(len(found), 18)
        for body, slug, d in found:
            meta = json.loads((d / "hearing.json").read_text(encoding="utf-8"))
            with self.subTest(slug=slug):
                self.assertEqual(bodies.kind_of(meta), body["kind"])
                self.assertEqual(d.parent.name, body["slug"])
        kinds = {b["slug"]: sorted(s for bb, s, _ in found if bb is b or bb["slug"] == b["slug"]) for b in bodies.load(REPO)}
        self.assertTrue(all(s.endswith("-rabrc") for s in kinds["rabrc"]))
        self.assertFalse(any(s.endswith("-rabrc") for s in kinds["council"]))

    def test_a_meeting_in_the_wrong_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "council" / "2021-01-27").mkdir(parents=True)
            shutil.copy(REPO / "rabrc" / "2021-01-27" / "hearing.json", site / "council" / "2021-01-27")
            with self.assertRaisesRegex(bodies.RegistryError, "is not 'Council'"):
                bodies.meetings(site)
            (site / "rabrc").mkdir()
            (site / "council" / "2021-01-27").rename(site / "rabrc" / "wrong-name")
            with self.assertRaisesRegex(bodies.RegistryError, "belongs in rabrc/2021-01-27/"):
                bodies.meetings(site)

    def test_nothing_is_left_in_the_old_folder_but_forwarding_pages(self):
        for p in (REPO / "hearings").rglob("*"):
            if p.is_file():
                with self.subTest(p=p.relative_to(REPO).as_posix()):
                    self.assertEqual(p.suffix, ".html")
                    self.assertIn('<meta name="robots" content="noindex">', p.read_text(encoding="utf-8"))


class Forwarding(unittest.TestCase):
    def test_every_old_folder_is_in_moved_json(self):
        # The 17 meetings published before the move (2026-12-18). The list is closed: a meeting added
        # later, whatever its date, never had a hearings/ address.
        slugs = {s for _, s, _ in bodies.meetings(REPO)}
        old_slugs = {o.removeprefix("hearings/").removesuffix("/") for o in MOVED}
        self.assertEqual(len(MOVED), 17)
        self.assertEqual(old_slugs - slugs, set())
        for old, new in MOVED.items():
            meta = json.loads((REPO / new / "hearing.json").read_text(encoding="utf-8"))
            self.assertEqual(old, f"hearings/{meta['slug']}/")
            self.assertEqual(new, bodies.meeting_rel(REPO, meta))

    def test_every_old_address_forwards_to_a_page_that_exists(self):
        n = 0
        for old, new in MOVED.items():
            pages = [old + "index.html"] + [old + p.relative_to(REPO / new).as_posix()
                                            for p in sorted((REPO / new).rglob("*.html"))
                                            if p.relative_to(REPO / new).as_posix() != "index.html"]
            for page in pages:
                n += 1
                path = REPO / page
                with self.subTest(page=page):
                    self.assertTrue(path.is_file())
                    text = path.read_text(encoding="utf-8")
                    self.assertIn('<meta name="robots" content="noindex">', text)
                    target = REFRESH.search(text).group(1)
                    self.assertIn(f'<a href="{target}">', text)  # a plain link for anyone not moved
                    file_part, _, anchor = target.partition("#")
                    dest = (path.parent / file_part).resolve()
                    self.assertTrue(dest.is_file(), target)
                    self.assertFalse(dest.is_relative_to((REPO / "hearings").resolve()), target)
                    if anchor:
                        self.assertIn(f'id="{anchor}"', dest.read_text(encoding="utf-8"))
                    canon = CANONICAL.search(text).group(1)
                    self.assertTrue(canon.startswith(bodies.SITE), canon)
                    self.assertEqual(canon.removeprefix(bodies.SITE).partition("#")[0],
                                     dest.relative_to(REPO.resolve()).as_posix())
        self.assertGreater(n, 80)

    def test_each_old_meeting_folder_goes_to_that_meeting(self):
        for old, new in MOVED.items():
            text = (REPO / old / "index.html").read_text(encoding="utf-8")
            slug = old.removeprefix("hearings/").removesuffix("/")
            self.assertIn(bodies.meeting_page(REPO, slug), REFRESH.search(text).group(1))

    def test_404_page_carries_the_whole_map(self):
        text = (REPO / "404.html").read_text(encoding="utf-8")
        m = re.search(r"const MOVED = (\{.*?\});", text)
        self.assertEqual(json.loads(m.group(1)), MOVED)
        # Served at any depth: absolute links only, or the site's path from the domain root (NYSDS, issue #76).
        self.assertNotRegex(text, r'(?:href|src)="(?!https://|/)')

    def test_forwards_rebuild_unchanged(self):
        written = {}
        bodies.write_forwards(REPO, lambda new: bh.meeting_page(
            json.loads((REPO / new / "hearing.json").read_text(encoding="utf-8"))["slug"]),
            lambda path, text: written.__setitem__(path, text))
        for path, text in written.items():
            self.assertEqual(path.read_text(encoding="utf-8"), text, path.relative_to(REPO).as_posix())


class Links(unittest.TestCase):
    def test_no_broken_internal_links(self):
        self.assertEqual(check_links.broken_links(REPO), [])

    def test_checker_finds_a_broken_link_and_a_missing_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "a").mkdir()
            (site / "index.html").write_text('<p id="x"><a href="a/">ok</a> <a href="#x">ok</a> '
                                             '<a href="nope.csv">bad</a> <a href="index.html#y">bad</a> '
                                             '<a href="/abs.html">bad</a></p>', encoding="utf-8")
            (site / "a" / "index.html").write_text('<a href="../index.html#x">ok</a>', encoding="utf-8")
            bad = check_links.broken_links(site)
        self.assertEqual(len(bad), 3, bad)


def copy_site(dst: Path) -> None:
    """A working copy of the site to build in: text files copied, audio and documents linked (the
    build only reads their sizes and never writes them)."""
    def copy(src, d):
        if Path(src).suffix.lower() in (".opus", ".pdf", ".docx", ".mp3"):
            os.symlink(os.path.abspath(src), d)
        else:
            shutil.copy2(src, d)
    shutil.copytree(REPO, dst, copy_function=copy,
                    ignore=shutil.ignore_patterns(".git", "__pycache__", "tests", "node_modules", "pagefind"))


class FakeBody(unittest.TestCase):
    """A third body needs a registry row, a folder of meetings and their metadata: no code change. It is
    not the Council but holds "hearings" (meeting_noun), so its pages must say "hearing" (issue #64: the
    noun came from "Council or not?" before)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = Path(cls.tmp.name) / "site"
        copy_site(cls.site)
        reg = json.loads((cls.site / "bodies.json").read_text(encoding="utf-8"))
        reg["bodies"].append({**GOOD, "meeting_suffix": "-test-board", "meeting_noun": "hearing",
                              "all_link": "All Test Board hearings"})
        (cls.site / "bodies.json").write_text(json.dumps(reg, indent=2), encoding="utf-8")
        d = cls.site / "test-board" / "2099-01-01"
        shutil.copytree(cls.site / "rabrc" / "2021-01-27", d, symlinks=True)
        h = json.loads((d / "hearing.json").read_text(encoding="utf-8"))
        h.update(slug="2099-01-01-test-board", body_kind="TESTB", body="Test Board", date="2099-01-01",
                 title="Fake Meeting #1")
        (d / "hearing.json").write_text(json.dumps(h, indent=2), encoding="utf-8")
        cls.patches = [mock.patch.object(bh, "REPO", cls.site), mock.patch.object(bh, "log"),
                       mock.patch.object(site_menu, "MENU_REPO", cls.site)]
        for p in cls.patches:
            p.start()
        bh.build_index()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.tmp.cleanup()

    def test_the_new_body_is_found_in_its_folder(self):
        found = {s: d for _, s, d in bodies.meetings(self.site)}
        self.assertEqual(found["2099-01-01-test-board"], self.site / "test-board" / "2099-01-01")
        self.assertEqual(bh.hearing_slugs()[0], "2099-01-01-test-board")

    def test_front_page_has_a_section_for_it(self):
        index = (self.site / "index.html").read_text(encoding="utf-8")
        sec = index.split('id="b-test-board"', 1)[1].split("</section>", 1)[0]
        self.assertIn('href="test-board/index.html">All Test Board hearings</a>', sec)
        self.assertIn("1 hearing transcribed here, on January 1, 2099.", sec)
        self.assertIn('href="test-board/2099-01-01/index.html">January 1, 2099: Fake Meeting #1</a>', sec)  # names.py
        self.assertLess(index.index('id="b-rabrc"'), index.index('id="b-test-board"'))  # registry order

    def test_its_page_lists_only_its_meetings(self):
        page = (self.site / "test-board" / "index.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Test Board</h1>", page)
        self.assertIn('href="2099-01-01/transcript/transcript-clean.txt"', page)
        self.assertIn('href="2099-01-01/index.html">Speakers and downloads</a>', page)
        self.assertEqual(page.count('<article class="card"'), 1)
        self.assertIn('href="../test-board/index.html" aria-current="page">Test Board</a>', page)  # in the menu
        meeting = (self.site / "test-board" / "2099-01-01" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="h-2099-01-01-test-board"', meeting)
        self.assertIn('href="../../test-board/index.html">All Test Board hearings</a>', meeting)
        for b in ("council", "rabrc"):
            self.assertNotIn("test-board", (self.site / b / "index.html").read_text(encoding="utf-8").split("<main")[1].split("</main>")[0])

    def test_its_pages_call_its_meetings_hearings(self):
        """The noun comes from bodies.json meeting_noun, not from whether the body is the Council."""
        page = (self.site / "test-board" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<h2 id="meetings">Every hearing on this site, newest first</h2>', page)
        meeting = (self.site / "test-board" / "2099-01-01" / "index.html").read_text(encoding="utf-8")
        self.assertIn(">Hearing README</a>", meeting)
        self.assertIn(">Hearing metadata</a>", meeting)
        self.assertIn("documents for the Test Board hearing of January 1, 2099: Fake Meeting #1.", meeting)
        self.assertIn("<title>January 1, 2099: Fake Meeting #1 · Test Board · BetaNYC</title>", meeting)
        for word in ("Meeting README", "Meeting metadata", "Test Board meeting"):
            self.assertNotIn(word, meeting)
        # Not the Council, so the page's warning is the non-Council one: no Legistar check is claimed.
        self.assertIn(bh.esc(bh.BOARD_PAGE_NOTE), meeting)
        self.assertNotIn("Legistar", meeting.split("<main", 1)[1])

    def test_built_site_has_no_broken_links(self):
        self.assertEqual(check_links.broken_links(self.site), [])


if __name__ == "__main__":
    unittest.main()
