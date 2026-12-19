"""Tests for build_qa.py and the City Q&A page it built. Standard library only.

Run from the repository root:  python3 -m unittest discover -s scripts -v
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_qa as bq
from test_build import relative_links

REPO = Path(__file__).resolve().parent.parent
SLUG = "2026-10-05-committee-of-the-whole-ai"
H = REPO / "council" / SLUG
CFG_PATH = REPO / "scripts" / "meta" / f"{SLUG}-city-qa.json"
CFG = json.loads(CFG_PATH.read_text())
PAGE = H / CFG["page"]
TURNS = {t["turn_id"]: t for t in json.loads((H / "transcript" / "turns.json").read_text())}


class UnitTests(unittest.TestCase):
    def test_hms_to_sec(self):
        self.assertEqual(bq.hms_to_sec("05:33:03"), 5 * 3600 + 33 * 60 + 3)

    def test_turn_at_picks_the_turn_speaking(self):
        ts = [{"turn_id": 1, "start_sec": 0}, {"turn_id": 2, "start_sec": 100}, {"turn_id": 3, "start_sec": 200}]
        self.assertEqual(bq.turn_at(ts, "00:01:40")["turn_id"], 2)
        self.assertEqual(bq.turn_at(ts, "00:03:18")["turn_id"], 2)
        self.assertEqual(bq.turn_at(ts, "00:03:19")["turn_id"], 3)  # one second of slack for rounded times
        self.assertEqual(bq.turn_at(ts, "00:00:00")["turn_id"], 1)


class ConfigTests(unittest.TestCase):
    def all_ids(self) -> list[int]:
        by_id = TURNS
        ids = list(CFG["opening"]["turns"])
        for s in CFG["sections"]:
            ids += [t["turn_id"] for t in bq.section_turns(by_id, s)]
        return ids

    def test_no_turn_shown_twice(self):
        ids = self.all_ids()
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_turn_exists_and_is_inside_the_panel(self):
        lo, hi = bq.hms_to_sec(CFG["panel"]["start_hms"]), bq.hms_to_sec(CFG["panel"]["end_hms"])
        for i in self.all_ids():
            self.assertIn(i, TURNS)
            self.assertTrue(lo <= TURNS[i]["start_sec"] <= hi, i)

    def test_question_times_fall_inside_their_section(self):
        for s in CFG["sections"]:
            ts = bq.section_turns(TURNS, s)
            for hms, _ in s["questions"]:
                sec = bq.hms_to_sec(hms)
                self.assertTrue(ts[0]["start_sec"] - 1 <= sec <= ts[-1]["end_sec"], (s["id"], hms))

    def test_officials_spoke(self):
        spoke = {t["speaker_name"] for t in TURNS.values()}
        for o in CFG["officials"]:
            if o["name"] != "Carlos Ortiz":
                self.assertIn(o["name"], spoke)

    def test_section_ids_unique(self):
        ids = [s["id"] for s in CFG["sections"]]
        self.assertEqual(len(ids), len(set(ids)))


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text()

    def test_page_is_current(self):
        before = self.html
        bq.build(CFG_PATH)
        self.assertEqual(PAGE.read_text(), before, "city-qa.html is stale: rerun build_qa.py")

    def test_every_in_page_link_has_a_target(self):
        ids = set(re.findall(r'id="([^"]+)"', self.html))
        for ref in re.findall(r'href="#([^"]+)"', self.html):
            self.assertIn(ref, ids)

    def test_relative_links_resolve(self):
        for rel in relative_links(self.html):
            self.assertTrue((PAGE.parent / rel).resolve().exists(), rel)

    def test_every_answer_is_verbatim(self):
        for tid, text in re.findall(r'<div class="turn[^"]*" id="t(\d+)">.*?<p>(.*?)</p>', self.html, re.S):
            import html as h
            self.assertEqual(h.unescape(text), TURNS[int(tid)]["text_clean"])

    def test_city_turns_are_shaded(self):
        names = {o["name"] for o in CFG["officials"]}
        for tid in re.findall(r'<div class="turn city" id="t(\d+)">', self.html):
            t = TURNS[int(tid)]
            self.assertTrue(t["speaker_name"] in names or str(tid) in CFG["speaker_notes"], tid)

    def test_linked_from_gallery_officials_and_home(self):
        for p, href in ((H / "wordclouds" / "index.html", "../city-qa.html"),
                        (H / "wordclouds" / "city-officials.html", "../city-qa.html"),
                        (H / "index.html", "city-qa.html"),
                        (REPO / "council" / "index.html", f"{SLUG}/city-qa.html")):
            self.assertIn(f'href="{href}"', p.read_text(), p)


class Page311Tests(unittest.TestCase):
    """The 2026-09-30 311 hearing's City Q&A page (built with the optional topic and opening.summary keys)."""

    SLUG = "2026-09-30-technology-311"

    @classmethod
    def setUpClass(cls):
        cls.h = REPO / "council" / cls.SLUG
        cls.cfg_path = REPO / "scripts" / "meta" / f"{cls.SLUG}-city-qa.json"
        cls.cfg = json.loads(cls.cfg_path.read_text())
        cls.page = cls.h / cls.cfg["page"]
        cls.html = cls.page.read_text()
        cls.turns = {t["turn_id"]: t for t in json.loads((cls.h / "transcript" / "turns.json").read_text())}

    def test_page_is_current(self):
        before = self.html
        bq.build(self.cfg_path)
        self.assertEqual(self.page.read_text(), before, "city-qa.html is stale: rerun build_qa.py")

    def test_turns_shown_once_and_inside_the_panel(self):
        ids = list(self.cfg["opening"]["turns"])
        for s in self.cfg["sections"]:
            ids += [t["turn_id"] for t in bq.section_turns(self.turns, s)]
        self.assertEqual(len(ids), len(set(ids)))
        lo, hi = bq.hms_to_sec(self.cfg["panel"]["start_hms"]), bq.hms_to_sec(self.cfg["panel"]["end_hms"])
        for i in ids:
            self.assertTrue(lo <= self.turns[i]["start_sec"] <= hi, i)

    def test_question_and_followup_times_land_in_the_panel(self):
        for s in self.cfg["sections"]:
            ts = bq.section_turns(self.turns, s)
            for hms, _ in s["questions"]:
                sec = bq.hms_to_sec(hms)
                self.assertTrue(ts[0]["start_sec"] - 1 <= sec <= ts[-1]["end_sec"], (s["id"], hms))
        promise = re.compile(r"get back to you|come back|check that|double-check|work with you|we'll get back", re.I)
        for who, _, _, hms in self.cfg["followups"]:
            t = bq.turn_at(list(self.turns.values()), hms)
            # A promise inside a two-voice turn may sit in a turn credited to the questioner, so the
            # turn must be the official's or a mixed one, and must hold the promise itself.
            self.assertTrue(t["speaker_name"] == who or t.get("mixed") in (True, "true"), hms)
            self.assertRegex(t["text_clean"], promise, hms)

    def test_every_answer_is_verbatim(self):
        import html as h
        for tid, text in re.findall(r'<div class="turn[^"]*" id="t(\d+)">.*?<p>(.*?)</p>', self.html, re.S):
            self.assertEqual(h.unescape(text), self.turns[int(tid)]["text_clean"])

    def test_officials_spoke_and_city_turns_are_shaded(self):
        names = {o["name"] for o in self.cfg["officials"]}
        spoke = {t["speaker_name"] for t in self.turns.values()}
        self.assertTrue(names <= spoke)
        for tid in re.findall(r'<div class="turn city" id="t(\d+)">', self.html):
            self.assertIn(self.turns[int(tid)]["speaker_name"], names, tid)

    def test_linked_from_gallery_and_home(self):
        for p, href in ((self.h / "wordclouds" / "index.html", "../city-qa.html"),
                        (self.h / "index.html", "city-qa.html"),
                        (REPO / "council" / "index.html", f"{self.SLUG}/city-qa.html")):
            self.assertIn(f'href="{href}"', p.read_text(), p)

    def test_topic_and_opening_summary_used(self):
        self.assertIn("hearing on the 311 system", self.html)
        self.assertIn("Read Joe Morrisroe&#x27;s opening statement for OTI (", self.html)
        self.assertNotIn("Sarah Milstein", self.html)

    def test_every_in_page_link_has_a_target_and_relative_links_resolve(self):
        ids = set(re.findall(r'id="([^"]+)"', self.html))
        for ref in re.findall(r'href="#([^"]+)"', self.html):
            self.assertIn(ref, ids)
        for rel in relative_links(self.html):
            self.assertTrue((self.page.parent / rel).resolve().exists(), rel)


