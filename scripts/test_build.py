"""Tests for build_hearing.py and the files it built. Standard library only.

Run from the repository root:  python3 -m unittest discover -s scripts -v
"""

from __future__ import annotations

import csv
import functools
import html
import http.server
import json
import os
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
        """Every hearing's card in index.html is exactly what hearing_card() writes now (issue #46:
        making the Legistar fields optional must not change a Council hearing's card)."""
        index = (REPO / "index.html").read_text(encoding="utf-8")
        for slug in bh.hearing_slugs():
            self.assertIn(bh.hearing_card(slug), index, slug)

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

    def test_index_accessibility_basics(self):
        html_text = (REPO / "index.html").read_text(encoding="utf-8")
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
        index = (REPO / "index.html").read_text(encoding="utf-8")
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
        index = (REPO / "index.html").read_text(encoding="utf-8")
        found = 0
        for _, _, hdir in bodies.meetings(REPO):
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
            self.assertNotIn(f"{hdir.relative_to(REPO).as_posix()}/{rel}", index)
            self.assertIn(bh.OPUS_PENDING_NOTE, readme)
            self.assertIn("not published yet", media)
        if found:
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


def site_pages() -> list[Path]:
    return [REPO / "index.html", REPO / "about.html", REPO / "whats-changed.html", REPO / "rabrc" / "index.html",
            *sorted(p for _, _, d in bodies.meetings(REPO) for p in d.rglob("*.html"))]


class AboutAndMenuTests(unittest.TestCase):
    """Issue #30: the About page, and the site menu on every page."""

    MENU = ("index.html", "rabrc/index.html", "about.html", "about.html#dictionary", "whats-changed.html", "about.html#corrections")

    def test_about_page_sections(self):
        p = parse_menu(REPO / "about.html")
        self.assertIn("dictionary", p.ids)
        self.assertIn("corrections", p.ids)
        for h in ("From a hearing or meeting to this website", "How this was made", "Known limits", "Report a correction",
                  "The transcription dictionary", "Related tools from BetaNYC", "License and citation"):
            self.assertIn(h, p.h2)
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
        self.assertIn("CITATION.cff", text)

    def test_how_made_and_limits_moved_off_the_landing_page(self):
        index = parse_menu(REPO / "index.html")
        self.assertNotIn("How this was made", index.h2)
        self.assertNotIn("Known limits", index.h2)
        self.assertIn("License and citation", index.h2)
        about = (REPO / "about.html").read_text(encoding="utf-8")
        landing = (REPO / "index.html").read_text(encoding="utf-8")
        self.assertIn(bh.LICENSE_HTML, about)
        self.assertIn(bh.LICENSE_HTML, landing)
        self.assertIn(bh.KNOWN_LIMITS_HTML, about)
        self.assertNotIn(bh.KNOWN_LIMITS_HTML, landing)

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
                # Search lives on index.html only.
                self.assertEqual(bool(p.find("input", id="site-q")), rel == "index.html")
                self.assertEqual(len(p.ids), len(set(p.ids)), "duplicate id")

    def test_search_on_index(self):
        p = parse_menu(REPO / "index.html")
        self.assertTrue(p.find("form", role="search", action="index.html", method="get"))
        self.assertTrue(p.find("label", **{"for": "site-q"}))
        self.assertTrue(p.find("input", id="site-q", name="q", type="search"))
        self.assertTrue(p.find("p", id="site-q-status", role="status", **{"aria-live": "polite"}))
        text = (REPO / "index.html").read_text(encoding="utf-8")
        self.assertLess(text.index('id="site-q"'), text.index('id="toc-h"'), "search box is above the list")
        self.assertIn("URLSearchParams(location.search),v=p.get('q'),b=p.get('body')", text)

    def test_body_filter_on_index(self):
        """Issue #49: a Body filter (All / NYC Council / RABRC) beside the search box, driven by
        body_kind(); every row and card carries its body; the Body column replaces Committee."""
        p = parse_menu(REPO / "index.html")
        text = (REPO / "index.html").read_text(encoding="utf-8")
        fs = p.find("fieldset", id="site-body")
        self.assertEqual(len(fs), 1)
        self.assertIn("hidden", fs[0])  # shown by the script; without it every row shows
        radios = [a for a in p.find("input") if a.get("name") == "body"]
        slugs = bh.hearing_slugs()
        kinds = [bh.body_kind(json.loads((bh.meeting_dir(s) / "hearing.json").read_text(encoding="utf-8")))
                 for s in slugs]
        self.assertEqual([r["value"] for r in radios], ["", "Council", "RABRC"])
        self.assertIn("checked", radios[0])
        form = text.split('<form class="search"', 1)[1].split("</form>", 1)[0]
        for label in (f"All ({len(kinds)})", f"NYC Council ({kinds.count('Council')})", f"RABRC ({kinds.count('RABRC')})"):
            self.assertIn(label, form)
        self.assertIn('<legend>Body</legend>', form)
        # Every row and every card names its body, the same one.
        rows = re.findall(r'<tr data-body="([^"]+)"><td class="nowrap">[^<]+</td><td>(.*?)</td>\s*<th scope="row"><a href="#h-([^"]+)"', text)
        self.assertEqual([s for _, _, s in rows], slugs)
        for (kind, cell, slug), want in zip(rows, kinds, strict=True):
            self.assertEqual(kind, want, slug)
            self.assertIn(f'aria-labelledby="h-{slug}" data-body="{want}"', text)
            self.assertIn("NYC Council" if want == "Council" else '<abbr title="Report and Advisory Board Review Commission">RABRC</abbr>', cell)
        self.assertIn('<th scope="col">Body</th>', text)
        self.assertNotIn('<th scope="col">Committee</th>', text)
        # The script filters on the row's data-body and the search terms together, and keeps both in the URL.
        self.assertIn("(!b||it.body===b)&&terms.every(t=>it.text.includes(t))", text)
        self.assertIn("u.set('body',b)", text)
        self.assertIn("radios.forEach(r=>r.addEventListener('change',apply))", text)
        # A shared link keeps its card anchor (QA code N1).
        self.assertIn("history.replaceState(null,'',(u.toString()?'?'+u:location.pathname)+location.hash)", text)
        # Touch targets: each choice is at least 44px tall.
        self.assertIn("form.search .body-filter label { display:inline-flex; align-items:center; gap:6px; min-height:44px;", text)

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
        cards = len(bh.hearing_slugs())
        self.assertEqual(len(index.find("a", href="#top", **{"class": "to-top"})), cards + 2)  # cards, list, license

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


