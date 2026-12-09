"""Tests for hearing_drafts.py: the AI drafts' prompts, their automatic checks, and the pipeline step.

Standard library only, no network, no AI. A fake AI command (a small Python script) reads the
filled prompt on standard input and writes what a good, or a bad, draft would.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr
from datetime import date as Date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hearing_drafts as hd  # noqa: E402
import hearing_lexicon as hl  # noqa: E402
import hearing_pipeline as hp  # noqa: E402
from test_tech_hearings import build_db, write_docx  # noqa: E402

SEGMENTS = [
    {"start": 0.0, "end": 6.0, "speaker": 0, "text": "Good morning, I am Council Member Carmen De La Rosa, chair.", "words": []},
    {"start": 7.0, "end": 12.0, "speaker": 1, "text": "Um, my name is Pat Witness from the Example Coalition.", "words": []},
    {"start": 20.0, "end": 25.0, "speaker": 0, "text": "Thank you. Council Member Won, questions?", "words": []},
    {"start": 31.0, "end": 36.0, "speaker": 2, "text": "Yes, thank you, Chair.", "words": []},
]

FAKE_AI = textwrap.dedent('''
    import json, re, sys
    from pathlib import Path
    mode = sys.argv[1]
    p = sys.stdin.read()
    out = Path(re.search(r"OUTPUT(?:: write a JSON array to|:) (\\S+?)[,.]?\\s", p).group(1).rstrip(".,"))
    if mode == "silent":
        sys.exit(0)
    if "labeling speakers" in p:
        chunk = Path(re.search(r"INPUT: (\\S+?)(?: |\\n)", p).group(1))
        names = {0: ("Carmen De La Rosa", "Council Member"), 1: ("Pat Witness", "Witness — Example Coalition"),
                 2: ("Julie Won", "Council Member")}
        if mode == "invent":
            names[1] = ("Zed Nobody", "Witness — public")
        labels = []
        for line in chunk.read_text().splitlines():
            m = re.match(r"#(\\d+) \\[[\\d:]+\\] S(\\d+):", line)
            n, r = names[int(m.group(2))]
            labels.append({"i": int(m.group(1)), "name": n, "role": r, "confidence": "high", "evidence": "self-introduction"})
        out.write_text(json.dumps(labels))
    elif "into its parts" in p:
        out.write_text(json.dumps([{"panel_id": "p1", "title": "Whole hearing", "start_hms": "00:00:00",
            "end_hms": "00:00:36", "turn_ids": [0, 1, 2, 3],
            "members": [{"name": "Pat Witness", "role": "Witness — Example Coalition", "org": "Example Coalition"}]}]))
    else:
        inp = Path(re.search(r"INPUT: (\\S+?)\\. ", p).group(1))
        text = inp.read_text().replace("Um, my", "My")
        if mode == "break":
            text = text.replace("[00:00:20]", "[00:00:21]")
        out.write_text(text)
''')


class DraftsFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.db = build_db(self.dir / "legistar.db")
        h = self.hdir = self.dir / "2026-09-09-technology-test"
        (h / "legistar").mkdir(parents=True)
        (h / "deepgram-intermediate.json").write_text(json.dumps({"segments": SEGMENTS}))
        (h / "media.json").write_text(json.dumps({"files": [{"file": hp.MP3, "bytes": 1, "duration_sec": 40.0}]}))
        write_docx(h / "legistar" / "t2026-1-committee-report.docx",
                   "The committee invited Pat Witness of the Example Coalition.")
        (h / "x.vtt").write_text("WEBVTT\n\n00:00:07.000 --> 00:00:12.000\nMY NAME IS PAT WITNESS\n")
        (h / "2026-09-09-technology-test-transcript-deepgram-raw.txt").write_text("raw")
        self.st = {"slug": h.name, "date": "2026-09-09", "committees": ["Committee on Technology",
                                                                         "Committee on Public Safety"],
                   "topic": "Oversight - A Test", "tech_event_id": 22696, "checks": {}, "history": [],
                   "stage": "transcribed"}
        (h / "pipeline.json").write_text(json.dumps(self.st))
        self.ai = self.dir / "fake_ai.py"
        self.ai.write_text(FAKE_AI)
        p = mock.patch.object(hl, "pdf_text", lambda p: "")
        p.start()
        self.addCleanup(p.stop)

    def ai_cmd(self, mode="good"):
        return f"{sys.executable} -I {self.ai} {mode}"


class PromptTest(DraftsFixture):
    def test_every_placeholder_is_filled_from_the_hearings_own_files(self):
        prompts = hd.prepare(self.hdir, self.st, self.db, "noel", "office")
        self.assertEqual(len(prompts), 1)
        text = prompts[0].read_text()
        self.assertNotIn("{{", text)
        self.assertIn("Carmen De La Rosa", text)        # roster, from the index
        self.assertIn("jointly with the Committee on Public Safety", text)
        self.assertIn("t2026-1-committee-report.docx", text)
        self.assertIn("Operator: noel, machine: office", text)

    def test_a_missing_value_is_an_error_not_a_guess(self):
        with self.assertRaises(ValueError):
            hd.fill("Roster: {{ROSTER from Legistar}}", {"ROSTER": " "})
        with self.assertRaises(ValueError):
            hd.fill("Hello {{NAME}}", {})

    def test_long_hearings_are_split_into_chunks_of_video_time(self):
        turns = [{"i": i, "start": i * 3600.0, "cluster": 0, "text": "x"} for i in range(6)]
        self.assertEqual([len(c) for c in hd.split_chunks(turns)], [3, 3])


class ChecksTest(DraftsFixture):
    def labels(self):
        return [{"i": 0, "name": "Carmen De La Rosa", "role": "Council Member", "confidence": "high", "evidence": "e"},
                {"i": 1, "name": "Pat Witness", "role": "Witness — Example Coalition", "confidence": "medium", "evidence": "e"},
                {"i": 2, "name": "Carmen De La Rosa", "role": "Council Member", "confidence": "high", "evidence": "e"},
                {"i": 3, "name": "Julie Won", "role": "Council Member", "confidence": "low", "evidence": "e"}]

    def test_labels_structure(self):
        self.assertTrue(hd.check_labels(self.labels(), 4)["ok"])
        self.assertFalse(hd.check_labels(self.labels()[:3], 4)["ok"])
        bad = self.labels()
        bad[2]["i"] = 5
        bad[3]["confidence"] = "sure"
        bad[1]["role"] = "Lobbyist"
        errors = hd.check_labels(bad, 4)["errors"]
        self.assertEqual(len(errors), 3, errors)

    def test_names_traced_partly_traced_or_missing(self):
        src = {"report": "Pat Witness spoke.", "roster": "Carmen N. De La Rosa\nJulie Won", "cap": "MS. SMITH AND JANE"}
        self.assertEqual(hd.trace("Pat Witness", src)[0], "found")
        self.assertEqual(hd.trace("Carmen De La Rosa", {"r": "Carmen De La Rosa"})[0], "found")
        self.assertEqual(hd.trace("Jane Smith", src), ("parts", "cap"))
        self.assertEqual(hd.trace("Zed Nobody", src), ("missing", ""))
        r = hd.check_names(self.labels() + [{"name": "Unidentified Witness", "role": "Unidentified"}], src)
        self.assertTrue(r["ok"])

    def test_panels_overlap_and_unknown_member(self):
        p = [{"panel_id": "a", "title": "A", "start_hms": "00:00:00", "end_hms": "00:00:10", "turn_ids": [0, 1],
              "members": [{"name": "Pat Witness", "role": "x", "org": ""}]},
             {"panel_id": "b", "title": "B", "start_hms": "00:00:20", "end_hms": "00:00:36", "turn_ids": [1, 2],
              "members": [{"name": "Nobody", "role": "x", "org": ""}]}]
        with redirect_stderr(io.StringIO()):
            r = hd.check_panels(p, 4, self.labels())
        self.assertFalse(r["ok"])
        self.assertIn("already in another panel", r["errors"][0])
        p[1]["turn_ids"] = [2, 3]
        r = hd.check_panels(p, 4, self.labels())
        self.assertEqual(r["errors"], ["panel b: member 'Nobody' is not a labeled speaker"])

    def test_named_transcript_prefixes_must_match_timings_and_labels(self):
        turns = hd.load_turns(self.hdir)
        text = hd.named_transcript(turns, self.labels())
        self.assertTrue(hd.check_named(text, turns, self.labels())["ok"])
        self.assertIn("[00:00:31] CM Julie Won [?]: Yes", text)
        self.assertFalse(hd.check_named(text.replace("CM Julie Won", "CM Julie Wong"), turns, self.labels())["ok"])

    def test_clean_edit_checks(self):
        turns = hd.load_turns(self.hdir)
        named = hd.named_transcript(turns, self.labels())
        src = {"report": "Pat Witness, the Example Coalition, Grok images generated"}
        ok = hd.check_clean(named, named.replace("Um, my", "My"), src)
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["warnings"], [])
        moved = hd.check_clean(named, named.replace("[00:00:20] CM", "[00:00:21] CM"), src)
        self.assertFalse(moved["ok"])
        added = hd.check_clean(named, named.replace("Yes, thank you", "Yes, Grok-generated thanks to Zorblax"), src)
        self.assertTrue(added["ok"])
        self.assertEqual(len(added["warnings"]), 1)
        self.assertIn("Zorblax", added["warnings"][0])


class DraftRunTest(DraftsFixture):
    def test_good_drafts_pass_and_review_file_is_written(self):
        checks = hd.draft(self.hdir, self.st, self.db, self.ai_cmd("good"), "noel", "office")
        self.assertTrue(hd.all_ok(checks), json.dumps(checks, indent=1))
        d = self.hdir / "drafts"
        for f in ("speaker-labels.json", "panels.json", "REVIEW.md", "checks.json",
                  f"{self.st['slug']}-transcript.txt", f"{self.st['slug']}-transcript-clean.txt"):
            self.assertTrue((d / f).is_file(), f)
        self.assertEqual(checks["names"]["errors"], [])

    def test_an_invented_name_passes_structure_but_is_listed_for_a_person(self):
        checks = hd.draft(self.hdir, self.st, self.db, self.ai_cmd("invent"), "noel", "office")
        self.assertFalse(checks["names"]["ok"])
        self.assertIn("Zed Nobody", checks["names"]["errors"][0])
        self.assertIn("names need a source", (self.hdir / "drafts" / "REVIEW.md").read_text())

    def test_a_clean_edit_that_moves_a_timestamp_fails(self):
        checks = hd.draft(self.hdir, self.st, self.db, self.ai_cmd("break"), "noel", "office")
        self.assertFalse(checks["clean"]["ok"])
        self.assertFalse(hd.all_ok(checks))

    def test_an_ai_that_writes_nothing_fails_cleanly(self):
        checks = hd.draft(self.hdir, self.st, self.db, self.ai_cmd("silent"), "noel", "office")
        self.assertFalse(checks["speaker_labels"]["ok"])


class PipelineDraftStageTest(DraftsFixture):
    def run_stage(self, mode):
        run = hp.Run(self.dir)
        with redirect_stderr(io.StringIO()):
            hp.advance(run, self.hdir, self.db, Date(2026, 12, 2), None, sys.executable,
                       {"cmd": self.ai_cmd(mode), "operator": "noel", "machine": "office"})
        return run, hp.load(self.hdir)

    def test_drafts_ready_then_never_rerun_alone(self):
        run, st = self.run_stage("good")
        self.assertEqual(st["stage"], "drafts-ready", st["history"])
        self.assertEqual(run.notices[-1]["kind"], "done")
        self.assertIn("REVIEW.md", run.notices[-1]["text"])
        (self.hdir / "drafts" / "speaker-labels.json").unlink()
        run2, st2 = self.run_stage("good")
        self.assertFalse((self.hdir / "drafts" / "speaker-labels.json").exists())

    def test_failed_drafts_stop_for_a_person_and_are_not_retried(self):
        run, st = self.run_stage("break")
        self.assertEqual(st["stage"], "needs-person")
        self.assertEqual(run.notices[-1]["kind"], "failure")
        st["stage"] = "transcribed"
        hp.save(self.hdir, st)
        run2, _ = self.run_stage("good")
        self.assertEqual(run2.notices, [])  # drafts_attempted_at is set: no second attempt


if __name__ == "__main__":
    unittest.main()
