"""A City board meeting (no Legistar event) builds from its source page alone. Issue #46.

Builds a two-turn synthetic RABRC meeting into a temporary copy of the site, so nothing in the
repository is written. Standard library only.

Run from the repository root:  python3 -m unittest scripts/test_board_meeting.py -v
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SLUG = "2099-01-01-rabrc-test"
SOURCE = "https://www.nyc.gov/site/operations/programs/rabrc.page"
VIDEO = "https://www.nyc.gov/assets/operations/downloads/video/test.mp4"
HEADER = "NYC Report and Advisory Board Review Commission (RABRC), test meeting\n\n"
TURNS = [  # (start, end, cluster, name, role, text)
    (0.0, 4.0, 0, "Pat Chair", "RABRC Chair, Mayor's Office of Operations", "Good morning, everyone."),
    (10.0, 15.0, 1, "Sam Staff", "Mayor's Office of Operations staff", "Here are the waivers."),
]


def board_meta(**over) -> dict:
    meta = {
        "slug": SLUG,
        "title": "Public meeting (test)",
        "body": "Report and Advisory Board Review Commission",
        "body_kind": "RABRC",
        "source": SOURCE,
        "public_record_by": "the NYC Mayor's Office of Operations",
        "date": "2099-01-01",
        "start_time_local": "09:00",
        "timezone": "America/New_York",
        "location": "Online",
        "video": {"duration_hms": "00:00:15", "source_url": VIDEO, "internet_archive_url": "",
                  "archive_playable": False},
        "media": {"audio_opus": {"path": "media/hearing-audio-16k.opus", "format": "Opus audio, 16 kbps mono"},
                  "audio_mp3": {"release_tag": SLUG, "release_url": "", "asset_name": "hearing-audio-64k.mp3",
                                "bytes": 1000, "format": "MP3 audio, 64 kbps mono, 16 kHz",
                                "release_published": False}},
    }
    meta.update(over)
    return meta


def write_inputs(d: Path, meta: dict) -> argparse.Namespace:
    segs = [{"start": s, "end": e, "speaker": c, "text": t,
             "words": [{"w": w, "s": s + i * 0.5, "e": s + i * 0.5 + 0.4} for i, w in enumerate(t.split())]}
            for s, e, c, _, _, t in TURNS]
    labels = [{"i": i, "name": n, "role": r, "confidence": "high", "evidence": "test"}
              for i, (_, _, _, n, r, _) in enumerate(TURNS)]
    body = "\n\n".join(f"[{bh.hms(s)}] {bh.display_name(n, r, 'high')}: {t}" for s, _, _, n, r, t in TURNS)
    files = {"meta.json": json.dumps(meta), "dg.json": json.dumps({"segments": segs, "duration_sec": 15.0}),
             "labels.json": json.dumps(labels), "t.txt": HEADER + body + "\n", "c.txt": HEADER + body + "\n"}
    for name, text in files.items():
        (d / name).write_text(text, encoding="utf-8")
    return argparse.Namespace(meta=str(d / "meta.json"), deepgram=str(d / "dg.json"), labels=str(d / "labels.json"),
                              transcript=str(d / "t.txt"), transcript_clean=str(d / "c.txt"), audio_opus=None,
                              panels=None, legistar_pre_readme=None, legistar_pre_dir=None,
                              legistar_post_json=None, legistar_post_dir=None)


class BoardMeetingBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        (root / "site").mkdir()
        (root / "in").mkdir()
        cls.patch = mock.patch.object(bh, "REPO", root / "site")
        cls.patch.start()
        bh.build_hearing(write_inputs(root / "in", board_meta()))
        cls.h = root / "site" / "hearings" / SLUG
        cls.hearing = json.loads((cls.h / "hearing.json").read_text(encoding="utf-8"))
        cls.readme = (cls.h / "README.md").read_text(encoding="utf-8")
        cls.media = (cls.h / "media" / "README.md").read_text(encoding="utf-8")
        cls.card = bh.hearing_card(SLUG)

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()
        cls.tmp.cleanup()

    def test_hearing_json(self):
        h = self.hearing
        self.assertEqual(h["source"], SOURCE)
        self.assertEqual(h["body_kind"], "RABRC")
        self.assertNotIn("legistar", h)
        self.assertNotIn("legistar_documents", h["stats"])
        self.assertEqual(h["stats"]["turns"], 2)
        self.assertEqual(h["license"]["public_records"], "Video, audio and documents are public records "
                         "produced by the NYC Mayor's Office of Operations.")

    def test_speakers_are_categorized(self):
        text = (self.h / "speakers.csv").read_text(encoding="utf-8")
        self.assertIn("Pat Chair,\"RABRC Chair, Mayor's Office of Operations\",board-member", text)
        self.assertIn("Sam Staff,Mayor's Office of Operations staff,city-official", text)

    def test_readme_names_the_source_not_legistar(self):
        self.assertIn(f"Meeting page:\n[www.nyc.gov]({SOURCE}).", self.readme)
        self.assertIn(f"- Source video: [www.nyc.gov]({VIDEO})", self.readme)
        self.assertNotIn("Legistar", self.readme)
        self.assertNotIn("Council's", self.readme)
        self.assertNotIn("Bills and topics heard", self.readme)
        self.assertIn("| `board-member` | Board member | 1 |", self.readme)
        self.assertIn("seconds from the start of the recording", self.readme)

    def test_media_readme_names_the_producer(self):
        self.assertIn("a public record produced by the NYC Mayor's Office of Operations.", self.media)
        self.assertIn(f"| Video (source) | {VIDEO} |", self.media)
        self.assertNotIn("Council", self.media)

    def test_card_links_the_source(self):
        self.assertIn(f'<a href="{SOURCE}">Meeting page on www.nyc.gov</a>', self.card)
        self.assertIn(f'<a class="button" href="{VIDEO}">Watch the City&rsquo;s recording</a>', self.card)
        self.assertNotIn("Legistar", self.card)
        self.assertNotIn("Oversight topic", self.card)
        self.assertNotIn("Council", self.card)


class CheckMeta(unittest.TestCase):
    def assert_refused(self, meta: dict):
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bh.check_meta(meta)

    def test_board_meta_passes(self):
        bh.check_meta(board_meta())

    def test_council_meta_passes(self):
        for p in (REPO / "scripts" / "meta").glob("*.json"):
            meta = json.loads(p.read_text(encoding="utf-8"))
            if "video" in meta:  # a hearing's meta, not a word cloud or Q&A config
                bh.check_meta(meta)
                # The RABRC meetings (issue #51) are the only board meetings; every other meta is a Council hearing.
                self.assertEqual(bh.body_kind(meta), "RABRC" if p.stem.endswith("-rabrc") else "Council", p.name)

    def test_refusals(self):
        no_source = board_meta()
        del no_source["source"]
        self.assert_refused(no_source)  # neither legistar nor source
        self.assert_refused({**no_source, "legistar": {"event_id": 1, "url": "https://x"}})  # board without source
        self.assert_refused(board_meta(source="http://www.nyc.gov/x"))
        self.assert_refused(board_meta(source=""))
        self.assert_refused(board_meta(oversight_topic={"file": "T1", "name": "x"}))
        self.assert_refused(board_meta(legistar={"event_id": 1}))


if __name__ == "__main__":
    unittest.main()