# Appended to a copy of index.html: runs after the page's own DOMContentLoaded handler and writes what
# a person would see into the DOM, which --dump-dom prints. `act` (read before the page rewrites the URL)
# clicks that Body radio first.
PROBE = """<script>const act=new URLSearchParams(location.search).get('act');document.addEventListener('DOMContentLoaded',()=>{
if(act!==null){const r=document.querySelector('input[name=body][value="'+act+'"]');r.checked=true;r.dispatchEvent(new Event('change'))}
const rows=[...document.querySelectorAll('table.toc tbody tr')],cards=[...document.querySelectorAll('article.card[data-body]')];
const o=document.createElement('pre');o.id='probe';o.textContent=JSON.stringify({
 status:document.getElementById('site-q-status').textContent,shown:rows.filter(r=>!r.hidden).map(r=>r.dataset.body),
 cards:cards.filter(c=>!c.hidden).length,fieldset:!document.getElementById('site-body').hidden,
 q:document.getElementById('site-q').value,url:location.search+location.hash});document.body.append(o)})</script>"""


@unittest.skipUnless(headless_browser(), "no headless Chromium on this machine (set CHROME_BIN to run)")
class FilterInABrowser(unittest.TestCase):
    """QA code N2: the search box and Body filter, run by a real browser, not read as source text."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.page = Path(cls.tmp.name) / "index.html"
        cls.page.write_text((REPO / "index.html").read_text(encoding="utf-8").replace("</body>", PROBE + "</body>"),
                            encoding="utf-8")
        cls.kinds = [bh.body_kind(json.loads((bh.meeting_dir(s) / "hearing.json").read_text(encoding="utf-8")))
                     for s in bh.hearing_slugs()]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_page(self, query: str) -> dict:
        profile = Path(self.tmp.name) / "profile"
        cmd = [headless_browser(), "--headless", "--disable-gpu", "--no-sandbox", f"--user-data-dir={profile}",
               "--virtual-time-budget=5000", "--dump-dom", self.page.as_uri() + query]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False).stdout
        m = re.search(r'<pre id="probe">(.*?)</pre>', out, re.DOTALL)
        self.assertIsNotNone(m, f"the page did not run: {out[:300]!r}")
        return json.loads(html.unescape(m.group(1)))

    def test_no_filter_shows_everything(self):
        r = self.run_page("")
        self.assertEqual(len(r["shown"]), len(self.kinds))
        self.assertEqual(r["cards"], len(self.kinds))
        self.assertEqual(r["status"], "")
        self.assertTrue(r["fieldset"])  # the script reveals the radios

    def test_body_from_the_url(self):
        r = self.run_page("?body=RABRC")
        self.assertEqual(r["shown"], ["RABRC"] * self.kinds.count("RABRC"))
        self.assertEqual(r["cards"], self.kinds.count("RABRC"))
        self.assertEqual(r["status"], f"Showing {self.kinds.count('RABRC')} of {len(self.kinds)} hearings and meetings.")

    def test_body_and_search_together(self):
        r = self.run_page("?body=Council&q=311")
        self.assertEqual(r["shown"], ["Council"])
        self.assertEqual(r["q"], "311")
        self.assertEqual(self.run_page("?q=xyzzy")["shown"], [])

    def test_unknown_body_is_ignored(self):
        r = self.run_page("?body=bogus")
        self.assertEqual(len(r["shown"]), len(self.kinds))
        self.assertEqual(r["status"], "")

    def test_fragment_survives(self):
        r = self.run_page("?q=ai#h-2026-10-16-technology-ai")
        self.assertEqual(r["url"], "?q=ai#h-2026-10-16-technology-ai")

    def test_clicking_a_radio(self):
        r = self.run_page("?act=RABRC#h-2022-03-31-rabrc")
        self.assertEqual(r["shown"], ["RABRC"] * self.kinds.count("RABRC"))
        self.assertEqual(r["url"], "?body=RABRC#h-2022-03-31-rabrc")
        r = self.run_page("?body=RABRC&act=")  # back to All
        self.assertEqual(len(r["shown"]), len(self.kinds))
        self.assertEqual(r["url"], "")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


if __name__ == "__main__":
    unittest.main()
