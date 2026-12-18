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
                         "posted by the NYC Mayor's Office of Operations.")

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
        self.assertIn("| `board-member` | Board or advisory member | 1 |", self.readme)
        self.assertIn("seconds from the start of the recording", self.readme)

    def test_media_readme_names_the_producer(self):
        self.assertIn("a public record posted by the NYC Mayor's Office of Operations.", self.media)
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

    def test_council_meta_needs_legistar(self):
        """QA N9: a "Council" meta with only a source page would get a README saying names were checked
        against Legistar."""
        self.assert_refused(board_meta(body_kind="Council"))
        council = board_meta()
        del council["body_kind"]  # absent means Council
        self.assert_refused(council)

    def test_role_fixes_are_checked(self):
        fix = {"name": "Pat Chair", "role": "RABRC member", "fixed_role": "RABRC advisory member, DORIS", "why": "x"}
        bh.check_meta(board_meta(role_fixes=[fix]))
        self.assert_refused(board_meta(role_fixes=fix))  # not a list
        self.assert_refused(board_meta(role_fixes=[{**fix, "why": " "}]))  # every value filled in
        self.assert_refused(board_meta(role_fixes=[{k: v for k, v in fix.items() if k != "why"}]))
        self.assert_refused(board_meta(role_fixes=[{**fix, "fixed_role": "Commissioner of Fun"}]))  # no category


MIXED_TURNS = [  # (start, end, cluster, name, role, text, confidence, mixed)
    (0.0, 4.0, 0, "Pat Chair", "RABRC Chair, Mayor's Office of Operations", "Let's take the roll.", "high", False),
    (10.0, 15.0, 1, "Lee Member", "RABRC member", "Lee Member, yes. Kim Member, yes.", "high", True),
    (20.0, 25.0, 2, "Sam Staff", "Mayor's Office of Operations staff", "Thank you. Okay.", "low", True),
]
NAMING_HEADER = ("NYC Report and Advisory Board Review Commission (RABRC), test meeting\n"
                 "Speaker names assigned by AI assistants from self-introductions, roll calls and the meeting's "
                 "documents; not reviewed by staff. [?] = low confidence.\n"
                 "Machine transcript: not an official record; check against the video before quoting.\n\n\n")
LEE_FIX = {"name": "Lee Member", "role": "RABRC member", "fixed_role": "RABRC advisory member, DORIS",
           "why": "listed so in other meetings' documents"}


