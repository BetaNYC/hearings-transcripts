"""Tests for build_hearing.py and the files it built. Standard library only.

Run from the repository root:  python3 -m unittest discover -s scripts -v
"""

from __future__ import annotations

import csv
import functools
import http.server
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import build_hearing as bh

REPO = Path(__file__).resolve().parent.parent
SLUG = "2026-10-05-committee-of-the-whole-ai"
H = REPO / "council" / SLUG
T = H / "transcript"
EXPECTED_TURNS = 830
EPS = 0.002


def load_turns():
    return json.loads((T / "turns.json").read_text(encoding="utf-8"))


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.imgs, self.headings = [], [], []
        self.lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        for key in ("href", "src"):
            if key in a:
                self.links.append(a[key])
        if tag == "img":
            self.imgs.append(a)
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))


def relative_links(html_text: str) -> list[str]:
    p = LinkParser()
    p.feed(html_text)
    out = []
    for link in p.links:
        u = urllib.parse.urlparse(link)
        if u.scheme or u.netloc or link.startswith(("#", "mailto:")):
            continue
        out.append(urllib.parse.unquote(u.path))
    return out


class UnitTests(unittest.TestCase):
    def test_merge_turns_gap_and_cluster(self):
        segs = [
            {"start": 0, "end": 2, "speaker": 1},
            {"start": 6.9, "end": 8, "speaker": 1},   # gap 4.9 s, same cluster -> merge
            {"start": 13, "end": 14, "speaker": 1},   # gap 5.0 s -> new turn
            {"start": 14.5, "end": 15, "speaker": 2},  # new cluster -> new turn
        ]
        turns = bh.merge_turns(segs)
        self.assertEqual([len(t["segments"]) for t in turns], [2, 1, 1])
        self.assertEqual(turns[0]["end"], 8)

    def test_display_name(self):
        self.assertEqual(bh.display_name("Julie Menin", "Speaker", "high"), "Speaker Julie Menin")
        self.assertEqual(bh.display_name("Gale Brewer", "Council Member", "low"), "CM Gale Brewer [?]")
        self.assertEqual(bh.display_name("Logan Graham", "Witness — Anthropic", "medium"), "Logan Graham (Anthropic)")
        self.assertEqual(bh.display_name("Alex Bores", "NY State Assembly Member, AD 73", "high"),
                         "Alex Bores (NY State Assembly Member, AD 73)")
        self.assertEqual(bh.display_name("Committee Counsel", "Committee Counsel", "low"), "Committee Counsel [?]")

    def test_categorize(self):
        c = bh.categorize
        self.assertEqual(c("Julie Menin", "Speaker"), "council")
        self.assertEqual(c("Committee Counsel", "Committee Counsel"), "council-staff")
        self.assertEqual(c("Morgan Dwyer", "Witness — OpenAI"), "ai-company")
        self.assertEqual(c("Gabriela Castillo Madrid", "Witness — SpaceXAI"), "ai-company")
        self.assertEqual(c("Devin Kim", "Witness — former xAI employee"), "witness")
        self.assertEqual(c("Sarah Milstein", "Witness — OTI"), "city-official")
        for org in ("HPD", "NYPD", "FDNY", "NYC Public Schools", "Commission on Gender Equity (CGE)",
                    "Mayor's Office to End Domestic and Gender-Based Violence (ENDGBV)"):
            self.assertEqual(c("A Witness", f"Witness — {org}"), "city-official", org)
        self.assertEqual(c("Kristen Gonzalez", "NY State Senator, SD 59"), "state-or-other-elected")
        self.assertEqual(c("Jumaane Williams", "NYC Public Advocate"), "state-or-other-elected")
        self.assertEqual(c("Noel Hidalgo", "Witness — BetaNYC"), "witness")
        self.assertEqual(c("Unidentified Witness", "Witness — company panel"), "unidentified")
        self.assertEqual(c("Unidentified", "Unidentified"), "unidentified")
        with self.assertRaises(ValueError):
            c("Someone", "Mayor")

    def test_categorize_board_roles(self):
        """Issue #45: City board meetings (RABRC first). Every role form in the RABRC speaker labels."""
        c = bh.categorize
        for role in ("RABRC Chair, Mayor's Office of Operations", "RABRC member, City Council",
                     "RABRC member, Law Department", "RABRC member, OMB", "RABRC member, DoITT",
                     "RABRC member, OTI", "RABRC member", "RABRC advisory member, DORIS",
                     "RABRC advisory member, Chief Efficiency Officer"):
            self.assertEqual(c("A Person", role), "board-member", role)
        # The City Council's seat on a board is not a Council Member.
        self.assertNotEqual(c("A Person", "RABRC member, City Council"), "council")
        self.assertEqual(c("A Person", "Mayor's Office of Operations staff"), "city-official")
        self.assertEqual(c("A Person", "Witness — Reinvent Albany"), "witness")
        self.assertEqual(c("Unidentified", "Unidentified"), "unidentified")
        for role in ("RABRC", "RABRC observer", "RABRC member,", "XYZ member, OMB", "rabrc member, OMB",
                     "Mayor's Office of Operations"):
            with self.assertRaises(ValueError, msg=role):
                c("A Person", role)

    def test_board_member_category_listed_only_when_present(self):
        """A Council hearing's README category table is unchanged by the board-member category; a
        board meeting's table lists it with its count."""
        meta = json.loads((H / "hearing.json").read_text(encoding="utf-8"))
        with open(H / "speakers.csv", encoding="utf-8", newline="") as f:
            speakers = list(csv.DictReader(f))
        manifest = bh.read_manifest(H)
        council = bh.hearing_readme(meta, meta["stats"], speakers, manifest)
        self.assertNotIn("`board-member`", council)
        board = bh.hearing_readme(meta, meta["stats"], speakers + [{"category": "board-member"}], manifest)
        self.assertIn("| `board-member` | Board or advisory member | 1 |", board)

    def test_readmes_rebuild_unchanged(self):
        """Every published hearing's README is exactly what hearing_readme() writes from its
        hearing.json, speakers.csv, legistar/manifest.csv and documents/manifest.csv, so a change to
        the build that alters a Council hearing's or a board meeting's README fails here."""
        for slug in bh.hearing_slugs():
            h = bh.meeting_dir(slug)
            meta = json.loads((h / "hearing.json").read_text(encoding="utf-8"))
            with open(h / "speakers.csv", encoding="utf-8", newline="") as f:
                speakers = list(csv.DictReader(f))
            self.assertEqual(bh.hearing_readme(meta, meta["stats"], speakers, bh.read_manifest(h), bh.read_documents(h)),
                             (h / "README.md").read_text(encoding="utf-8"), slug)

    def test_cards_rebuild_unchanged(self):
        """Every meeting's own page holds exactly what hearing_card() writes now (issue #46: making the
        Legistar fields optional must not change a Council hearing's card; issue #63: the card is the
        meeting's page)."""
        for slug in bh.hearing_slugs():
            self.assertIn(bh.hearing_card(slug), (bh.meeting_dir(slug) / "index.html").read_text(encoding="utf-8"), slug)

    def test_pending_caveats_toggle(self):
        meta = {"video": {"archive_playable": False}, "media": {"audio_mp3": {"release_published": False}}}
        self.assertTrue(bh.archive_note(meta) and bh.release_note(meta))
        meta["video"]["archive_playable"] = True
        meta["media"]["audio_mp3"]["release_published"] = True
        self.assertEqual((bh.archive_note(meta), bh.release_note(meta)), ("", ""))

    def test_vtt_timestamp(self):
        self.assertEqual(bh.vtt_ts(36492.4806), "10:08:12.481")
        self.assertEqual(bh.hms(103.999), "00:01:43")


class BuiltFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.turns = load_turns()

    def test_turn_count(self):
        self.assertEqual(len(self.turns), EXPECTED_TURNS)
        self.assertEqual([t["turn_id"] for t in self.turns], list(range(EXPECTED_TURNS)))

    def test_turn_starts_match_transcript_prefixes(self):
        for name in ("transcript.txt", "transcript-clean.txt"):
            parsed = bh.parse_transcript(T / name)
            self.assertEqual(len(parsed), EXPECTED_TURNS, name)
            for t, (prefix, rest) in zip(self.turns, parsed):
                self.assertEqual(prefix, t["start_hms"], f"{name} turn {t['turn_id']}")
                self.assertEqual(prefix, bh.hms(t["start_sec"]))
                self.assertTrue(rest.startswith(bh.display_name(t["speaker_name"], t["speaker_role"],
                                                                t["confidence"]) + ": "))

    def test_turns_csv(self):
        with open(T / "turns.csv", encoding="utf-8", newline="") as f:
            r = csv.DictReader(f)
            self.assertEqual(r.fieldnames, bh.TURN_FIELDS)
            rows = list(r)
        self.assertEqual(len(rows), EXPECTED_TURNS)
        for row, t in zip(rows, self.turns):
            self.assertIn(row["confidence"], bh.VALID_CONFIDENCE)
            self.assertLess(float(row["start_sec"]), float(row["end_sec"]))
            self.assertEqual(row["text_clean"], t["text_clean"])
            self.assertTrue(row["text_clean"].strip() and row["text_unedited"].strip())
        starts = [float(r["start_sec"]) for r in rows]
        self.assertEqual(starts, sorted(starts))

    def test_words_inside_turns(self):
        words = json.loads((T / "words.json").read_text(encoding="utf-8"))
        self.assertGreater(len(words), 80000)
        bounds = {t["turn_id"]: (t["start_sec"], t["end_sec"]) for t in self.turns}
        for w in words:
            s, e = bounds[w["turn_id"]]
            self.assertGreaterEqual(w["start"], s - EPS, w)
            self.assertLessEqual(w["end"], e + EPS, w)
            self.assertLessEqual(w["start"], w["end"], w)

    def test_captions_vtt(self):
        text = (T / "captions.vtt").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("WEBVTT\n"))
        cue_re = re.compile(r"^(\d\d):(\d\d):(\d\d)\.(\d{3}) --> (\d\d):(\d\d):(\d\d)\.(\d{3})$", re.MULTILINE)
        times = []
        for m in cue_re.finditer(text):
            g = [int(x) for x in m.groups()]
            times.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000))
        self.assertGreater(len(times), 5000)
        long_cues = 0
        for i, (s, e) in enumerate(times):
            self.assertLessEqual(s, e, f"cue {i + 1}")
            if i:
                self.assertGreaterEqual(s, times[i - 1][0], f"cue {i + 1} starts before previous")
                self.assertGreaterEqual(s, times[i - 1][1] - 0.0005, f"cue {i} overlaps cue {i + 1}")
            if e - s > bh.MAX_CUE_SEC + 1.5:
                long_cues += 1
        self.assertLess(long_cues / len(times), 0.01, "too many cues over ~7 s")
        blocks = [b for b in text.split("\n\n") if cue_re.search(b)]
        for b in blocks:
            lines = b.split("\n")
            self.assertLessEqual(len(lines) - 2, 2, b)  # id, timing, then at most 2 text lines
            self.assertTrue(lines[2].startswith("<v "), b)

    def test_speakers_sum(self):
        with open(H / "speakers.csv", encoding="utf-8", newline="") as f:
            r = csv.DictReader(f)
            self.assertEqual(r.fieldnames, bh.SPEAKER_FIELDS)
            rows = list(r)
        total = sum(float(x["talk_seconds"]) for x in rows)
        expected = sum(t["end_sec"] - t["start_sec"] for t in self.turns)
        self.assertAlmostEqual(total, expected, delta=1.0)
        self.assertEqual(sum(int(x["turns"]) for x in rows), EXPECTED_TURNS)
        for x in rows:
            self.assertIn(x["category"], bh.CATEGORIES)

    def test_hearing_json(self):
        h = json.loads((H / "hearing.json").read_text(encoding="utf-8"))
        self.assertEqual(h["legistar"]["event_id"], 22752)
        self.assertEqual(len(h["bills"]), 10)
        self.assertEqual(h["stats"]["turns"], EXPECTED_TURNS)
        self.assertEqual(sum(h["stats"]["confidence_counts"].values()), EXPECTED_TURNS)

    def test_legistar_manifest(self):
        with open(H / "legistar" / "manifest.csv", encoding="utf-8", newline="") as f:
            r = csv.DictReader(f)
            self.assertEqual(r.fieldnames, bh.MANIFEST_FIELDS)
            rows = list(r)
        self.assertTrue(rows)
        for row in rows:
            p = H / "legistar" / row["filename"]
            self.assertTrue(p.is_file(), row["filename"])
            self.assertEqual(p.stat().st_size, int(row["bytes"]))
            self.assertTrue(row["legistar_url"].startswith("https://nyc.legistar1.com/"))
        on_disk = {p.name for p in (H / "legistar").iterdir()} - {"manifest.csv"}
        self.assertEqual(on_disk, {r["filename"] for r in rows})

    def test_all_files_under_100mb(self):
        for p in REPO.rglob("*"):
            if p.is_file() and ".git" not in p.parts:
                self.assertLess(p.stat().st_size, bh.MAX_FILE_BYTES, str(p))

    def test_index_relative_links_resolve(self):
        html_text = (REPO / "index.html").read_text(encoding="utf-8")
        links = relative_links(html_text)
        self.assertGreater(len(links), 20)
        for link in links:
            self.assertTrue((REPO / link).is_file(), link)

    def test_meeting_page_accessibility_basics(self):
        html_text = (H / "index.html").read_text(encoding="utf-8")
        p = LinkParser()
        p.feed(html_text)
        self.assertEqual(p.lang, "en")
        self.assertTrue(all(img.get("alt") for img in p.imgs))
        self.assertEqual(p.headings.count(1), 1)
        for a, b in zip(p.headings, p.headings[1:]):
            self.assertLessEqual(b, a + 1, f"heading level skips h{a} -> h{b}")
        self.assertIn('role="img"', html_text)
        self.assertRegex(html_text, r"<svg[^>]+aria-labelledby=")
        self.assertIn("<title id=", html_text)
        self.assertIn("<desc id=", html_text)


