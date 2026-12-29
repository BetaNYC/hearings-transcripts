"""Tests for the Technology hearings automation: watch_hearings.py, hearing_lexicon.py, hearing_pipeline.py.

Standard library only, no network, no paid calls. The Legistar index is rebuilt in a temporary
SQLite file from real rows (tests/fixtures/tech-hearings/legistar-index.json, copied 2026-12-02).
Stage scripts are replaced by fakes that write the files a real run would.
"""

from __future__ import annotations

import io
import json
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import date as Date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hearing_lexicon as hl  # noqa: E402
import hearing_pipeline as hp  # noqa: E402
import watch_hearings as wh  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FIXTURE = REPO / "tests" / "fixtures" / "tech-hearings" / "legistar-index.json"
TECH = "Committee on Technology"


def build_db(path: Path) -> Path:
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE events (rowid INTEGER PRIMARY KEY, event_id INTEGER NOT NULL UNIQUE, date TEXT NOT NULL,
            time TEXT, body_name TEXT, location TEXT, agenda_status TEXT, source_json TEXT NOT NULL);
        CREATE TABLE office_records (record_id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL, body_id INTEGER,
            body_name TEXT NOT NULL, body_kind TEXT NOT NULL, title TEXT, member_type TEXT, role TEXT NOT NULL,
            start TEXT, end TEXT);
        CREATE TABLE people (person_id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, first_name TEXT,
            last_name TEXT, active_flag INTEGER DEFAULT 1);
        CREATE TABLE index_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    for e in fx["events"]:
        con.execute("INSERT INTO events (event_id, date, body_name, agenda_status, source_json) VALUES (?,?,?,?,?)",
                    (e["ID"], e["Date"][:10], e["BodyName"], e["AgendaStatusName"], json.dumps(e)))
    con.executemany("INSERT INTO office_records VALUES (?,?,?,?,?,?,?,?,?,?)", fx["office_records"])
    con.executemany("INSERT INTO people VALUES (?,?,?,?,?)", fx["people"])
    con.execute("INSERT INTO index_state VALUES ('last_indexed_at', '2026-12-02T11:30:06Z')")
    con.commit()
    con.close()
    return path


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.db = build_db(self.dir / "legistar.db")
        # Freeze "already in the repo" to the two hearings published when the fixture was made,
        # so publishing a fixture hearing later does not make it stop counting as new.
        p = mock.patch.object(wh, "repo_event_ids", lambda repo=None: {22733, 22795})
        p.start()
        self.addCleanup(p.stop)


# ---- finder --------------------------------------------------------------------------------
class FinderTest(Fixture):
    def hearings(self):
        return {h.date: h for h in wh.find(self.db, "2025-01-01", REPO)}

    def test_joint_hearing_takes_the_video_from_the_other_committee(self):
        h = self.hearings()["2026-06-24"]
        self.assertEqual(h.committees, [TECH, "Committee on Education"])
        self.assertEqual(h.tech_event_id, 22555)
        self.assertEqual(h.video_event_id, 22554)  # Technology's own event has no video
        self.assertTrue(h.joint and h.is_new)

    def test_four_committee_joint_hearing_is_one_entry(self):
        h = self.hearings()["2026-09-09"]
        self.assertEqual(h.event_ids, [22687, 22696, 22697, 22698])
        self.assertEqual(h.committees[0], TECH)
        self.assertEqual(h.video_event_id, 22696)
        self.assertEqual(h.topic, "Oversight - Examining New York City’s 911 Emergency System Outage")
        self.assertEqual(h.slug, "2026-09-09-technology-911-emergency-system-outage")

    def test_other_committees_on_the_same_day_are_not_joined(self):
        h = self.hearings()["2026-09-30"]
        self.assertEqual(h.committees, [TECH])
        self.assertEqual(h.event_ids, [22733])

    def test_hearings_in_the_repo_are_not_new(self):
        hs = self.hearings()
        self.assertTrue(hs["2026-09-30"].in_repo)
        self.assertTrue(hs["2026-10-16"].in_repo)
        self.assertFalse(hs["2026-10-16"].is_new)

    def test_deferred_is_not_new_and_vote_meetings_are_flagged(self):
        hs = self.hearings()
        self.assertTrue(hs["2026-02-19"].deferred)
        self.assertFalse(hs["2026-02-19"].is_new)
        self.assertTrue(hs["2025-08-14"].vote_meeting)

    def test_index_is_opened_read_only(self):
        con = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("DELETE FROM events")

    def test_missing_index_is_a_clear_error(self):
        with self.assertRaises(FileNotFoundError):
            wh.find(self.dir / "nope.db")

    def test_topic_slug(self):
        self.assertEqual(wh.topic_slug("Oversight - New York City’s 311 System"), "311-system")
        self.assertEqual(wh.topic_slug(""), "hearing")