def write_mixed_inputs(d: Path, meta: dict, transcript: str | None = None) -> argparse.Namespace:
    """Inputs with a mixed turn, a low-confidence mixed turn and a role to fix. `transcript` replaces
    both transcript files (a rebuild from the published copies)."""
    a = write_inputs(d, meta)
    segs = [{"start": s, "end": e, "speaker": c, "text": t,
             "words": [{"w": w, "s": s + i * 0.5, "e": s + i * 0.5 + 0.4} for i, w in enumerate(t.split())]}
            for s, e, c, _, _, t, _, _ in MIXED_TURNS]
    labels = [{"i": i, "name": n, "role": r, "confidence": conf, "evidence": ("MIXED: two voices" if mx else "test")}
              for i, (_, _, _, n, r, _, conf, mx) in enumerate(MIXED_TURNS)]
    body = "\n\n".join(f"[{bh.hms(s)}] {bh.display_name(n, r, conf)}: {t}" for s, _, _, n, r, t, conf, _ in MIXED_TURNS)
    raw = NAMING_HEADER + body + "\n"
    (d / "dg.json").write_text(json.dumps({"segments": segs, "duration_sec": 25.0}), encoding="utf-8")
    (d / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
    (d / "t.txt").write_text(transcript or raw, encoding="utf-8")
    (d / "c.txt").write_text(transcript or raw, encoding="utf-8")
    return a


class MixedTurnsAndRoleFixes(unittest.TestCase):
    """QA S7 (mixed turns marked in the transcript text), S8 (a role fixed from the meta, not the raw
    labels) and NIT 4 (the header names this meeting's sources)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        (cls.root / "site").mkdir()
        (cls.root / "in").mkdir()
        cls.patch = mock.patch.object(bh, "REPO", cls.root / "site")
        cls.patch.start()
        cls.meta = board_meta(mixed_turns=2, role_fixes=[LEE_FIX],
                              naming_sources="the roll call and Zoom name labels read from video frames")
        bh.build_hearing(write_mixed_inputs(cls.root / "in", cls.meta))
        cls.t = cls.root / "site" / "hearings" / SLUG / "transcript"
        cls.text = (cls.t / "transcript.txt").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()
        cls.tmp.cleanup()

    def test_mixed_turns_are_marked(self):
        self.assertIn("[00:00:00] Pat Chair (RABRC Chair, Mayor's Office of Operations): Let's", self.text)
        self.assertIn("[00:00:10] Lee Member (RABRC advisory member, DORIS) [more than one voice]: Lee Member, yes.",
                      self.text)
        self.assertIn("[00:00:20] Sam Staff (Mayor's Office of Operations staff) [?] [more than one voice]: Thank",
                      self.text)
        self.assertEqual(self.text.count(bh.MIXED_LEGEND), 1)
        self.assertEqual((self.t / "transcript-clean.txt").read_text(encoding="utf-8"), self.text)

    def test_header_names_this_meetings_sources(self):
        head = self.text.split("[00:00:00]")[0]
        self.assertIn("Speaker names assigned by AI assistants from the roll call and Zoom name labels read from "
                      "video frames; not reviewed by staff. [?] = low confidence.\n", head)
        self.assertNotIn("self-introductions", head)
        self.assertTrue(head.endswith(bh.MIXED_LEGEND + "\n\n\n"), repr(head[-80:]))  # spacing kept

    def test_role_fix_reaches_every_file(self):
        site = self.root / "site" / "hearings" / SLUG
        for p in (site / "speakers.csv", self.t / "turns.csv", self.t / "turns.json", self.t / "captions.vtt"):
            text = p.read_text(encoding="utf-8")
            self.assertIn("RABRC advisory member, DORIS", text, p.name)
        rows = json.loads((self.t / "turns.json").read_text(encoding="utf-8"))
        self.assertEqual([r["mixed"] for r in rows], [False, True, True])
        self.assertEqual(rows[1]["text_clean"], "Lee Member, yes. Kim Member, yes.")  # the words, no tag

    def test_rebuild_from_published_transcripts_is_identical(self):
        before = {p.name: p.read_bytes() for p in self.t.iterdir()}
        d = self.root / "again"
        d.mkdir()
        bh.build_hearing(write_mixed_inputs(d, self.meta, transcript=self.text))
        self.assertEqual({p.name: p.read_bytes() for p in self.t.iterdir()}, before)

    def test_unused_role_fix_refuses(self):
        d = self.root / "unused"
        d.mkdir()
        stale = {**LEE_FIX, "name": "Nobody Here"}
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bh.build_hearing(write_mixed_inputs(d, board_meta(mixed_turns=2, role_fixes=[stale])))

    def test_council_turns_unmarked_without_mixed_count(self):
        """Without mixed_turns in the meta (the older hearings), nothing is marked."""
        turns = [{"turn_id": 0, "speaker_name": "Pat Chair", "speaker_role": "RABRC member", "confidence": "high",
                  "mixed": True, "_raw_role": "RABRC member"}]
        raw = "Header\n\n[00:00:00] Pat Chair (RABRC member): Hello.\n"
        self.assertEqual(bh.render_transcript(raw, turns, board_meta()), raw)


class RefusesBeforeWriting(unittest.TestCase):
    """QA code S3: a bad documents/manifest.csv, or --legistar-* options on a meeting with no Legistar
    event, stop the build before any file is written."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "site").mkdir()
        (self.root / "in").mkdir()
        self.patch = mock.patch.object(bh, "REPO", self.root / "site")
        self.patch.start()
        self.h = self.root / "site" / "hearings" / SLUG

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def files(self) -> list[str]:
        return sorted(p.relative_to(self.h).as_posix() for p in self.h.rglob("*") if p.is_file())

    def test_bad_documents_manifest(self):
        (self.h / "documents").mkdir(parents=True)
        (self.h / "documents" / "manifest.csv").write_text(",".join(bh.DOCUMENT_FIELDS) + "\n"
                                                           "slides,x,https://x,,2026-12-17,a.pdf,1,yes,\n")
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bh.build_hearing(write_inputs(self.root / "in", board_meta()))
        self.assertEqual(self.files(), ["documents/manifest.csv"])

    def test_legistar_options_without_legistar(self):
        a = write_inputs(self.root / "in", board_meta())
        a.legistar_pre_dir = str(self.root / "in")
        with mock.patch.object(bh, "log"), self.assertRaises(SystemExit):
            bh.build_hearing(a)
        self.assertFalse(self.h.exists())


if __name__ == "__main__":
    unittest.main()
