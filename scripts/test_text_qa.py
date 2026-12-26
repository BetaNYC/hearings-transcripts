"""The site's wording for several City bodies (issue #64, text QA): one site name, a warning on every
meeting page, the AI disclosure, and no Council-only or board-only wording where every body is meant.

Standard library only. Reads the published files; the header_fixes tests write nothing.

Run from the repository root:  python3 -m unittest scripts/test_text_qa.py -v
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import build_wordclouds as bw  # noqa: E402
import feedback  # noqa: E402
import site_menu  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
NAME = feedback.SITE_NAME


def meeting_pages() -> list[tuple[dict, Path]]:
    out = []
    for _, slug, d in bodies.meetings(REPO):
        out.append((json.loads((d / "hearing.json").read_text(encoding="utf-8")), d / "index.html"))
    return out


def public_pages() -> list[Path]:
    """Every generated page except the forwarding pages left at the old hearings/ addresses."""
    return [p for p in REPO.rglob("*.html") if ".git" not in p.parts and "hearings" not in p.relative_to(REPO).parts[:1]]


class SiteName(unittest.TestCase):
    def test_one_name_everywhere(self):
        self.assertEqual(NAME, "NYC hearing and meeting transcripts")
        self.assertIs(site_menu.SITE_NAME, NAME)
        self.assertTrue((REPO / "README.md").read_text(encoding="utf-8").startswith(f"# {NAME}\n"))
        self.assertIn(f'title: "{NAME}"', (REPO / "CITATION.cff").read_text(encoding="utf-8"))
        self.assertIn(f"*{NAME}*. https://github.com/BetaNYC/hearings-transcripts",
                      (REPO / "README.md").read_text(encoding="utf-8"))
        for page in ("index.html", "about.html"):
            text = (REPO / page).read_text(encoding="utf-8")
            self.assertIn(f"<span>{NAME}</span>", text, page)
            self.assertIn(f"BetaNYC (2026). <em>{NAME}</em>. https://github.com/BetaNYC/hearings-transcripts", text, page)
        for page in ("404.html", "hearings/2021-01-27-rabrc/index.html"):
            self.assertIn(f"· {NAME} · BetaNYC</title>", (REPO / page).read_text(encoding="utf-8"), page)

    def test_no_old_names_left(self):
        old = ("NYC Council hearing transcripts", "NYC Council hearings and City board meetings",
               "of any City board", "AI agents")
        for p in public_pages() + [REPO / f for f in ("README.md", "CITATION.cff", "WHATS-CHANGED.md")]:
            text = p.read_text(encoding="utf-8")
            if p.name in ("WHATS-CHANGED.md", "whats-changed.html"):  # old entries are never edited
                text = text.split("## 2026-12-18: One name for the site")[0].split('id="2026-12-18-one-name')[0]
            # Q&A, panel and word-cloud pages quote the transcripts, where a witness may say "AI agents".
            quotes = p.name in ("city-qa.html", "panels.html") or "wordclouds" in p.parts
            for o in old:
                if not (quotes and o == "AI agents"):
                    self.assertNotIn(o, text, f"{p.relative_to(REPO)}: {o}")
        for p in REPO.glob("*/*/wordclouds/**/*.html"):  # their own method notes, outside the quotes
            self.assertNotIn("assigned by AI agents", p.read_text(encoding="utf-8"), p)


class MeetingPages(unittest.TestCase):
    def test_every_meeting_page_says_what_it_is(self):
        """Since #63 a search result or shared link lands on the meeting's own page, so the warning is
        there, worded for the body (must-fix 3)."""
        pages = meeting_pages()
        self.assertEqual(len(pages), 18)
        for meta, page in pages:
            text = page.read_text(encoding="utf-8")
            note = bh.COUNCIL_PAGE_NOTE if bh.is_council(meta) else bh.BOARD_PAGE_NOTE
            self.assertIn(f'<p class="meta">{bh.esc(note)}</p>', text, meta["slug"])
            self.assertIn("not an official record", note)
            self.assertIn("AI assistants", note)

    def test_dates_are_long_and_times_12_hour(self):
        """Should-fix 17 and nit 22."""
        for meta, page in meeting_pages():
            text = page.read_text(encoding="utf-8")
            end = f" to {bh.clock(meta['end_time_local'])}" if meta.get("end_time_local") else ""
            when = f"<strong>{bh.long_date(meta['date'])}</strong>, {bh.clock(meta['start_time_local'])}{end}, "
            self.assertIn(when, text, meta["slug"])
            # A Council title has no date, so the date follows it; another body's name starts with it (#70).
            self.assertIn(f"{bh.long_date(meta['date'])} · " if bh.is_council(meta) else f"<title>{bh.long_date(meta['date'])}: ",
                          text.split("</title>")[0], meta["slug"])
            readme = (page.parent / "README.md").read_text(encoding="utf-8")
            self.assertIn(f"**{bh.long_date(meta['date'])}**, {bh.clock(meta['start_time_local'])}{end}, ", readme)
        self.assertEqual(bh.clock("13:00"), "1:00 pm")
        self.assertEqual(bh.clock("09:00"), "9:00 am")

    def test_noun_comes_from_the_registry(self):
        for meta, page in meeting_pages():
            noun = bodies.body_of(REPO, meta)["meeting_noun"]
            self.assertEqual(bh.noun(meta), noun)
            self.assertIn(f">{noun.capitalize()} README</a>", page.read_text(encoding="utf-8"), meta["slug"])


class Disclosure(unittest.TestCase):
    def test_front_page_names_the_ai(self):
        text = (REPO / "index.html").read_text(encoding="utf-8")
        self.assertIn("not an official record of the Council or of any other City body. AI assistants assigned "
                      "the speaker names and made the clean edit.", text)

    def test_qa_pages_say_ai_assistants_drafted_them(self):
        pages = sorted(REPO.glob("council/*/city-qa.html"))
        self.assertEqual(len(pages), 8)
        for p in pages:
            text = p.read_text(encoding="utf-8")
            self.assertIn("follow-up list were written for BetaNYC with AI assistants, from the transcript.", text, p)
            self.assertNotIn("checked by BetaNYC", text)

    def test_clean_edit_is_labeled_ai_in_every_readme(self):
        for _, page in meeting_pages():
            self.assertIn("| `transcript/transcript-clean.txt` | Clean verbatim, an AI-assisted edit:",
                          (page.parent / "README.md").read_text(encoding="utf-8"))

    def test_sept_30_header_names_the_ai(self):
        """Noel, 2026-12-18 (Question 3): the header changes; no turn does."""
        for name in ("transcript.txt", "transcript-clean.txt"):
            head = (REPO / "council/2026-09-30-technology-311/transcript" / name).read_text(encoding="utf-8")[:1200]
            self.assertIn("Speaker names: AI drafts from self-introductions, chair call-outs, a Zoom name label", head)
            self.assertNotIn("Speaker names: assigned from", head)

    def test_oct_5_and_16_unedited_headers_name_the_ai(self):
        """The same fix (coordinator, 2026-12-18). Their clean headers have no speaker-names line; they say
        the clean edit and the names are AI's instead."""
        for slug in ("2026-10-05-committee-of-the-whole-ai", "2026-10-16-technology-ai"):
            t = REPO / "council" / slug / "transcript"
            head = (t / "transcript.txt").read_text(encoding="utf-8")[:1200]
            self.assertIn("Speaker names: AI drafts from self-introductions, chair call-outs", head, slug)
            self.assertNotIn("Speaker names: assigned from", head, slug)
            clean = (t / "transcript-clean.txt").read_text(encoding="utf-8")[:1200]
            self.assertNotIn("Speaker names:", clean, slug)
            self.assertIn("Machine transcript (Deepgram Nova-3), then copy-edited by AI assistants:", clean, slug)
            self.assertIn("turns, timestamps and speaker names (AI drafts) identical to the unedited transcript", clean, slug)

    def test_copyright_lines(self):
        for f in ("LICENSE", "LICENSE-DATA"):
            self.assertIn("Copyright (c) 2026 BetaNYC, a project of the Fund for the City of New York",
                          (REPO / f).read_text(encoding="utf-8"))
        self.assertIn("MIT License", (REPO / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("CC BY 4.0", (REPO / "LICENSE-DATA").read_text(encoding="utf-8"))


class HeaderFixes(unittest.TestCase):
    META = {"header_fixes": [{"old": "names: assigned from", "new": "names: AI drafts from", "why": "test"}]}

    def test_replaces_once_and_is_idempotent(self):
        head = "Title\nSpeaker names: assigned from introductions.\n"
        fixed = bh.fix_header(head, self.META)
        self.assertEqual(fixed, "Title\nSpeaker names: AI drafts from introductions.\n")
        self.assertEqual(bh.fix_header(fixed, self.META), fixed)  # a rebuild from the published transcript

    def test_only_limits_a_fix_to_one_file(self):
        meta = {"header_fixes": [{**self.META["header_fixes"][0], "only": "transcript.txt"}]}
        head = "Title\nSpeaker names: assigned from introductions.\n"
        self.assertEqual(bh.fix_header("Clean title\n", meta, "transcript-clean.txt"), "Clean title\n")
        self.assertIn("AI drafts from", bh.fix_header(head, meta, "transcript.txt"))

    def test_refuses_a_fix_that_matches_nothing(self):
        with mock.patch.object(bh, "die", side_effect=SystemExit) as die:
            with self.assertRaises(SystemExit):
                bh.fix_header("Title\nSomething else.\n", self.META)
        self.assertIn("appears 0 times", die.call_args[0][0])

    def test_check_meta_refuses_a_malformed_list(self):
        meta = {"legistar": {"event_id": 1, "url": "https://x"}, "header_fixes": [{"old": "a", "new": ""}]}
        with mock.patch.object(bh, "die", side_effect=SystemExit) as die:
            with self.assertRaises(SystemExit):
                bh.check_meta(meta)
        self.assertIn("header_fixes", die.call_args[0][0])


class Counts(unittest.TestCase):
    def test_video_length_phrase(self):
        """Nit 24: a 1:34:30 hearing is not a "2-hour hearing"."""
        self.assertEqual(bw.hours_phrase("1:34:30"), "95-minute")
        self.assertEqual(bw.hours_phrase("1:57:28"), "117-minute")
        self.assertEqual(bw.hours_phrase("3:02:26"), "3-hour")
        self.assertEqual(bw.hours_phrase("10:08:12"), "10-hour")

    def test_rabrc_page_counts_documents_without_recordings(self):
        """Should-fix 14: 35 documents plus 9 recordings, not 44 documents."""
        text = (REPO / "rabrc/index.html").read_text(encoding="utf-8")
        n = 0
        for f in REPO.glob("rabrc/**/manifest.csv"):
            n += sum(1 for line in f.read_text(encoding="utf-8").splitlines()[1:] if line and not line.startswith("recording,"))
        m = re.search(r"our transcripts of the (\d+) whose recordings the City posted, and (\d+) documents", text)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(2)), n)
        self.assertEqual(n, 35)
        self.assertIn('content="Public meetings of NYC\'s Report and Advisory Board Review Commission (Charter § 1113), '
                      'from 2012 to 2026', text)


if __name__ == "__main__":
    unittest.main()
