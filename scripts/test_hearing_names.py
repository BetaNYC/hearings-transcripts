"""Tests for hearing_names.py and the pipeline's name recheck. Standard library only, no network:
`origin` is a bare repository in a temporary folder, and `gh` is a stub script that records its
arguments. No real pull request can be opened from here.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import date as Date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402
import hearing_lexicon as hl  # noqa: E402
import hearing_names as hn  # noqa: E402
import hearing_pipeline as hp  # noqa: E402
import test_tech_hearings as tt  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SLUG = "2026-03-02-technology-facial-recognition"
TODAY = "2026-12-02"  # the date the correction tests run "on"
TURNS = [
    ("Carmen De La Rosa", "Council Member", "Thank you. Nina Kaji, please begin.", "Thank you. Nina Kaji please begin."),
    ("Nina Kaji", "Witness — NYU Law", "Good morning. My name is Nina Kaji.", "good morning my name is nina kaji"),
    ("Pat Lee", "Witness — counsel to Nina Kaji", "Yes.", "Yes."),
    ("Irene Byhovsky", "Committee Counsel", "Thank you.", "thank you"),
]


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def published_files(root: Path) -> None:
    """A published hearing with the turn files the build writes, plus the What's changed files."""
    h = root / "hearings" / SLUG
    (h / "transcript").mkdir(parents=True)
    turns, unedited, clean = [], ["Header line.\n"], ["Header line.\n"]
    for i, (name, role, tc, tu) in enumerate(TURNS):
        start = 10.0 * i + 1
        turns.append({"turn_id": i, "start_sec": start, "end_sec": start + 5, "start_hms": bh.hms(start),
                      "end_hms": bh.hms(start + 5), "speaker_name": name, "speaker_role": role,
                      "confidence": "high", "deepgram_cluster": i, "text_clean": tc, "text_unedited": tu})
        prefix = f"[{bh.hms(start)}] {bh.display_name(name, role, 'high')}: "
        unedited.append(prefix + tu + "\n")
        clean.append(prefix + tc + "\n")
    t = h / "transcript"
    (t / "turns.json").write_text(json.dumps(turns, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    bh.write_csv(t / "turns.csv", list(turns[0]), turns)
    (t / "transcript.txt").write_text("\n".join(unedited), encoding="utf-8")
    (t / "transcript-clean.txt").write_text("\n".join(clean), encoding="utf-8")
    bh.write_csv(h / "speakers.csv", ["speaker_name", "speaker_role", "turns"],
                 [{"speaker_name": n, "speaker_role": r, "turns": 1} for n, r, _, _ in TURNS])
    (h / "README.md").write_text("# Hearing\n\nNina Kaji testified. Nina Kajiwara did not.\n", encoding="utf-8")
    (h / "lexicon.txt").write_text("# source: x\nNina Kaji\n", encoding="utf-8")
    (root / "index.html").write_text("<p>Nina Kaji</p>\n", encoding="utf-8")
    (root / "scripts").mkdir()
    shutil.copy2(REPO / "scripts" / "whats_changed.py", root / "scripts" / "whats_changed.py")
    shutil.copy2(REPO / "whats-changed.html", root / "whats-changed.html")
    (root / "WHATS-CHANGED.md").write_text(whats_changed_before(TODAY), encoding="utf-8")


def whats_changed_before(day: str) -> str:
    """The repo's WHATS-CHANGED.md with only the entries dated before `day`.

    The tests add a correction entry dated TODAY at the top. The live file keeps growing, so
    copying it whole put newer entries below that one and whats_changed.py refused the file as
    out of order (the tests broke on 2026-12-03, when the first entry after 2026-12-02 landed)."""
    head, *entries = (REPO / "WHATS-CHANGED.md").read_text(encoding="utf-8").split("\n## ")
    kept = [e for e in entries if e[:10] < day]
    if not kept:
        raise AssertionError(f"WHATS-CHANGED.md has no entry before {day} to build the fixture from")
    return "\n## ".join([head, *kept])


class NamesFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        origin, seed = d / "origin.git", d / "seed"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        seed.mkdir()
        git(seed, "init", "-q", "-b", "main")
        git(seed, "config", "user.email", "t@example.org")
        git(seed, "config", "user.name", "Test")
        published_files(seed)
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "publish")
        git(seed, "remote", "add", "origin", str(origin))
        git(seed, "push", "-q", "origin", "main")
        self.repo = d / "repo"
        subprocess.run(["git", "clone", "-q", str(origin), str(self.repo)], check=True)
        git(self.repo, "config", "user.email", "t@example.org")
        git(self.repo, "config", "user.name", "Test")
        self.origin = origin
        # The raw hearing folder, with the Council's official transcript in its papers.
        self.hdir = d / "raw" / SLUG
        tt.write_manifest(self.hdir / "legistar", [("Hearing Transcript 3/2/26", "int-0213-2026-hearing-transcript-3-2-26.pdf")])
        self.st = {"slug": SLUG, "date": "2026-03-02", "stage": "lexicon-drafted", "checks": {}, "history": [],
                   "refetched_at": "x", "official_transcript": {"status": "found"}}
        # gh stub: records its arguments, prints a URL. Never the real gh.
        self.gh_log = d / "gh-args.json"
        self.gh = d / "gh"
        self.gh.write_text(f"#!{sys.executable}\nimport json, sys\n"
                           f"open({str(self.gh_log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                           f"print('https://github.com/BetaNYC/hearings-transcripts/pull/999')\n")
        self.gh.chmod(self.gh.stat().st_mode | stat.S_IEXEC)
        for target, value in ((hl, "pdf_text"), (hn, "rebuild"), (hn, "run_tests")):
            fake = {"pdf_text": tt.fake_pdf, "rebuild": lambda work, slug: None, "run_tests": lambda work: []}[value]
            p = mock.patch.object(target, value, fake)
            p.start()
            self.addCleanup(p.stop)


class CompareTest(NamesFixture):
    def test_misspelled_names_pair_with_the_official_spelling(self):
        res = hn.check(self.hdir, self.st, self.repo, fetch=False)
        self.assertEqual(res["status"], "fix")
        self.assertEqual(res["fix"], [("Nina Kaji", "Nina Lashkajian")])
        self.assertIn("Carmen De La Rosa", res["agree"])
        self.assertIn("Irene Byhovsky", res["agree"])  # a title-and-surname label agrees with the surname
        self.assertEqual(res["not_found"], ["Pat Lee"])  # matches nobody: never changed

    def test_unpublished_hearing_is_left_for_a_later_run(self):
        st = self.st | {"slug": "2099-01-01-technology-none"}
        self.assertEqual(hn.check(self.hdir, st, self.repo, fetch=False)["status"], "not-published")


class CorrectTest(NamesFixture):
    def test_correction_branch_changes_only_names_and_opens_a_pr_with_gh(self):
        res = hn.correct(self.hdir, self.st, TODAY, self.repo, str(self.gh), fetch=False)
        self.assertEqual(res["status"], "pr-opened", res)
        self.assertEqual(res["pr"], "https://github.com/BetaNYC/hearings-transcripts/pull/999")
        args = json.loads(self.gh_log.read_text())
        self.assertEqual(args[:2], ["pr", "create"])
        self.assertIn(f"correction/{SLUG}-names-{TODAY}", args)
        self.assertIn(f"correction/{SLUG}-names-{TODAY}", git(self.origin, "branch"))

        w = Path(res["worktree"])
        h = w / "hearings" / SLUG
        t = h / "transcript"
        self.assertIn("Nina Lashkajian,Witness — NYU Law", (h / "speakers.csv").read_text())
        self.assertIn("Pat Lee,Witness — counsel to Nina Lashkajian", (h / "speakers.csv").read_text())
        unedited = (t / "transcript.txt").read_text()
        self.assertIn("] Nina Lashkajian (NYU Law): good morning my name is nina kaji", unedited)  # words as heard
        self.assertIn("Thank you. Nina Kaji please begin.", unedited)
        clean = (t / "transcript-clean.txt").read_text()
        self.assertIn("Thank you. Nina Lashkajian, please begin.", clean)
        self.assertIn("] Pat Lee (counsel to Nina Lashkajian): Yes.", clean)
        self.assertNotIn("Nina Kaji", clean)
        self.assertEqual(hn.validate(w, SLUG), [])
        turns = json.loads((t / "turns.json").read_text())
        self.assertEqual([x["start_hms"] for x in turns], [bh.hms(10.0 * i + 1) for i in range(4)])
        self.assertEqual(turns[1]["text_unedited"], "good morning my name is nina kaji")
        self.assertIn("Nina Kajiwara did not", (h / "README.md").read_text())  # whole names only
        self.assertEqual((h / "lexicon.txt").read_text(), "# source: x\nNina Kaji\n")  # what Deepgram was told
        wc = subprocess.run([sys.executable, "scripts/whats_changed.py", "check", "WHATS-CHANGED.md"], cwd=w,
                            capture_output=True, text=True)
        self.assertEqual(wc.returncode, 0, wc.stdout + wc.stderr)
        top = (w / "WHATS-CHANGED.md").read_text().split("\n## ")[1]
        self.assertIn("Tags:** Data, Correction", top)
        self.assertIn('"Nina Kaji" is now "Nina Lashkajian"', top)
        self.assertIn("Nina Lashkajian", (w / "whats-changed.html").read_text())
        # The user's own checkout is untouched.
        self.assertIn("Nina Kaji,", (self.repo / "hearings" / SLUG / "speakers.csv").read_text())
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").strip(), "main")

    def test_a_failed_check_stops_before_any_commit_or_pr(self):
        with mock.patch.object(hn, "run_tests", lambda work: ["FAIL: test_x"]):
            res = hn.correct(self.hdir, self.st, TODAY, self.repo, str(self.gh), fetch=False)
        self.assertEqual(res["status"], "failed")
        self.assertFalse(self.gh_log.exists())
        self.assertNotIn("correction/", git(self.origin, "branch"))

    def test_names_that_agree_open_nothing(self):
        with mock.patch.object(hn, "compare", lambda names, off: {"agree": names, "fix": [], "not_found": []}):
            res = hn.correct(self.hdir, self.st, TODAY, self.repo, str(self.gh), fetch=False)
        self.assertEqual(res["status"], "agree")
        self.assertFalse(self.gh_log.exists())


class PipelineRecheckTest(NamesFixture):
    def test_pipeline_opens_the_pr_once_and_sends_a_notice(self):
        root = Path(self.tmp.name) / "raw"
        hp.save(self.hdir, self.st)
        names = {"repo": self.repo, "gh": str(self.gh), "fetched": True}
        run = hp.Run(root)
        with redirect_stderr(io.StringIO()):
            hp.stage_names_recheck(run, self.hdir, self.st, Date.fromisoformat(TODAY), names)
        self.assertEqual(self.st["names_recheck"]["status"], "pr-opened")
        self.assertTrue(any("name correction PR opened (Nina Kaji -> Nina Lashkajian)" in n["text"]
                            for n in run.notices))
        self.gh_log.unlink()
        run2 = hp.Run(root)
        hp.stage_names_recheck(run2, self.hdir, self.st, Date(2026, 12, 9), names)
        self.assertFalse(self.gh_log.exists())  # once only
        self.assertEqual(run2.notices, [])

    def test_no_recheck_before_the_official_transcript_is_found(self):
        st = self.st | {"official_transcript": {"status": "watching"}}
        hp.stage_names_recheck(hp.Run(Path(self.tmp.name)), self.hdir, st, Date.fromisoformat(TODAY),
                               {"repo": self.repo, "gh": str(self.gh), "fetched": True})
        self.assertNotIn("names_recheck", st)
        self.assertFalse(self.gh_log.exists())


if __name__ == "__main__":
    unittest.main()