DRAFT_SLUGS = (
    "2026-03-02-technology-facial-recognition-technology-collection",
    "2026-03-18-technology-preliminary-budget-hearing-technology",
    "2026-04-29-technology-protections-against-harassment-digital",
    "2026-06-24-technology-artificial-intelligence-student-data",
    "2026-09-09-technology-911-emergency-system-outage",
)


class DraftPageTests(unittest.TestCase):
    """The 2026 Technology backfill's City Q&A pages: drafts, marked as such on the page (#27)."""

    def each(self):
        for slug in DRAFT_SLUGS:
            cfg_path = REPO / "scripts" / "meta" / f"{slug}-city-qa.json"
            if not cfg_path.is_file():
                continue
            cfg = json.loads(cfg_path.read_text())
            h = REPO / "council" / slug
            page = h / cfg["page"]
            turns = {t["turn_id"]: t for t in json.loads((h / "transcript" / "turns.json").read_text())}
            yield slug, cfg_path, cfg, page, page.read_text(), turns

    def test_found_every_draft(self):
        self.assertEqual(len(list(self.each())), len(DRAFT_SLUGS))

    def test_page_is_current(self):
        for slug, cfg_path, _, page, html, _ in self.each():
            bq.build(cfg_path)
            self.assertEqual(page.read_text(), html, f"{slug}: city-qa.html is stale: rerun build_qa.py")

    def test_says_draft_on_the_page(self):
        for slug, _, cfg, _, html, _ in self.each():
            self.assertIs(cfg.get("draft"), True, slug)
            self.assertIn('<p class="draft" role="note"><strong>Draft, not yet checked by a person.</strong>', html, slug)
            self.assertIn("<strong>This page is a draft.</strong>", html, slug)

    def test_turns_shown_once_and_inside_the_panel(self):
        for slug, _, cfg, _, _, turns in self.each():
            ids = list(cfg["opening"]["turns"])
            for s in cfg["sections"]:
                ids += [t["turn_id"] for t in bq.section_turns(turns, s)]
            self.assertEqual(len(ids), len(set(ids)), slug)
            lo, hi = bq.hms_to_sec(cfg["panel"]["start_hms"]), bq.hms_to_sec(cfg["panel"]["end_hms"])
            for i in ids:
                self.assertTrue(lo <= turns[i]["start_sec"] <= hi, (slug, i))

    def test_question_times_fall_inside_their_section(self):
        for slug, _, cfg, _, _, turns in self.each():
            for s in cfg["sections"]:
                ts = bq.section_turns(turns, s)
                for hms, _ in s["questions"]:
                    sec = bq.hms_to_sec(hms)
                    self.assertTrue(ts[0]["start_sec"] - 1 <= sec <= ts[-1]["end_sec"], (slug, s["id"], hms))

    def test_followups_point_at_the_promise(self):
        # Each follow-up's time lands on a turn by the person named, or on a mixed,
        # low-confidence or annotated turn (the "who" column then says so).
        for slug, _, cfg, _, _, turns in self.each():
            for who, _, _, hms in cfg["followups"]:
                t = bq.turn_at(list(turns.values()), hms)
                ok = who.startswith(t["speaker_name"]) and "credits to" not in who
                ok = ok or t.get("mixed") in (True, "true") or t["confidence"] == "low"
                ok = ok or str(t["turn_id"]) in cfg["speaker_notes"]
                self.assertTrue(ok, (slug, who, hms, t["speaker_name"]))

    def test_officials_spoke_and_city_turns_are_shaded(self):
        for slug, _, cfg, _, html, turns in self.each():
            names = {o["name"] for o in cfg["officials"]}
            self.assertTrue(names <= {t["speaker_name"] for t in turns.values()}, slug)
            for tid in re.findall(r'<div class="turn city" id="t(\d+)">', html):
                t = turns[int(tid)]
                self.assertTrue(t["speaker_name"] in names or "administration" in cfg["speaker_notes"].get(tid, ""),
                                (slug, tid))

    def test_mixed_and_uncertain_turns_carry_a_note(self):
        for slug, _, cfg, _, _, turns in self.each():
            ids = list(cfg["opening"]["turns"])
            for s in cfg["sections"]:
                ids += [t["turn_id"] for t in bq.section_turns(turns, s)]
            for i in ids:
                if turns[i].get("mixed") in (True, "true") or turns[i]["confidence"] == "low":
                    self.assertIn(str(i), cfg["speaker_notes"], (slug, i))

    def test_every_answer_is_verbatim_and_links_resolve(self):
        import html as h
        for slug, _, _, page, html, turns in self.each():
            for tid, text in re.findall(r'<div class="turn[^"]*" id="t(\d+)">.*?<p>(.*?)</p>', html, re.S):
                self.assertEqual(h.unescape(text), turns[int(tid)]["text_clean"], (slug, tid))
            ids = set(re.findall(r'id="([^"]+)"', html))
            for ref in re.findall(r'href="#([^"]+)"', html):
                self.assertIn(ref, ids, slug)
            for rel in relative_links(html):
                self.assertTrue((page.parent / rel).resolve().exists(), (slug, rel))

    def test_linked_from_home(self):
        home = (REPO / "council" / "index.html").read_text()
        for slug, *_ in self.each():
            self.assertTrue(f'href="{slug}/city-qa.html"' in home, slug)
            self.assertIn('href="city-qa.html"', (REPO / "council" / slug / "index.html").read_text(), slug)


if __name__ == "__main__":
    unittest.main()