class NotHostedTests(unittest.TestCase):
    """2026-09-30: four written-testimony PDFs show a witness's personal contact details. They are
    listed in manifest.csv and linked to the Council's copy, not hosted here."""
    SLUG = "2026-09-30-technology-311"

    def setUp(self):
        self.h = REPO / "council" / self.SLUG
        self.meta = json.loads((REPO / "scripts" / "meta" / f"{self.SLUG}.json").read_text(encoding="utf-8"))
        self.manifest = bh.read_manifest(self.h)

    def test_marked_rows_are_not_in_the_repo(self):
        not_hosted = self.meta["legistar_not_hosted"]
        self.assertEqual(len(not_hosted), 4)
        marked = {m["filename"]: m for m in self.manifest if m["hosted"] == "no"}
        self.assertEqual(set(marked), set(not_hosted))
        for fname, m in marked.items():
            self.assertFalse((self.h / "legistar" / fname).exists(), fname)
            self.assertTrue(m["legistar_url"].startswith("https://nyc.legistar1.com/"))
            self.assertEqual(m["note"], not_hosted[fname])
        for m in self.manifest:
            if m["hosted"] == "yes":
                self.assertTrue((self.h / "legistar" / m["filename"]).is_file(), m["filename"])

    def test_pages_link_to_the_council(self):
        index = (self.h / "index.html").read_text(encoding="utf-8")
        readme = (self.h / "README.md").read_text(encoding="utf-8")
        hearing = json.loads((self.h / "hearing.json").read_text(encoding="utf-8"))
        for m in self.manifest:
            if m["hosted"] == "no":
                self.assertIn(f'<a href="{m["legistar_url"]}">', index)
                self.assertNotIn("legistar/" + m["filename"], index)
        self.assertIn("On the Council's site (not copied here:", index)
        self.assertIn("4 more on the Council's site", index)
        self.assertIn("4 more are listed in `manifest.csv` and link to the Council's site", readme)
        hosted = len({m["filename"] for m in self.manifest if m["hosted"] == "yes"})
        self.assertEqual(hearing["stats"]["legistar_documents"], hosted)

    def test_other_hearings_have_no_not_hosted_columns(self):
        for slug in ("2026-10-05-committee-of-the-whole-ai", "2026-10-16-technology-ai"):
            p = REPO / "council" / slug / "legistar" / "manifest.csv"
            if p.exists():
                header = p.read_text(encoding="utf-8").splitlines()[0]
                self.assertEqual(header, ",".join(bh.MANIFEST_FIELDS), slug)