# ---- keyterm list --------------------------------------------------------------------------
def write_docx(path: Path, text: str) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
                                        f"</w:body></w:document>")


VTT = """WEBVTT

00:09:20.000 --> 00:09:23.000
GOOD MORNING. MY NAME IS GABRIELLA MADRID

00:09:21.000 --> 00:09:24.000
GOOD MORNING. MY NAME IS GABRIELLA MADRID

00:10:00.000 --> 00:10:03.000
THE NYPD AND THE FIRE DEPARTMENT SPOKE UP ON THE LAW

00:11:00.000 --> 00:11:03.000
THE FIRE DEPARTMENT AGAIN
"""


class LexiconTest(Fixture):
    def hearing_dir(self) -> Path:
        d = self.dir / "h"
        (d / "legistar").mkdir(parents=True)
        (d / "x.vtt").write_text(VTT, encoding="utf-8")
        write_docx(d / "legistar" / "report.docx", "The NYPD and the Office of Technology and Innovation (OTI). "
                                                   "Former Council Member James Vacca.")
        return d

    def test_roster_drops_initials_and_adds_the_speaker(self):
        names = [n for n, _ in hl.roster(self.db, [TECH], "2026-09-09")]
        self.assertIn("Carmen De La Rosa", names)
        self.assertIn("Kevin Riley", names)
        self.assertEqual(names[-1], "Julie Menin")
        self.assertEqual(names[0], "Carmen De La Rosa")  # the chair first

    def test_acronyms_never_match_in_capital_captions(self):
        src = hl.Sources(texts={"x.vtt": "THE LAW SPOKE UP", "r.docx": "nothing"})
        found = [t for t, _, _ in hl.tier1_found(src, [("LAW", "acronym"), ("UP", "acronym")])]
        self.assertEqual(found, [])

    def test_a_person_named_once_is_not_added(self):
        src = hl.Sources(texts={"r.docx": "Former Council Member James Vacca."})
        self.assertEqual(hl.tier1_found(src, [("James Vacca", "council-member")]), [])

    def test_self_introductions_come_out_as_suggestions_only(self):
        intros = hl.self_introductions(self.hearing_dir())
        self.assertEqual(intros, [("GABRIELLA MADRID", "00:09:20", "x.vtt")])

    def test_draft_uses_only_this_hearings_sources_and_passes_its_own_check(self):
        d = self.hearing_dir()
        with mock.patch.object(hl, "pdf_text", lambda p: ""):
            text = hl.draft(d, self.db, "2026-09-09", [TECH], 22696)
        terms = [t for t, _ in hl.parse(text)]
        self.assertIn("Julie Won", terms)
        self.assertIn("NYPD", terms)
        self.assertIn("Fire Department", terms)
        self.assertNotIn("LAW", terms)
        self.assertNotIn("James Vacca", terms)
        self.assertNotIn("GABRIELLA MADRID", terms)
        self.assertIn("# suggestion (x.vtt 00:09:20): GABRIELLA MADRID", text)
        self.assertTrue(hl.check(text).ok)

    def test_a_report_attached_to_several_bills_counts_once(self):
        d = self.hearing_dir()
        first = d / "legistar" / "res-0099-2026-committee-report-4-29-26.docx"
        write_docx(first, "Representative Grace Meng wrote.")
        for bill in ("res-0250-2026", "int-0884-2026"):  # the Council's copies are byte for byte the same
            (d / "legistar" / f"{bill}-committee-report-4-29-26.docx").write_bytes(first.read_bytes())
        src = hl.read_sources(d)
        self.assertEqual(sum("committee-report" in k for k in src.texts), 1)
        self.assertEqual(hl.tier1_found(src, [("Grace Meng", "council-member")]), [])

    def test_stated_meeting_attachments_are_not_this_hearings_sources(self):
        d = self.hearing_dir()
        write_docx(d / "legistar" / "int-0213-2026-minutes-of-the-stated-meeting-january-29-2026.docx",
                   "Council Member Shaun Abreu. Council Member Shaun Abreu. The TLC and the TLC.")
        src = hl.read_sources(d)
        self.assertNotIn("legistar/int-0213-2026-minutes-of-the-stated-meeting-january-29-2026.docx", src.texts)
        self.assertIn("legistar/report.docx", src.texts)
        self.assertTrue(any("Stated Meeting" in n for n in src.notes))
        with mock.patch.object(hl, "pdf_text", lambda p: ""):
            terms = [t for t, _ in hl.parse(hl.draft(d, self.db, "2026-09-09", [TECH], 22696))]
        self.assertNotIn("Shaun Abreu", terms)
        self.assertNotIn("TLC", terms)

    def test_check_limits_sources_duplicates_and_deny_list(self):
        self.assertTrue(hl.check("# source: x\nA\nB\n").ok)
        self.assertIn("no source comment for 'A'", hl.check("A\n").errors)
        self.assertTrue(any("twice" in e for e in hl.check("# source: x\nA\na\n").errors))
        many = "# source: x\n" + "\n".join(f"T{i}" for i in range(101))
        self.assertTrue(any("Deepgram allows 100" in e for e in hl.check(many).errors))
        long = "# source: x\n" + "\n".join(" ".join(["w"] * 9) + f" {i}" for i in range(51))
        self.assertTrue(any("tokens" in e for e in hl.check(long).errors))
        self.assertFalse(hl.check("# source: x\nJane Staffer\n", deny=["Jane Staffer"]).ok)

    def test_check_warns_on_a_term_not_in_the_hearings_sources(self):
        rep = hl.check("# source: x\nNYPD\nZorblax\n", "the nypd said", [])
        self.assertTrue(rep.ok)
        self.assertEqual(len(rep.warnings), 1)
        self.assertIn("Zorblax", rep.warnings[0])


