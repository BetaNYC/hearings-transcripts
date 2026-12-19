"""The nine published RABRC meetings: each folder is complete, says it is a board meeting, and lists
its documents in a valid documents/manifest.csv. Issue #51.

Reads the published folders under rabrc/ and scripts/meta/; writes nothing. Standard library only.

Run from the repository root:  python3 -m unittest scripts/test_rabrc_meetings.py -v
"""

from __future__ import annotations

import csv
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402
import build_wordclouds as bw  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SOURCE = "https://www.nyc.gov/site/operations/programs/rabrc.page"
DATES = ["2021-01-27", "2021-05-19", "2021-07-28", "2021-12-10", "2022-03-31", "2022-07-13",
         "2023-01-11", "2023-06-15", "2024-12-13"]
SLUGS = [f"{d}-rabrc" for d in DATES]
REQUIRED = ["hearing.json", "README.md", "speakers.csv", "lexicon.txt", "media/README.md",
            "documents/manifest.csv", "transcript/transcript.txt", "transcript/transcript-clean.txt",
            "transcript/turns.csv", "transcript/turns.json", "transcript/words.json", "transcript/captions.vtt"]
NOT_REVIEWED = "have not been reviewed by BetaNYC staff"
MAX_BYTES = 10 * 1024 * 1024  # a single file this size or larger needs a person to decide
LOCAL_PATH = re.compile(r"/(?:Volumes|Users|home)/|~/")
TEXT_SUFFIXES = {".json", ".md", ".csv", ".txt", ".vtt"}


def meeting(slug: str) -> Path:
    """A RABRC meeting's folder: rabrc/<date>/ (the slug without "-rabrc", bodies.json)."""
    return REPO / "rabrc" / slug.removesuffix("-rabrc")


def hearing(slug: str) -> dict:
    return json.loads((meeting(slug) / "hearing.json").read_text(encoding="utf-8"))