class UnpublishedAudioTests(unittest.TestCase):
    """A hearing can be built before its Opus audio is published (PIPELINE.md stage 9). Its pages
    then say so instead of linking a file that is not there."""

    def test_pages_say_audio_not_published(self):
        found = 0
        for _, _, hdir in bodies.meetings(REPO):
            index = (hdir / "index.html").read_text(encoding="utf-8")
            meta = json.loads((hdir / "hearing.json").read_text(encoding="utf-8"))
            rel = meta["media"]["audio_opus"]["path"]
            readme = (hdir / "README.md").read_text(encoding="utf-8")
            media = (hdir / "media" / "README.md").read_text(encoding="utf-8")
            if (hdir / rel).is_file():
                self.assertTrue(bh.opus_published(meta), hdir.name)
                self.assertNotIn(bh.OPUS_PENDING_NOTE, readme)
                continue
            found += 1
            self.assertFalse(bh.opus_published(meta), hdir.name)
            self.assertNotIn(f'href="{rel}"', index)
            self.assertIn(bh.OPUS_PENDING_NOTE, readme)
            self.assertIn("not published yet", media)
            self.assertIn("Audio, small (not published yet)", index)


class ServeTests(unittest.TestCase):
    """Serve the repo root as GitHub Pages would and fetch every relative link."""

    def test_served_links_return_200(self):
        handler = functools.partial(QuietHandler, directory=str(REPO))
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}/"
            with urllib.request.urlopen(base + "index.html", timeout=10) as r:
                self.assertEqual(r.status, 200)
                body = r.read().decode("utf-8")
            links = relative_links(body)
            for link in links:
                req = urllib.request.Request(base + urllib.parse.quote(link), method="HEAD")
                with urllib.request.urlopen(req, timeout=10) as r:
                    self.assertEqual(r.status, 200, link)
            print(f"\n  served index.html + {len(links)} relative links: all 200", file=sys.stderr)
        finally:
            srv.shutdown()
            srv.server_close()


class MenuParser(HTMLParser):
    """Collects the site menu (nav#site-menu), the h2 texts and every id on a page."""

    def __init__(self):
        super().__init__()
        self.menu_links, self.ids, self.h2, self.tags = [], [], [], []
        self._depth = 0  # nesting depth inside nav#site-nav
        self._h2 = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "nav" and a.get("id") == "site-menu":
            self._depth = 1
        elif self._depth and tag == "nav":
            self._depth += 1
        if self._depth and tag == "a":
            self.menu_links.append(a["href"])
        if tag == "h2":
            self._h2 = ""

    def handle_endtag(self, tag):
        if self._depth and tag == "nav":
            self._depth -= 1
        if tag == "h2" and self._h2 is not None:
            self.h2.append(self._h2.strip())
            self._h2 = None

    def handle_data(self, data):
        if self._h2 is not None:
            self._h2 += data

    def find(self, tag, **attrs):
        return [a for t, a in self.tags if t == tag and all(a.get(k) == v for k, v in attrs.items())]