# ---- the Council's official transcript ----------------------------------------------------
OFFICIAL = """COMMITTEE ON TECHNOLOGY 1
CITY COUNCIL
B E F O R E:
COMMITTEE ON TECHNOLOGY
Hon. Carmen N. De La Rosa, Chair
COMMITTEE ON TECHNOLOGY:
Julie Won
\fCOMMITTEE ON TECHNOLOGY 2
A P P E A R A N C E S
Alex Foard, Assistant Commissioner of Research
and Collaboration in the Office of Technology
Laura Moraff, Staff Attorney at the Legal Aid
Society's Digital Forensics Unit
\fCOMMITTEE ON TECHNOLOGY 3
SERGEANT-AT-ARMS: Quiet down, please.
CHAIRPERSON DE LA ROSA: Good morning.
ASSISTANT COMMISSIONER FOARD: Thank you, Chair.
\fCOMMITTEE ON TECHNOLOGY 4
LAURA MORAFF: Good morning. My name is
Laura Moraff.
NINA LASHKAJIAN: Thank you for the opportunity
to testify. My name is Nina Lashkajian, and I am the
fellow.
COMMITTEE COUNSEL BYHOVSKY: Thank you.
"""

INTRO_VTT = """WEBVTT

01:21:14.000 --> 01:21:17.000
GOOD MORNING. MY NAME IS LAURA MERAV I'M A STAFF ATTORNEY

01:25:05.000 --> 01:25:08.000
MY NAME IS NINA KAJI AND I AM THE FELLOW

01:30:00.000 --> 01:30:03.000
MY NAME IS JOHN NOBODY
"""