class RabrcMeetings(unittest.TestCase):
    def test_exactly_these_nine_board_meetings(self):
        boards = sorted(json.loads(p.read_text(encoding="utf-8"))["slug"] for p in REPO.glob("*/*/hearing.json")
                        if bh.body_kind(json.loads(p.read_text(encoding="utf-8"))) != "Council")
        self.assertEqual(boards, SLUGS)

    def test_required_files(self):
        for slug in SLUGS:
            for rel in REQUIRED:
                self.assertTrue((meeting(slug) / rel).is_file(), f"{slug}/{rel}")

    def test_hearing_json_is_a_board_meeting(self):
        for slug in SLUGS:
            h = hearing(slug)
            with self.subTest(slug=slug):
                self.assertEqual(h["slug"], slug)
                self.assertEqual(h["body_kind"], "RABRC")
                self.assertEqual(h["body"], "Report and Advisory Board Review Commission")
                self.assertEqual(h["source"], SOURCE)
                self.assertEqual(h["public_record_by"], "the NYC Mayor's Office of Operations")
                for key in ("legistar", "oversight_topic", "bills", "legistar_not_hosted"):
                    self.assertNotIn(key, h)
                self.assertNotIn("legistar_documents", h["stats"])
                self.assertTrue(h["video"]["source_url"].startswith("https://"))
                self.assertIn("not been reviewed by BetaNYC staff", h["naming_check"])
                bh.check_meta(h)

    def test_meta_matches_hearing_json(self):
        for slug in SLUGS:
            meta = json.loads((REPO / "scripts" / "meta" / f"{slug}.json").read_text(encoding="utf-8"))
            h = hearing(slug)
            self.assertEqual({k: v for k, v in h.items() if k not in ("stats", "license")}, meta, slug)

    def test_documents_manifest_is_valid(self):
        for slug in SLUGS:
            out = meeting(slug)
            docs = bh.read_documents(out)
            with self.subTest(slug=slug):
                self.assertEqual(bh.document_errors(out, docs), [])
                recordings = [d for d in docs if d["kind"] == "recording"]
                self.assertEqual(len(recordings), 1)
                self.assertEqual(recordings[0]["hosted"], "no")
                self.assertEqual(recordings[0]["source_url"], hearing(slug)["video"]["source_url"])
                self.assertEqual(hearing(slug)["stats"].get("documents", 0), sum(d["hosted"] == "yes" for d in docs))
                for d in docs:  # never the nyc.gov page template's images
                    self.assertNotIn("/assets/home/images/", d["source_url"])

    def test_pages_say_names_are_ai_assigned_and_not_reviewed(self):
        for slug in SLUGS:
            out = meeting(slug)
            readme = (out / "README.md").read_text(encoding="utf-8")
            with self.subTest(slug=slug):
                self.assertIn("**Speaker names were assigned by AI assistants and have not\nbeen reviewed by BetaNYC "
                              "staff.**", readme)
                self.assertIn("Speaker names assigned by AI assistants, not reviewed by BetaNYC staff",
                              (out / "transcript" / "captions.vtt").read_text(encoding="utf-8"))
                card = bh.hearing_card(slug)
                self.assertIn(bh.BOARD_NAMES_NOTE, card)
                for page in (readme, (out / "media" / "README.md").read_text(encoding="utf-8"), card):
                    self.assertNotIn("Council's", page)
                    self.assertNotIn("Legistar", page)
                    self.assertNotIn("Council hearing", page)

    def test_low_confidence_names_carry_the_mark(self):
        for slug in SLUGS:
            out = meeting(slug)
            turns = json.loads((out / "transcript" / "turns.json").read_text(encoding="utf-8"))
            low = sum(t["confidence"] == "low" for t in turns)
            for name in ("transcript.txt", "transcript-clean.txt"):
                text = (out / "transcript" / name).read_text(encoding="utf-8")
                self.assertEqual(len(re.findall(r"^\[\d\d:\d\d:\d\d\] [^\n]*? \[\?\](?: \[more than one voice\])?: ",
                                                text, re.MULTILINE)), low, f"{slug}/{name}")

    def test_mixed_turns_carry_the_mark(self):
        """A turn with more than one voice says so in the transcripts, not only in turns.csv (QA S7), and
        the header explains the mark."""
        for slug in SLUGS:
            out = meeting(slug)
            turns = json.loads((out / "transcript" / "turns.json").read_text(encoding="utf-8"))
            meta = json.loads((out / "hearing.json").read_text(encoding="utf-8"))
            mixed = sum(t["mixed"] for t in turns)
            self.assertEqual(mixed, meta["mixed_turns"], slug)
            for name in ("transcript.txt", "transcript-clean.txt"):
                text = (out / "transcript" / name).read_text(encoding="utf-8")
                marked = re.findall(r"^\[(\d\d:\d\d:\d\d)\] [^\n]*? \[more than one voice\]: ", text, re.MULTILINE)
                self.assertEqual(marked, [t["start_hms"] for t in turns if t["mixed"]], f"{slug}/{name}")
                self.assertEqual(text.count(bh.MIXED_LEGEND), 1 if mixed else 0, f"{slug}/{name}")

    def test_header_names_this_meetings_sources(self):
        """Each transcript header says where this meeting's names came from (QA NIT 4), not a line
        shared by all nine."""
        for slug in SLUGS:
            out = meeting(slug)
            meta = json.loads((out / "hearing.json").read_text(encoding="utf-8"))
            for name in ("transcript.txt", "transcript-clean.txt"):
                head = (out / "transcript" / name).read_text(encoding="utf-8").split("\n[00:", 1)[0]
                self.assertIn(f"Speaker names assigned by AI assistants from {meta['naming_sources']}; "
                              "not reviewed by staff.", head, f"{slug}/{name}")

    def test_toole_is_an_advisory_member_everywhere(self):
        """QA S8: at 2021-05-19 she was labeled a full member; every meeting now agrees."""
        for slug in SLUGS:
            with open(meeting(slug) / "speakers.csv", encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    if r["speaker_name"] == "Pauline Toole":
                        self.assertEqual(r["speaker_role"], "RABRC advisory member, DORIS", slug)

    def test_no_audio_no_big_files_no_local_paths(self):
        for slug in SLUGS:
            for f in (meeting(slug)).rglob("*"):
                if not f.is_file():
                    continue
                rel = f.relative_to(REPO)
                self.assertNotIn(f.suffix, {".opus", ".mp3", ".mp4", ".m4a", ".wav"}, rel)
                self.assertLess(f.stat().st_size, MAX_BYTES, rel)
                if f.suffix in TEXT_SUFFIXES:
                    self.assertIsNone(LOCAL_PATH.search(f.read_text(encoding="utf-8")), rel)
            meta = (REPO / "scripts" / "meta" / f"{slug}.json").read_text(encoding="utf-8")
            self.assertIsNone(LOCAL_PATH.search(meta), slug)

    def test_media_readme_says_audio_is_not_published(self):
        for slug in SLUGS:
            media = (meeting(slug) / "media" / "README.md").read_text(encoding="utf-8")
            self.assertIn("Opus audio, 16 kbps mono: not published yet.", media)
            self.assertIn("not published yet.", media.split("Audio, full quality", 1)[1])

    def test_no_council_only_pages(self):
        for slug in SLUGS:
            for rel in ("panels.json", "panels.html", "city-qa.html", "wordclouds"):
                self.assertFalse((meeting(slug) / rel).exists(), f"{slug}/{rel}")
            self.assertTrue(bw.skipped_by_default(slug))
        self.assertFalse(bw.skipped_by_default("2026-09-30-technology-311"))

    def test_rabrc_page_lists_every_meeting(self):
        page = (REPO / "rabrc" / "index.html").read_text(encoding="utf-8")
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        for slug in SLUGS:
            self.assertIn(f'href="{slug[:10]}/index.html">Speakers and downloads</a>', page)
            self.assertIn(f'id="h-{slug}"', (meeting(slug) / "index.html").read_text(encoding="utf-8"))
            self.assertIn(f"({meeting(slug).relative_to(REPO).as_posix()}/)", readme)


if __name__ == "__main__":
    unittest.main()