def parse_menu(page: Path) -> MenuParser:
    p = MenuParser()
    p.feed(page.read_text(encoding="utf-8"))
    return p


BODY_PAGES = [f"{b['slug']}/index.html" for b in bodies.load(REPO)]


def site_pages() -> list[Path]:
    return [REPO / "index.html", REPO / "about.html", REPO / "whats-changed.html", REPO / "search.html",
            *[REPO / b["slug"] / "index.html" for b in bodies.load(REPO)],
            *sorted(p for _, _, d in bodies.meetings(REPO) for p in d.rglob("*.html"))]


class AboutAndMenuTests(unittest.TestCase):
    """Issue #30: the About page, and the site menu on every page."""

    MENU = ("index.html", "council/index.html", "rabrc/index.html", "about.html", "about.html#dictionary", "whats-changed.html", "about.html#corrections")

    def test_about_page_sections(self):
        p = parse_menu(REPO / "about.html")
        self.assertIn("dictionary", p.ids)
        self.assertIn("corrections", p.ids)
        # Issue #78: license and citation only in the footer; "Report a correction" after the dictionary.
        # "How this was made" stays (Noel, 2026-12-19), in spaced-out items.
        self.assertEqual(p.h2, ["From a hearing or meeting to this website", "How this was made", "Known limits",
                                "The transcription dictionary", "Report a correction", "Related tools from BetaNYC"])
        text = (REPO / "about.html").read_text(encoding="utf-8")
        # The workflow is one ordered list: each step's box and its explanation in the same <li>.
        self.assertFalse([a for a in p.find("svg") if a.get("aria-hidden") != "true"])  # only the Menu icon
        flow = text.split('<ol id="flow-steps" class="flow">', 1)[1].split("</ol>", 1)[0]
        steps = re.findall(r'<li><p class="stage">([^<]+)</p><p class="what">', flow)
        self.assertEqual(len(steps), 8)
        self.assertEqual(steps[0], "Video and records")
        self.assertEqual(steps[-1], "This website")
        self.assertIn('content:"\\2193" / ""', text)  # the arrows are decorative
        # Corrections: email with no account, and GitHub for those with one.
        sec = text.split('<h2 id="corrections">', 1)[1].split("<h2", 1)[0]
        self.assertIn('href="mailto:lab@beta.nyc?subject=Correction%3A%20hearing%20and%20meeting%20transcripts', sec)
        self.assertIn("Email lab@beta.nyc</a>. You don&#x27;t need an account.", sec)
        self.assertIn('href="https://github.com/BetaNYC/hearings-transcripts/issues/new?template=correction.yml"', sec)
        self.assertIn("This needs a GitHub account.", sec)
        self.assertNotIn("hello@", text)
        for f in ("README.md", "terms.csv", "hotwords.txt", "misheard.csv", "words.txt", "SOURCES.json"):
            self.assertIn(f"lexicon/civic-dictionary/{f}", text)
        self.assertNotIn("This site&#x27;s code and data", text)
        self.assertIn('<ol class="lede how">', text)
        self.assertNotIn('id="license"', text)
        for fact in ("Speaker&#x27;s name banner on 2026-10-05", "Zoom name labels on 2026-12-15, 2026-12-11, 2026-10-16 and 2026-09-30",
                     "the Council&#x27;s official transcript", "Legistar roster, titles and bill sponsors",
                     "Other names were not individually verified by a person", "BetaNYC staff have not reviewed them",
                     "every turn&#x27;s timestamp and speaker label match the unedited copy",
                     "<code>build_qa.py</code>", "scripts/README.md"):
            self.assertIn(fact, text)

    def test_how_made_and_limits_moved_off_the_landing_page(self):
        index = parse_menu(REPO / "index.html")
        self.assertNotIn("How this was made", index.h2)
        self.assertNotIn("Known limits", index.h2)
        self.assertNotIn("License and citation", index.h2)
        about = (REPO / "about.html").read_text(encoding="utf-8")
        landing = (REPO / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Published by <a", landing)
        self.assertIn('href="about.html#how">how they were made</a>', landing)
        self.assertIn(bh.KNOWN_LIMITS_HTML, about)
        self.assertNotIn(bh.KNOWN_LIMITS_HTML, landing)

    def test_citation_only_in_the_footer(self):
        """Issue #78: the license and citation are in every page's footer, once, and nowhere else."""
        for page in site_pages():
            text = page.read_text(encoding="utf-8")
            with self.subTest(page=str(page.relative_to(REPO))):
                self.assertEqual(len(re.findall(r"href=\"[^\"]*CITATION\.cff\"", text)), 1)
                footer = text.split("<footer", 1)[1]
                self.assertIn("CITATION.cff", footer)
                self.assertIn("BetaNYC (2026). <em>NYC hearing and meeting transcripts</em>.", footer)
                self.assertNotIn(">License and citation</h2>", text)

    def test_dictionary_count_matches_terms_csv(self):
        with open(REPO / "lexicon/civic-dictionary/terms.csv", encoding="utf-8", newline="") as f:
            n = sum(1 for _ in csv.DictReader(f))
        self.assertIn(f"list of {n:,} New York City civic names", (REPO / "about.html").read_text(encoding="utf-8"))

    def test_dictionary_sources_follow_sources_json(self):
        """QA content S9: the About page names the dictionary's term sources from SOURCES.json, so a new
        source (the RABRC records, #54) shows up when the page is rebuilt, in either merge order."""
        about = (REPO / "about.html").read_text(encoding="utf-8")
        self.assertIn(f"Every term comes from a named public source: {bh.dictionary_sources()}.</p>", about)
        real = bh.read_json(REPO / "lexicon/civic-dictionary/SOURCES.json")
        fake = {**real, "rabrc": {"name": "RABRC meeting records"}, "zz-new": {"name": "A <new> source"}}
        with mock.patch.object(bh, "read_json", return_value=fake):
            text = bh.dictionary_sources()
        self.assertTrue(text.startswith("NYC Open Data, the Comptroller&#x27;s Checkbook NYC"), text)
        self.assertIn("the Report and Advisory Board Review Commission&#x27;s meeting records", text)
        self.assertTrue(text.endswith(" and A &lt;new&gt; source"), text)  # an unknown source is named, escaped
        self.assertEqual(text.count("NYC Open Data"), 1)
        self.assertNotIn("Charter", text)  # words-only sources are not term sources

    def test_about_relative_links_resolve(self):
        for link in relative_links((REPO / "about.html").read_text(encoding="utf-8")):
            self.assertTrue((REPO / link).is_file(), link)

    def test_every_page_has_the_template_frame_and_menu(self):
        pages = site_pages()
        self.assertGreater(len(pages), 30)
        for page in pages:
            rel = page.relative_to(REPO).as_posix()
            with self.subTest(page=rel):
                p = parse_menu(page)
                root = "../" * rel.count("/")
                # The template's head links, and the files they point to.
                for tag, attr, f in (("link", "href", "site.css"), ("link", "href", "favicon.svg"),
                                     ("script", "src", "nav.js")):
                    hits = [a for a in p.find(tag) if a.get(attr) == f"{root}assets/template/{f}"]
                    self.assertEqual(len(hits), 1, f)
                self.assertTrue(p.find("header", **{"class": "site-bar"}))
                self.assertTrue(p.find("a", **{"class": "skip", "href": "#main"}))
                # Menu: four site links (relative, resolving from the page's folder), then the
                # correction form. The template's Menu button starts hidden; nav.js shows it.
                links = p.menu_links
                self.assertEqual(links, [root + h for h in self.MENU])
                for href in links:
                    self.assertTrue((page.parent / href.split("#")[0]).resolve().is_file(), href)
                btn = p.find("button", **{"class": "menu-btn", "aria-controls": "site-menu", "aria-expanded": "false"})
                self.assertEqual(len(btn), 1)
                self.assertIn("hidden", btn[0])
                for img in [a for a in p.find("img") if "assets/template/" in a.get("src", "")]:
                    self.assertTrue((page.parent / img["src"]).resolve().is_file(), img["src"])
                # One search box, in the top bar, on every page (issue #73); the per-body boxes are gone.
                forms = p.find("form", role="search")
                self.assertEqual(len(forms), 1)
                self.assertEqual(forms[0].get("action"), root + "search.html")
                self.assertFalse(p.find("input", id="site-q"))
                self.assertEqual(len(p.ids), len(set(p.ids)), "duplicate id")

    def test_one_search_box_in_the_bar(self):
        """Issue #73: a real label, a search landmark, a GET form that works without JavaScript, inside
        the top bar, after the menu; the search page has the index's files and the no-script list."""
        for page in site_pages():
            rel = page.relative_to(REPO).as_posix()
            with self.subTest(page=rel):
                text = page.read_text(encoding="utf-8")
                bar = text.split('<header class="site-bar"', 1)[1].split("</header>", 1)[0]
                self.assertIn('<form class="site-search" role="search" action="', bar)
                self.assertIn('method="get">', bar)
                self.assertIn('<label class="vh" for="site-search-q">Search this site</label>', bar)
                self.assertIn('<input type="search" id="site-search-q" name="q"', bar)
                self.assertLess(bar.index("</nav>"), bar.index('class="site-search"'))
                self.assertIn('assets/search.css">', text.split("</head>", 1)[0])
        page = (REPO / "search.html").read_text(encoding="utf-8")
        self.assertIn('<p id="search-status" role="status" aria-live="polite"></p>', page)
        self.assertIn('<script src="assets/search.js" defer></script>', page)
        noscript = page.split("<noscript>", 1)[1].split("</noscript>", 1)[0]
        for b in bodies.load(REPO):
            self.assertIn(f'<a href="{b["slug"]}/index.html">', noscript)
        for _, slug, d in bodies.meetings(REPO):
            self.assertIn(f'href="{d.relative_to(REPO).as_posix()}/index.html"', noscript)
        for f in ("search.css", "search.js"):
            self.assertTrue((REPO / "assets" / f).is_file())
        for b in bodies.load(REPO):  # one index per body
            self.assertTrue((REPO / "pagefind" / b["slug"] / "pagefind.js").is_file())
            self.assertTrue((REPO / "pagefind" / b["slug"] / "pagefind-entry.json").is_file())

    def test_front_door_has_one_section_per_body_and_no_filter(self):
        """Issue #63: the front page has one section per body in bodies.json, in its order, linking the
        body's page and its newest meetings; the mixed list and the Body filter are gone."""
        text = (REPO / "index.html").read_text(encoding="utf-8")
        p = parse_menu(REPO / "index.html")
        rows = bodies.load(REPO)
        ids = [i for i in p.ids if i.startswith("b-")]
        self.assertEqual(ids, [f"b-{b['slug']}" for b in rows])
        for b in rows:
            sec = text.split(f'id="b-{b["slug"]}"', 1)[1].split("</section>", 1)[0]
            with self.subTest(body=b["slug"]):
                self.assertIn(f'href="{b["slug"]}/index.html">{bh.esc(b["all_link"])}</a>', sec)
                self.assertIn(bh.esc(b["description"]), sec)
                mine = [s for bb, s, _ in bodies.meetings(REPO) if bb["slug"] == b["slug"]]
                self.assertIn(f"{len(mine)} {b['meeting_noun']}s transcribed here", sec)
                for slug in re.findall(r'href="([^"]+)/index.html">', sec):
                    if slug != b["slug"]:
                        self.assertTrue(slug.startswith(b["slug"] + "/"), slug)  # only its own meetings
        self.assertFalse(p.find("fieldset", id="site-body"))
        self.assertNotIn('data-body="', text)
        self.assertNotIn('class="toc"', text)

    def test_old_card_anchors_go_to_the_meeting_page(self):
        """Before issue #63 each meeting was index.html#h-<slug>; the front page sends such links on."""
        text = (REPO / "index.html").read_text(encoding="utf-8")
        m = re.search(r"const P=(\{.*?\}),m=location.hash", text)
        pages = json.loads(m.group(1))
        self.assertEqual(sorted(pages), sorted(bh.hearing_slugs()))
        for slug, href in pages.items():
            self.assertTrue((REPO / href).is_file(), href)
            self.assertIn(f'id="h-{slug}"', (REPO / href).read_text(encoding="utf-8"))

    def test_every_section_has_back_to_top(self):
        # Every page with two or more sections gets a "Back to top" link per section (h2), and
        # one #top target, the top bar, focusable so the link moves keyboard focus. Index also
        # has one per hearing card. whats-changed.html's sections are whats_changed.py's (a
        # copy that is never edited), so it gets one link after the list instead.
        for page in site_pages():
            rel = page.relative_to(REPO).as_posix()
            with self.subTest(page=rel):
                p = parse_menu(page)
                tops = p.find("a", href="#top", **{"class": "to-top"})
                self.assertEqual(p.ids.count("top"), 1)
                self.assertTrue(p.find("header", id="top", tabindex="-1"))
                if rel == "whats-changed.html":
                    self.assertEqual(len(tops), 1)
                elif len(p.h2) >= 2:
                    self.assertGreaterEqual(len(tops), len(p.h2))
        index = parse_menu(REPO / "index.html")
        self.assertEqual(len(index.find("a", href="#top", **{"class": "to-top"})), len(bodies.load(REPO)))  # one per body (the license section went to the footer, #78)

    def test_template_copies_are_unchanged(self):
        import hashlib
        tdir = REPO / "assets" / "template"
        table = dict(re.findall(r"\| `([^`]+)` \| `([0-9a-f]{64})` \|", (tdir / "README.md").read_text(encoding="utf-8")))
        self.assertEqual(set(table), {"site.css", "nav.js", "betanyc-wordmark-white.svg",
                                      "betanyc-wordmark-blue.svg", "favicon.svg"})
        for name, digest in table.items():
            self.assertEqual(hashlib.sha256((tdir / name).read_bytes()).hexdigest(), digest, name)

def headless_browser() -> str | None:
    """A headless Chromium already on this machine, or None. Nothing is installed: CHROME_BIN, then a
    browser on PATH (GitHub's Ubuntu runners have google-chrome), then Playwright's cached headless shell."""
    if os.environ.get("CHROME_BIN"):
        return os.environ["CHROME_BIN"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome-headless-shell"):
        if shutil.which(name):
            return shutil.which(name)
    for cache in (Path.home() / "Library/Caches/ms-playwright", Path.home() / ".cache/ms-playwright"):
        found = sorted(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
        if found:
            return str(found[-1])
    return None


# Appended to search.html: once the status line holds a final answer (not empty, not exactly
# "Searching…" as set by assets/search.js), sends
# what a person would see to the test's server. It watches the line for changes and sets no timers, so
# it waits for the real results however long the search engine takes to load. The test's own clock
# (PROBE_TIMEOUT_SEC, real seconds) is the only limit.
PROBE = """<script>(function(){const st=document.getElementById('search-status');let sent=false;
function report(){if(sent||!st.textContent||st.textContent==="Searching\\u2026")return;sent=true;
 fetch('/__probe',{method:'POST',body:JSON.stringify({
 status:st.textContent,groups:[...document.querySelectorAll('.search-group h2')].map(h=>h.id),
 first:[...document.querySelectorAll('ol.results li')].slice(0,3).map(li=>({href:li.querySelector('.rt a').getAttribute('href'),
  meta:li.querySelector('.rmeta').textContent,excerpt:(li.querySelector('.excerpt')||{}).innerHTML||''})),
 q:document.getElementById('site-search-q').value})})}
new MutationObserver(report).observe(st,{childList:true,characterData:true,subtree:true});report()})()</script>"""
PROBE_TIMEOUT_SEC = 120


@unittest.skipUnless(headless_browser(), "no headless Chromium on this machine (set CHROME_BIN to run)")
class SearchInABrowser(unittest.TestCase):
    """Issue #73: the site search, run by a real browser against the committed index, served over HTTP
    (Pagefind fetches its files, which file:// does not allow)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.page = "search-probe.html"
        (REPO / "assets").exists()
        text = (REPO / "search.html").read_text(encoding="utf-8").replace("</body>", PROBE + "</body>")
        cls.site = Path(cls.tmp.name) / "site"
        cls.site.mkdir()
        for name in ("pagefind", "assets"):
            os.symlink(REPO / name, cls.site / name)
        (cls.site / cls.page).write_text(text, encoding="utf-8")
        cls.reports: queue.Queue = queue.Queue()
        handler = functools.partial(ProbeHandler, cls.reports, directory=str(cls.site))
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}/"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def run_page(self, query: str) -> dict:
        """Open the page in headless Chromium and return what the probe sends once the search is done.
        Real time, not Chrome's virtual time: virtual time ran out while Pagefind was still compiling on
        a slow CI machine and left the page at "Searching…" (CI, 2026-12-19)."""
        while not self.reports.empty():
            self.reports.get_nowait()
        profile = tempfile.mkdtemp(dir=self.tmp.name)
        cmd = [headless_browser(), "--headless", "--disable-gpu", "--no-sandbox", f"--user-data-dir={profile}",
               "--remote-debugging-port=0", self.base + self.page + query]
        chrome = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return self.reports.get(timeout=PROBE_TIMEOUT_SEC)
        except queue.Empty:
            self.fail(f"the search page gave no final answer within {PROBE_TIMEOUT_SEC} s")
        finally:
            chrome.kill()
            chrome.wait(timeout=30)

    def test_no_query_says_what_to_do(self):
        r = self.run_page("")
        self.assertEqual(r["status"], "Type a word or phrase in the search box at the top of the page.")
        self.assertEqual(r["groups"], [])

    def test_a_query_from_the_address_finds_transcripts_grouped_by_body(self):
        r = self.run_page("?q=311")
        self.assertEqual(r["q"], "311")
        self.assertRegex(r["status"], r"^\d+ results for \u201c311\u201d: \d+ in NYC Council")
        self.assertEqual(r["groups"][0], "r-council")
        self.assertTrue(any("<mark>311</mark>" in x["excerpt"] for x in r["first"]), r["first"])

    def test_a_phrase_spoken_at_a_meeting_names_the_speaker_and_time(self):
        r = self.run_page("?q=" + urllib.parse.quote("Bell Tower Park in Riverdale"))
        hit = next((x for x in r["first"] if x["meta"].startswith("Transcript")), None)
        self.assertIsNotNone(hit, r)
        self.assertEqual(hit["href"], "council/2026-09-30-technology-311/index.html")
        self.assertIn("Eric Dinowitz (Council Member), at 00:04:16 in the recording", hit["meta"])

    def test_nothing_found(self):
        self.assertEqual(self.run_page("?q=qqqzzzv")["status"],
                         "No results for \u201cqqqzzzv\u201d. Try fewer or different words.")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class ProbeHandler(QuietHandler):
    """Serves the site, and takes the probe's one POST to /__probe into a queue the test reads."""

    def __init__(self, reports: queue.Queue, *args, **kwargs):
        self.reports = reports
        super().__init__(*args, **kwargs)

    def do_POST(self):
        if self.path != "/__probe":
            self.send_error(404)
            return
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(204)
        self.end_headers()
        self.reports.put(json.loads(body))


if __name__ == "__main__":
    unittest.main()