def write_manifest(folder: Path, rows: list[tuple[str, str]]) -> None:
    """rows: (attachment_name, filename); each file is written with distinct bytes."""
    folder.mkdir(parents=True, exist_ok=True)
    lines = ["matter_file,matter_title,attachment_name,legistar_url,last_modified_utc,filename,bytes"]
    for k, (name, fname) in enumerate(rows):
        (folder / fname).write_bytes(f"%PDF {k} {name}".encode())
        lines.append(f'T1,x,"{name}",u,t,{fname},{(folder / fname).stat().st_size}')
    (folder / "manifest.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def fake_pdf(path: Path) -> str:
    return OFFICIAL if "hearing-transcript" in path.name else ""


class OfficialTranscriptTest(Fixture):
    def hearing_dir(self) -> Path:
        d = self.dir / "h"
        write_manifest(d / "legistar", [
            ("Hearing Transcript 3/2/26", "int-0213-2026-hearing-transcript-3-2-26.pdf"),
            ("Hearing Transcript - Stated Meeting 1-29-26", "int-0213-2026-hearing-transcript-stated-meeting-1-29-26.pdf"),
            ("Hearing Transcript 10/7/26", "int-0213-2026-hearing-transcript-10-7-26.pdf"),
            ("Committee Report", "int-0213-2026-committee-report.pdf")])
        (d / "x.vtt").write_text(INTRO_VTT, encoding="utf-8")
        return d

    def test_only_this_hearings_transcript_attachment_counts(self):
        d = self.hearing_dir()
        files = [p.name for p in hl.official_transcript_files(d, "2026-03-02")]
        self.assertEqual(files, ["int-0213-2026-hearing-transcript-3-2-26.pdf"])
        self.assertEqual(hl.official_transcript_files(d, "2026-03-03"), [])
        write_manifest(d / "legistar" / "2026-04-01-transcript-check", [("Hearing Transcript", "t2026-1-hearing-transcript.pdf")])
        self.assertEqual(len(hl.official_transcript_files(d, "2026-03-03")), 1)  # undated: the hearing's own matter

    def test_speaker_labels_take_the_documents_own_spelling(self):
        names = {n.label: n for n in hl.parse_official(OFFICIAL)}
        self.assertNotIn("SERGEANT-AT-ARMS", names)
        self.assertNotIn("B E F O R E", names)
        self.assertNotIn("COMMITTEE ON TECHNOLOGY", names)  # a committee's member list, not a speaker
        self.assertEqual(names["CHAIRPERSON DE LA ROSA"].name, "Carmen De La Rosa")
        self.assertEqual(names["ASSISTANT COMMISSIONER FOARD"].name, "Alex Foard")  # title + surname
        self.assertEqual(names["ASSISTANT COMMISSIONER FOARD"].kind, "official")
        self.assertEqual(names["LAURA MORAFF"].spelling_from, "appearance list")
        self.assertEqual(names["NINA LASHKAJIAN"].name, "Nina Lashkajian")  # from her own words
        self.assertEqual(names["NINA LASHKAJIAN"].page, 4)
        self.assertIsNone(names["COMMITTEE COUNSEL BYHOVSKY"].name)  # only capitals: never guessed

    def test_match_name(self):
        names = ["Nina Lashkajian", "Laura Moraff", "Alex Foard", "Medha Raman"]
        self.assertEqual(hl.match_name("NINA KAJI", names), "Nina Lashkajian")
        self.assertEqual(hl.match_name("LAURA MERAV", names), "Laura Moraff")
        self.assertEqual(hl.match_name("ALEX FORD", names), "Alex Foard")
        self.assertEqual(hl.match_name("MAEDA RAMEN", names), "Medha Raman")
        self.assertIsNone(hl.match_name("JOHN NOBODY", names))
        self.assertIsNone(hl.match_name("NINA", names))

    def test_draft_adds_official_names_and_turns_on_matching_captions(self):
        d = self.hearing_dir()
        with mock.patch.object(hl, "pdf_text", fake_pdf):
            text = hl.draft(d, self.db, "2026-03-02", [TECH], 22228)
            pairs = hl.caption_disagreements(d, "2026-03-02")
        parsed = dict(hl.parse(text))
        for name in ("Nina Lashkajian", "Laura Moraff", "Alex Foard"):
            self.assertIn(name, parsed)
            self.assertIn("official transcript, legistar/int-0213-2026-hearing-transcript-3-2-26.pdf, page",
                          parsed[name])
        self.assertNotIn("NINA KAJI", parsed)
        self.assertIn("NINA KAJI = official transcript 'Nina Lashkajian', active above", text)
        self.assertIn("# suggestion (x.vtt 01:30:00): JOHN NOBODY", text)  # no official match: stays off
        self.assertIn("'COMMITTEE COUNSEL BYHOVSKY' (page 4) has no mixed-case spelling", text)
        self.assertEqual(pairs, [("LAURA MERAV", "Laura Moraff"), ("NINA KAJI", "Nina Lashkajian")])
        rep = hl.check(text)
        self.assertTrue(rep.ok)
        self.assertLessEqual(len(rep.terms), hl.MAX_TERMS)

    def test_without_an_official_transcript_captions_stay_suggestions(self):
        d = self.dir / "h2"
        (d / "legistar").mkdir(parents=True)
        (d / "x.vtt").write_text(INTRO_VTT, encoding="utf-8")
        with mock.patch.object(hl, "pdf_text", fake_pdf):
            text = hl.draft(d, self.db, "2026-03-02", [TECH], 22228)
        self.assertIn("# suggestion (x.vtt 01:25:05): NINA KAJI", text)
        self.assertNotIn("Nina Lashkajian", text)

    def test_short_acronyms_need_their_expansion_and_skip_headings(self):
        hl.EXPANSIONS.update({"LPC": "Landmarks Preservation Commission", "UP": "Unity Project"})
        self.addCleanup(lambda: [hl.EXPANSIONS.pop(k, None) for k in ("LPC", "UP")])
        src = hl.Sources(texts={"t.pdf": "Jane Doe, MA, LPC\nMental health counselor\nA COVER-UP\nThe big COVER-UP here"})
        self.assertEqual(hl.tier1_found(src, [("LPC", "acronym"), ("UP", "acronym")]), [])
        src = hl.Sources(texts={"t.pdf": "The Landmarks Preservation Commission (LPC) said"})
        self.assertEqual([t for t, _, _ in hl.tier1_found(src, [("LPC", "acronym")])], ["LPC"])


# ---- pipeline ------------------------------------------------------------------------------
class FakeStages:
    """Stands in for the fetch scripts and the transcriber, writing what they would write."""

    def __init__(self, fetch_rc=0, media_rc=0, durations=(7048.0, 7048.2, 7048.4), transcriber_rc=0,
                 transcript_posted=False):
        self.transcript_posted = transcript_posted
        self.calls: list[list[str]] = []
        self.fetch_rc, self.media_rc, self.durations, self.transcriber_rc = fetch_rc, media_rc, durations, transcriber_rc

    def __call__(self, cmd):
        self.calls.append(cmd)
        script = Path(cmd[1]).name
        if script == "fetch_legistar.py":
            if self.fetch_rc:
                return self.fetch_rc
            out = Path(cmd[cmd.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            if "--transcript-only" in cmd:
                write_manifest(out, [("Hearing Transcript", "t2026-2481-hearing-transcript.pdf")]
                               if self.transcript_posted else [])
                return 0
            (out / "event.json").write_text(json.dumps({"event": {"EventId": int(cmd[2]),
                                                                  "EventDate": "2026-09-09T00:00:00"}}))
            write_docx(out / "report.docx", "The NYPD and the Fire Department.")
            size = (out / "report.docx").stat().st_size
            (out / "manifest.csv").write_text(f"matter_file,filename,bytes\nT1,report.docx,{size}\n")
            return 0
        if script == "fetch_media.py":
            if self.media_rc:
                return self.media_rc
            out = Path(cmd[cmd.index("--out") + 1])
            names = ["NYCC-PV-CH-CHA_260909-102709.mp4", hp.MP3, "hearing-audio-16k.opus"]
            files = []
            for n, d in zip(names, self.durations):
                (out / n).write_bytes(b"x" * 10)
                files.append({"file": n, "bytes": 10, "duration_sec": d})
            (out / "x.vtt").write_text(VTT)
            files.append({"file": "x.vtt", "bytes": (out / "x.vtt").stat().st_size})
            (out / "media.json").write_text(json.dumps({"files": files}))
            return 0
        if script == "transcriber.py":
            if self.transcriber_rc:
                return self.transcriber_rc
            segs = [{"start": 0.0, "end": 5.0, "speaker": 0, "text": "Good morning.", "words": []},
                    {"start": 7.0, "end": 9.0, "speaker": 1, "text": "Thank you.", "words": []}]
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps({"segments": segs, "duration_sec": 7048}))
            Path(cmd[cmd.index("--raw-out") + 1]).write_text("{}")
            return 0
        if script == "render_deepgram_raw.py":
            Path(cmd[3]).write_text("[00:00:00] Speaker 0: Good morning.\n\n")
            return 0
        raise AssertionError(f"unexpected command {cmd}")


class DefaultRootTest(unittest.TestCase):
    def test_raw_folder_is_movies_council_hearings(self):
        self.assertEqual(hp.DEFAULT_ROOT, Path.home() / "Movies" / "council-hearings")

    def test_help_names_the_same_folder(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            hp.main(["--help"])
        self.assertIn("~/Movies/council-hearings", "".join(out.getvalue().split()))


class PipelineTest(Fixture):
    def setUp(self):
        super().setUp()
        self.root = self.dir / "raw"
        self.root.mkdir()
        self.hearings = {h.date: h for h in wh.find(self.db, "2026-01-01", REPO)}
        self.quiet = redirect_stderr(io.StringIO())
        self.quiet.__enter__()
        self.addCleanup(self.quiet.__exit__, None, None, None)
        p = mock.patch.object(hp.shutil, "disk_usage", lambda p: mock.Mock(free=10 ** 12))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(hl, "pdf_text", lambda p: "")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(hp, "pause_between_scripts", lambda: None)
        p.start()
        self.addCleanup(p.stop)

    def queue_0909(self) -> Path:
        return hp.queue(self.root, self.hearings["2026-09-09"])

    def run_with(self, fake, hdir, transcriber=None):
        run = hp.Run(self.root)
        with mock.patch.object(hp, "run_cmd", fake):
            hp.advance(run, hdir, self.db, Date(2026, 12, 2), transcriber, sys.executable)
        return run, hp.load(hdir)

    def test_queue_once_per_hearing(self):
        self.assertIsNotNone(self.queue_0909())
        self.assertIsNone(self.queue_0909())
        st = hp.load(self.root / "2026-09-09-technology-911-emergency-system-outage")
        self.assertEqual(st["stage"], "queued")
        self.assertEqual(st["tech_event_id"], 22696)

    def test_fetch_checks_then_stops_at_the_keyterm_draft(self):
        hdir = self.queue_0909()
        fake = FakeStages()
        run, st = self.run_with(fake, hdir)
        self.assertEqual(st["stage"], "lexicon-drafted")
        self.assertTrue(st["checks"]["legistar"]["ok"])
        self.assertTrue(st["checks"]["media"]["ok"])
        self.assertTrue((hdir / "lexicon-draft.txt").is_file())
        self.assertFalse((hdir / "lexicon.txt").exists())
        self.assertEqual([Path(c[1]).name for c in fake.calls], ["fetch_legistar.py", "fetch_media.py"])
        self.assertEqual(fake.calls[0][2], "22696")
        self.assertIn("--viebit-url", fake.calls[1])
        self.assertEqual(run.notices[-1]["kind"], "done")
        self.assertIn("approve 2026-09-09-technology-911-emergency-system-outage", run.notices[-1]["text"])

    def test_durations_that_disagree_stop_for_a_person(self):
        hdir = self.queue_0909()
        run, st = self.run_with(FakeStages(durations=(7048.0, 7050.5, 7048.0)), hdir)
        self.assertEqual(st["stage"], "needs-person")
        self.assertIn("durations disagree", st["checks"]["media"]["detail"])
        self.assertEqual(run.notices[-1]["kind"], "failure")

    def test_a_403_or_429_blocks_every_download_until_unblocked(self):
        hdir = self.queue_0909()
        run, st = self.run_with(FakeStages(fetch_rc=hp.EXIT_BLOCKED), hdir)
        self.assertEqual(st["stage"], "queued")
        self.assertTrue((self.root / hp.BLOCK_FILE).is_file())
        fake = FakeStages()
        run2, st = self.run_with(fake, hdir)
        self.assertEqual(fake.calls, [])  # nothing called while blocked
        with redirect_stdout(io.StringIO()):
            hp.main(["--root", str(self.root), "unblock", "--by", "test"])
        self.assertFalse((self.root / hp.BLOCK_FILE).exists())
        self.assertTrue((self.root / ".pipeline-blocks.log").is_file())

    def test_one_hearings_downloads_per_run(self):
        a = self.queue_0909()
        b = hp.queue(self.root, self.hearings["2026-06-24"])
        run = hp.Run(self.root)
        fake = FakeStages()
        with mock.patch.object(hp, "run_cmd", fake):
            hp.advance(run, a, self.db, Date(2026, 12, 2), None, sys.executable)
            hp.advance(run, b, self.db, Date(2026, 12, 2), None, sys.executable)
        self.assertEqual(hp.load(b)["stage"], "queued")
        self.assertEqual(len(fake.calls), 2)

    def approve(self, hdir, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            return hp.main(["--root", str(self.root), "--db", str(self.db), "approve", hdir.name,
                            "--by", "test", *extra])

    def test_approve_needs_yes_and_records_the_checksum(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.assertEqual(self.approve(hdir), 2)
        self.assertEqual(hp.load(hdir)["stage"], "lexicon-drafted")
        self.assertEqual(self.approve(hdir, "--yes"), 0)
        st = hp.load(hdir)
        self.assertEqual(st["stage"], "approved")
        self.assertEqual(st["approval"]["sha256"], hp.sha256(hdir / "lexicon.txt"))

    def test_approve_refuses_a_list_that_fails_its_check(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        bad = hdir / "bad.txt"
        bad.write_text("No Source Here\n")
        self.assertEqual(self.approve(hdir, "--yes", "--file", str(bad)), 1)
        self.assertEqual(hp.load(hdir)["stage"], "lexicon-drafted")

    def transcriber(self) -> Path:
        t = self.dir / "transcriber.py"
        t.write_text("raise SystemExit('the fake is patched in; this never runs')\n")
        return t

    def test_no_transcriber_means_an_approved_hearing_waits(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.approve(hdir, "--yes")
        fake = FakeStages()
        _, st = self.run_with(fake, hdir, transcriber=None)
        self.assertEqual(st["stage"], "approved")
        self.assertFalse(any("transcriber" in c[1] for c in fake.calls))

    def test_transcribes_once_after_approval_and_checks_the_result(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.approve(hdir, "--yes")
        fake = FakeStages()
        run, st = self.run_with(fake, hdir, transcriber=self.transcriber())
        self.assertEqual(st["stage"], "transcribed", st["history"][-1])
        cmd = next(c for c in fake.calls if Path(c[1]).name == "transcriber.py")
        self.assertIn("--no-core", cmd)
        self.assertEqual(cmd[cmd.index("--keyterms-file") + 1], str(hdir / "lexicon.txt"))
        self.assertIn("--raw-out", cmd)
        fake2 = FakeStages()
        self.run_with(fake2, hdir, transcriber=self.transcriber())
        self.assertFalse(any(Path(c[1]).name == "transcriber.py" for c in fake2.calls))

    def test_a_list_edited_after_approval_is_refused(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.approve(hdir, "--yes")
        with open(hdir / "lexicon.txt", "a") as f:
            f.write("# source: x\nSomeone Else\n")
        fake = FakeStages()
        _, st = self.run_with(fake, hdir, transcriber=self.transcriber())
        self.assertEqual(st["stage"], "needs-person")
        self.assertIn("changed after it was approved", st["history"][-1]["note"])
        self.assertFalse(any(Path(c[1]).name == "transcriber.py" for c in fake.calls))

    def test_a_failed_transcription_is_never_retried(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.approve(hdir, "--yes")
        _, st = self.run_with(FakeStages(transcriber_rc=1), hdir, transcriber=self.transcriber())
        self.assertEqual(st["stage"], "needs-person")
        fake = FakeStages()
        self.run_with(fake, hdir, transcriber=self.transcriber())
        self.assertFalse(any(Path(c[1]).name == "transcriber.py" for c in fake.calls))

    def test_interrupted_transcription_is_not_retried(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        st = hp.load(hdir)
        hp.set_stage(st, "transcribing", "simulated crash")
        hp.save(hdir, st)
        fake = FakeStages()
        _, st = self.run_with(fake, hdir, transcriber=self.transcriber())
        self.assertEqual(st["stage"], "needs-person")
        self.assertFalse(any(Path(c[1]).name == "transcriber.py" for c in fake.calls))

    def test_existing_paid_output_is_never_overwritten(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        self.approve(hdir, "--yes")
        (hdir / "deepgram-response.json").write_text("{}")
        fake = FakeStages()
        _, st = self.run_with(fake, hdir, transcriber=self.transcriber())
        self.assertEqual(st["stage"], "needs-person")
        self.assertFalse(any(Path(c[1]).name == "transcriber.py" for c in fake.calls))

    def test_post_hearing_refetch_runs_once_when_due(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        st = hp.load(hdir)
        st["refetch_due"] = "2026-12-01"
        hp.save(hdir, st)
        fake = FakeStages()
        _, st = self.run_with(fake, hdir)
        self.assertEqual([Path(c[1]).name for c in fake.calls], ["fetch_legistar.py"])
        self.assertIn("post-hearing", fake.calls[0][-1])
        self.assertTrue(st["checks"]["legistar_post"]["ok"])
        fake2 = FakeStages()
        self.run_with(fake2, hdir)
        self.assertEqual(fake2.calls, [])

    def test_redraft_keeps_the_previous_draft_and_refuses_after_approval(self):
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        first = (hdir / "lexicon-draft.txt").read_text()
        out = io.StringIO()
        with redirect_stdout(out):
            rc = hp.main(["--root", str(self.root), "--db", str(self.db), "redraft", hdir.name])
        self.assertEqual(rc, 0)
        kept = list(hdir.glob("lexicon-draft-before-*.txt"))
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_text(), first)
        st = hp.load(hdir)
        self.assertEqual(st["stage"], "lexicon-drafted")
        self.assertEqual(st["checks"]["lexicon_draft"]["previous"], kept[0].name)
        self.approve(hdir, "--yes")
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
            hp.main(["--root", str(self.root), "--db", str(self.db), "redraft", hdir.name])
        self.assertEqual(len(list(hdir.glob("lexicon-draft-before-*.txt"))), 1)

    def refetched(self) -> Path:
        hdir = self.queue_0909()
        self.run_with(FakeStages(), hdir)
        st = hp.load(hdir)
        st["refetch_due"] = "2026-12-01"
        hp.save(hdir, st)
        self.run_with(FakeStages(), hdir)  # the post-hearing re-fetch takes this run's network turn
        return hdir

    def watch(self, hdir, day, posted=False):
        fake = FakeStages(transcript_posted=posted)
        run = hp.Run(self.root)
        with mock.patch.object(hp, "run_cmd", fake):
            hp.advance(run, hdir, self.db, day, None, sys.executable)
        return fake, run, hp.load(hdir)

    def test_official_transcript_checked_weekly_until_it_appears(self):
        hdir = self.refetched()  # re-fetched on 2026-12-02: the first weekly look is 2026-12-09
        self.assertEqual(hp.load(hdir)["official_transcript"]["next_check"], "2026-12-09")
        fake, _, _ = self.watch(hdir, Date(2026, 12, 3))
        self.assertEqual(fake.calls, [])  # not a week yet
        fake, _, st = self.watch(hdir, Date(2026, 12, 9))
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("--transcript-only", fake.calls[0])
        self.assertEqual(st["official_transcript"]["status"], "watching")
        self.assertEqual(st["official_transcript"]["next_check"], "2026-12-16")
        fake, run, st = self.watch(hdir, Date(2026, 12, 16), posted=True)
        self.assertEqual(len(fake.calls), 1)
        ot = st["official_transcript"]
        self.assertEqual(ot["status"], "found")
        self.assertIn("2026-12-16-transcript-check/t2026-2481-hearing-transcript.pdf", ot["file"])
        self.assertTrue(any("official transcript is in" in n["text"] for n in run.notices))
        fake, _, _ = self.watch(hdir, Date(2026, 12, 23))
        self.assertEqual(fake.calls, [])  # found: no more checks

    def test_official_transcript_watch_stops_after_90_days(self):
        hdir = self.refetched()
        self.watch(hdir, Date(2026, 12, 9))
        fake, run, st = self.watch(hdir, Date(2027, 3, 2))
        self.assertEqual(fake.calls, [])
        self.assertEqual(st["official_transcript"]["status"], "gave-up")
        self.assertTrue(any("90 days" in n["text"] for n in run.notices))

    def test_official_transcript_already_downloaded_needs_no_check(self):
        hdir = self.refetched()
        write_manifest(hdir / "legistar" / "2026-12-01-post-hearing",
                       [("Hearing Transcript 9/9/26", "int-1-2026-hearing-transcript-9-9-26.pdf")])
        fake, _, st = self.watch(hdir, Date(2026, 12, 3))
        self.assertEqual(fake.calls, [])
        self.assertEqual(st["official_transcript"]["status"], "found")

    def test_a_403_on_the_transcript_check_blocks_downloads(self):
        hdir = self.refetched()
        fake = FakeStages(fetch_rc=hp.EXIT_BLOCKED)
        run = hp.Run(self.root)
        with mock.patch.object(hp, "run_cmd", fake):
            hp.advance(run, hdir, self.db, Date(2026, 12, 9), None, sys.executable)
        self.assertTrue((self.root / hp.BLOCK_FILE).is_file())
        self.assertEqual(hp.load(hdir)["official_transcript"]["checks"], [])

    def test_run_command_queues_newest_first_and_writes_the_last_run_file(self):
        fake = FakeStages()
        out = io.StringIO()
        with mock.patch.object(hp, "run_cmd", fake), redirect_stdout(out):
            hp.main(["--root", str(self.root), "--db", str(self.db), "run", "--since", "2026-01-01"])
        last = json.loads((self.root / hp.LAST_RUN).read_text())
        self.assertEqual(last["queued"][0], "2026-09-09-technology-911-emergency-system-outage")
        self.assertEqual(fake.calls[0][2], "22696")  # the newest hearing is fetched first
        self.assertEqual(last["stages"]["2026-09-09-technology-911-emergency-system-outage"], "lexicon-drafted")
        self.assertNotIn("2026-09-30-technology-311", " ".join(last["queued"]))


if __name__ == "__main__":
    unittest.main()
