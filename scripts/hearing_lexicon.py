#!/usr/bin/env python3
"""Draft and check one hearing's Deepgram keyterm list from that hearing's own sources.

Python 3.11 to 3.15, standard library only (uses `pdftotext` from poppler when it is on PATH,
to read the Council's PDFs). No network access.

    python3 scripts/hearing_lexicon.py draft --hearing-dir "$D" --date 2026-09-09 \
        --committee "Committee on Technology" [--committee ...] --event-id 22696 --out "$D/lexicon-draft.txt"
    python3 scripts/hearing_lexicon.py check "$D/lexicon.txt" [--hearing-dir "$D" --date ... --committee ...]

The rules are `lexicon/README.md`'s: only this hearing's people, organizations and terms; every
term with a source comment; never a general list; at most 100 terms and 500 tokens (Deepgram,
https://developers.deepgram.com/docs/keyterm), and 20 to 50 is the target. The draft:

1. **Roster.** Members of each committee at the hearing, and the Speaker, active on the hearing
   date, from the local Legistar index (`office_records`). Middle initials are dropped because
   they are not spoken, as in the 2026-10-16 list.
2. **Tier 1, only where this hearing uses it.** A name from `lexicon/civic-dictionary/` (agencies,
   acronyms, Council Members, State legislators) is added only when it appears in this hearing's
   own documents (`legistar/`) or the Council's captions (`*.vtt`), with the file and count.
   Acronyms must match in capitals; names match without regard to case or accents.
3. **The Council's official transcript**, when this hearing's papers include it (a "Hearing
   Transcript" attachment, dated this hearing's day or undated on the hearing's own matter). Each
   speaker label (`NINA LASHKAJIAN:`) is a person who spoke. The spelling comes from the same
   document in mixed case: its appearance list or its prose ("My name is Nina Lashkajian"). A label
   that is only a title and a surname (`ASSISTANT COMMISSIONER FOARD:`) takes the full name from the
   appearance list. A label with no mixed-case spelling anywhere stays a comment.
4. **Self-introductions in the captions** ("MY NAME IS ...") are listed as commented-out
   suggestions. Captions are in capitals, so a person must write the name's spelling. When a
   caption name matches an official-transcript name, the official spelling is used and is active.

Anything over the target goes in as a commented-out suggestion, not a term. The draft is a
draft: a person reads it, edits it and approves it (`hearing_pipeline.py approve`).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TERMS_CSV = REPO / "lexicon" / "civic-dictionary" / "terms.csv"
HOTWORDS = REPO / "lexicon" / "civic-dictionary" / "hotwords.txt"
MAX_TERMS = 100
MAX_TOKENS = 500
TARGET_TERMS = 50
TIER1_MAX = 25        # tier 1 terms beyond this become suggestions
PERSON_KINDS = ("council-member", "state-senator", "state-assembly-member")
TIER1_KINDS = ("agency", "acronym", "council-member", "state-senator", "state-assembly-member")
INTRO_RE = re.compile(r"\bNAME(?: IS|'S)\s+([A-Z][A-Z.'\-]+(?:\s+[A-Z][A-Z.'\-]+){1,3})")
INTRO_STOP = {"THE", "A", "AN", "HERE", "HAPPY", "PROUD", "GOING", "NOT", "SO", "VERY", "ALSO",
              "JOINED", "CHAIR", "COUNCIL", "COUNCILMEMBER", "TESTIFYING", "SPEAKING", "HONORED",
              "PLEASED", "GRATEFUL", "SORRY", "SURE", "GLAD", "AND", "WITH", "FROM", "ON", "IN",
              "I'M", "IM", "I", "AM", "PUBLIC", "DEPUTY", "ASSISTANT", "SENIOR", "EXECUTIVE", "DIRECTOR",
              "COMMISSIONER", "PRESIDENT", "FOUNDER", "STAFF", "POLICY", "LEGAL", "AT", "OF", "FOR"}


# ---- text helpers ------------------------------------------------------------------------
def fold(text: str) -> str:
    """Lower case, accents removed, curly quotes straightened."""
    text = text.replace("’", "'").replace("‘", "'")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def drop_initials(name: str) -> str:
    """'Carmen N. De La Rosa' -> 'Carmen De La Rosa'."""
    return " ".join(w for w in name.split() if not re.fullmatch(r"[A-Z]\.?", w))


def tokens(term: str) -> int:
    """The workspace transcription script's approximation: words separated by spaces."""
    return len(term.split())


def vtt_text(path: Path) -> str:
    """Caption text with cue timings and settings removed, each line once (captions roll up)."""
    seen, out = set(), []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line == "WEBVTT" or "-->" in line or line.isdigit():
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line not in seen:
            seen.add(line)
            out.append(line)
    return "\n".join(out)


def vtt_cues(path: Path) -> list[tuple[str, str]]:
    """[(HH:MM:SS, text)] for each cue line, roll-up duplicates removed."""
    out, seen, ts = [], set(), "00:00:00"
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if "-->" in line:
            ts = line.split("-->")[0].strip()[:8]
            if ts.count(":") == 1:
                ts = "00:" + ts[:5]
            continue
        if not line or line == "WEBVTT" or line.isdigit():
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line not in seen:
            seen.add(line)
            out.append((ts, line))
    return out


def docx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except (KeyError, zipfile.BadZipFile, OSError):
        return ""
    return re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))


def pdf_text(path: Path) -> str | None:
    """Text of a PDF via pdftotext, or None when pdftotext is not installed."""
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    r = subprocess.run([exe, "-q", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=120)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


@dataclass
class Sources:
    """This hearing's own texts, by short label (file name), plus notes on what was unreadable."""
    texts: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    roster: list[tuple[str, str]] = field(default_factory=list)   # (name as spoken, source line)

    def all_text(self) -> str:
        return "\n".join(self.texts.values())


# A bill's Legistar attachments include the full Stated Meeting where it was introduced: agenda,
# minutes and transcript. Those name every Council Member and dozens of agencies, none of them
# because of this hearing, so they are not this hearing's sources (2026-03-02 test run: they
# added LAW, DOC, TLC and two Council Members from outside the committee to the draft).
OTHER_MEETING_RE = re.compile(r"stated-meeting", re.IGNORECASE)


def read_sources(hearing_dir: Path) -> Sources:
    s = Sources()
    leg = hearing_dir / "legistar"
    skipped, seen, copies = [], set(), 0
    for f in sorted(leg.rglob("*")) if leg.is_dir() else []:
        if f.suffix.lower() in (".pdf", ".docx") and OTHER_MEETING_RE.search(f.name):
            skipped.append(f.name)
            continue
        if f.suffix.lower() in (".pdf", ".docx"):
            # The Council attaches one committee report, testimony and transcript to every bill
            # at the hearing; read each file once, or a name said once counts once per bill.
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            if digest in seen:
                copies += 1
                continue
            seen.add(digest)
        if f.suffix.lower() == ".pdf":
            t = pdf_text(f)
            if t is None:
                s.notes.append("pdftotext is not installed, so the Council's PDFs were not read")
                break
            s.texts[f"legistar/{f.relative_to(leg)}"] = t
        elif f.suffix.lower() == ".docx":
            s.texts[f"legistar/{f.relative_to(leg)}"] = docx_text(f)
    if copies:
        s.notes.append(f"read {copies} identical attachment copies once each")
    if skipped:
        s.notes.append(f"skipped {len(skipped)} Stated Meeting file(s), not this hearing's: {', '.join(skipped)}")
    for f in sorted(hearing_dir.glob("*.vtt")):
        s.texts[f.name] = vtt_text(f)
    if not any(k.endswith(".vtt") for k in s.texts):
        s.notes.append("no Council captions (.vtt) yet")
    return s


# ---- roster ------------------------------------------------------------------------------
def roster(db: Path, committees: list[str], date: str) -> list[tuple[str, str]]:
    """[(name without initials, source comment)] for each committee's members and the Speaker."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    out, seen = [], set()
    try:
        for body in committees:
            rows = con.execute(
                "SELECT p.full_name, o.title, o.body_id FROM office_records o JOIN people p USING (person_id) "
                "WHERE o.body_name = ? AND (o.start IS NULL OR o.start <= ?) AND (o.end IS NULL OR o.end >= ?) "
                "ORDER BY o.role != 'chair', p.last_name", (body, date, date)).fetchall()
            for full, title, body_id in rows:
                name = drop_initials(full)
                if name not in seen:
                    seen.add(name)
                    out.append((name, f"Legistar OfficeRecords, {body} (body {body_id}), {title}, active {date}"))
        for full, title in con.execute(
                "SELECT p.full_name, o.title FROM office_records o JOIN people p USING (person_id) "
                "WHERE o.body_name = 'City Council' AND o.title = 'The Speaker' "
                "AND (o.start IS NULL OR o.start <= ?) AND (o.end IS NULL OR o.end >= ?)", (date, date)):
            name = drop_initials(full)
            if name not in seen:
                seen.add(name)
                out.append((name, f"Legistar OfficeRecords, City Council, {title}, active {date}"))
    finally:
        con.close()
    return out


def council_members(db: Path, date: str) -> list[str]:
    """Every Council Member in office on `date` (local index, middle initials dropped).

    For checking names, not for keyterms: the keyterm list holds only this hearing's people."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT DISTINCT p.full_name FROM office_records o JOIN people p USING (person_id) "
            "WHERE o.body_name = 'City Council' AND (o.start IS NULL OR o.start <= ?) "
            "AND (o.end IS NULL OR o.end >= ?) ORDER BY p.last_name", (date, date)).fetchall()
    finally:
        con.close()
    return [drop_initials(r[0]) for r in rows]


# ---- tier 1 matches ----------------------------------------------------------------------
def tier1_terms(terms_csv: Path = TERMS_CSV, hotwords: Path = HOTWORDS) -> list[tuple[str, str]]:
    hot = {line.strip() for line in hotwords.read_text(encoding="utf-8").splitlines() if line.strip()}
    out = []
    with open(terms_csv, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            kinds = set((row.get("kind") or "").split(";")) | set((row.get("kind") or "").split("|"))
            if row["term"] in hot and kinds & set(TIER1_KINDS):
                out.append((row["term"], (row.get("kind") or "")))
                EXPANSIONS[row["term"]] = row.get("expansion") or ""
    return out


EXPANSIONS: dict[str, str] = {}   # acronym -> what it stands for, filled by tier1_terms()
SHORT_ACRONYM = 3                 # an acronym this short also needs its expansion in the sources


def expansion_found(term: str, folded_all: str) -> bool:
    """True unless `term` is a short acronym whose expansion is in none of the sources.

    "LPC" after a counselor's name in testimony is a credential, not the Landmarks Preservation
    Commission (2026-06-24 test run); the commission's full name would be there if it were meant."""
    if not (term.isupper() and len(term) <= SHORT_ACRONYM):
        return True
    exp = fold(EXPANSIONS.get(term, ""))
    exp = re.sub(r"^(new york city|nyc) ", "", exp)
    return bool(exp) and exp in folded_all


def is_caption(label: str) -> bool:
    return label.lower().endswith(".vtt")


def count_in(term: str, kind: str, text: str, folded: str, caption: bool = False) -> int:
    if term.isupper() and len(term) <= 6:
        # An acronym needs capitals to match, so it is never matched in the Council's captions,
        # which are all capitals ("UP", "LAW" and "DOT" are ordinary words there). Nor in a line
        # with no lower case (a heading: "COVER-UP"), nor joined to a word by a hyphen.
        if caption:
            return 0
        return sum(len(re.findall(rf"(?<![A-Za-z0-9\-]){re.escape(term)}(?![A-Za-z0-9\-])", line))
                   for line in text.splitlines() if re.search(r"[a-z]", line))
    t = fold(term)
    if len(t) < 4:
        return 0  # too short to match safely without case
    return len(re.findall(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", folded))


def tier1_found(src: Sources, candidates: list[tuple[str, str]],
                skip: set[str] | None = None) -> list[tuple[str, int, str]]:
    """[(term, total count, 'file: n, file: n')] for tier 1 terms this hearing's sources use.

    A person (Council Member, State legislator) counts only when named at least twice: a
    committee report's history section names former officials who are not in the room, and one
    caption line can name someone else who shares a legislator's name. `skip` holds folded names already listed (the roster),
    compared with middle initials dropped.
    """
    per = {label: (text, fold(text)) for label, text in src.texts.items()}
    folded_all = re.sub(r"\s+", " ", "\n".join(ft for _, ft in per.values()))
    skip = skip or set()
    found = []
    for term, kind in candidates:
        if fold(drop_initials(term)) in skip or not expansion_found(term, folded_all):
            continue
        counts = {label: count_in(term, kind, t, ft, is_caption(label)) for label, (t, ft) in per.items()}
        counts = {k: v for k, v in counts.items() if v}
        if any(k in kind for k in PERSON_KINDS) and sum(counts.values()) < 2:
            continue
        if counts:
            where = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:3])
            found.append((term, sum(counts.values()), where))
    found.sort(key=lambda x: (-x[1], x[0]))
    return found


def self_introductions(hearing_dir: Path) -> list[tuple[str, str, str]]:
    """[(NAME AS CAPTIONED, timestamp, caption file)] from 'MY NAME IS ...' lines."""
    out, seen = [], set()
    for f in sorted(hearing_dir.glob("*.vtt")):
        for ts, line in vtt_cues(f):
            for m in INTRO_RE.finditer(line.upper()):
                words = []
                for w in m.group(1).split():
                    if w.strip(".") in INTRO_STOP:
                        break
                    words.append(w)
                if len(words) >= 2:
                    name = " ".join(words[:3]).rstrip(".,")
                    if name not in seen:
                        seen.add(name)
                        out.append((name, ts, f.name))
    return out


# ---- the Council's official transcript ----------------------------------------------------
# The Council's transcript is posted weeks after a hearing as a matter attachment named
# "Hearing Transcript" (on the hearing's own T matter) or "Hearing Transcript 3/2/26" (on each
# bill heard). "Hearing Transcript - Stated Meeting ..." and other dates are other meetings.
TRANSCRIPT_ATTACHMENT_RE = re.compile(r"^Hearing Transcript(?:\s+(\d{1,2})/(\d{1,2})/(\d{2,4}))?$", re.I)
LABEL_RE = re.compile(r"^\s*([A-Z][A-Z.'’\- ]*[A-Z.])\s*:(?:\s|$)")
NOT_SPEAKERS = {"HELD AT", "COUNCIL MEMBERS", "OTHER COUNCIL MEMBERS ATTENDING", "START", "RECESS",
                "SERGEANT-AT-ARMS", "SERGEANT AT ARMS", "COMMITTEE CLERK", "CLERK", "UNIDENTIFIED",
                "UNKNOWN", "MODERATOR", "AUDIENCE", "ALL", "NOTE", "ATTENDANCE", "PANEL", "VOICE"}
COUNCIL_TITLES = ("CHAIRPERSON", "CHAIR", "COUNCIL MEMBER", "COUNCILMEMBER", "SPEAKER", "MAJORITY LEADER",
                  "MINORITY LEADER", "PUBLIC ADVOCATE", "BOROUGH PRESIDENT", "COMPTROLLER",
                  "COMMITTEE COUNSEL", "COUNSEL")
TITLE_WORDS = {"COMMISSIONER", "DIRECTOR", "CHANCELLOR", "OFFICER", "PRESIDENT", "SECRETARY", "CHIEF",
               "ADMINISTRATOR", "MANAGER", "SUPERINTENDENT", "ADVISOR", "ADVISER", "COORDINATOR",
               "INSPECTOR", "CAPTAIN", "LIEUTENANT", "SERGEANT", "SENATOR", "ASSEMBLYMEMBER", "ASSEMBLY",
               "MEMBER", "JUDGE", "DR.", "DR", "MR.", "MS.", "MRS.", "MX."}
TITLE_STARTS = {"council", "committee", "chair", "chairperson", "commissioner", "speaker", "public",
                "deputy", "assistant", "executive", "director", "members", "other"}  # "Council Members Aldebol"
CASED_NAME_RE = re.compile(r"^((?:[A-Z][a-zA-Z.'’\-]+|de|la|del|van|von|da|y)(?: (?:[A-Z][a-zA-Z.'’\-]+|de|la|"
                           r"del|van|von|da|y)){1,5})$")
MY_NAME_RE = re.compile(r"\b(?:[Mm]y name is|I am|I'm)\s+((?:[A-Z][a-zA-Z.'’\-]+\s+){1,4}?[A-Z][a-zA-Z'’\-]+)")


@dataclass
class OfficialName:
    label: str           # as the transcript prints it, without the colon
    name: str | None     # mixed-case spelling from the same document, or None
    kind: str            # "council" (Council Members, counsel) | "official" (titled) | "witness"
    turns: int           # how many times the label opens a turn
    page: int            # page of the first turn (form feeds in pdftotext's output)
    spelling_from: str   # where `name` came from: "appearance list" or "page N" (prose)


@dataclass
class OfficialTranscript:
    file: str                                   # path under the hearing folder
    names: list[OfficialName]
    text: str


def _hearing_day(m: re.Match, date: str) -> bool:
    if not m.group(1):
        return True
    y = int(m.group(3))
    y = y + 2000 if y < 100 else y
    return f"{y:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" == date


def is_hearing_transcript(attachment_name: str, date: str) -> bool:
    """Is this Legistar attachment the Council's transcript of the hearing held on `date`?"""
    m = TRANSCRIPT_ATTACHMENT_RE.match((attachment_name or "").strip())
    return bool(m) and _hearing_day(m, date)


def official_transcript_files(hearing_dir: Path, date: str) -> list[Path]:
    """This hearing's "Hearing Transcript" attachments, one per distinct file, from every
    manifest.csv under `legistar/` (the first download and later re-checks)."""
    out, seen = [], set()
    leg = hearing_dir / "legistar"
    for manifest in sorted(leg.rglob("manifest.csv")) if leg.is_dir() else []:
        with open(manifest, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                p = manifest.parent / (r.get("filename") or "")
                if not is_hearing_transcript(r.get("attachment_name") or "", date) or not p.is_file():
                    continue
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                if digest not in seen:
                    seen.add(digest)
                    out.append(p)
    return out


def _cased_names(front: str) -> list[str]:
    """Mixed-case names at the start of front-matter lines ("Laura Moraff, Staff Attorney ...")."""
    out = []
    for line in front.split("\n"):
        cand = re.sub(r"^B E F O R E:\s*", "", line.replace("\u200b", "").replace("\f", "").strip())
        cand = re.sub(r"^(?:Hon|Dr|Mr|Ms|Mrs|Mx)\.?\s+", "", cand.split(",")[0].strip())
        if cand and not cand.isupper() and CASED_NAME_RE.match(cand) \
                and fold(cand.split()[0]) not in TITLE_STARTS:
            out.append(drop_initials(cand))
    return out


def _same_person(caps: list[str], cased: str, surname_only: bool = False) -> bool:
    """Do the capitals' words name the person in `cased`? A full name: all words, or the first
    and last. After a title ("CHAIRPERSON DE LA ROSA"): the words end the cased name."""
    w = fold(cased).split()
    c = [fold(x) for x in caps]
    if not w or not c:
        return False
    if surname_only:
        return len(w) > len(c) and w[-len(c):] == c
    return w == c or (len(c) >= 2 and c[0] == w[0] and c[-1] == w[-1])


def parse_official(text: str) -> list[OfficialName]:
    """Every person who opens a turn in an official transcript, with the spelling the same
    document gives in mixed case. Never a name from anywhere else."""
    lines = text.split("\n")  # not splitlines(): it splits at the form feeds that mark pages
    labels: dict[str, list[int]] = {}
    first_body = None
    for i, line in enumerate(lines):
        m = LABEL_RE.match(line.replace("\u200b", ""))
        if not m:
            continue
        label = re.sub(r"\s+", " ", m.group(1)).strip()
        if label in NOT_SPEAKERS or label.startswith(("UNIDEN", "COMMITTEE ON ", "SUBCOMMITTEE ON ")) or re.fullmatch(r"(?:[A-Z] ){2,}[A-Z]", label) or "ATTENDING" in label:
            continue
        if first_body is None:
            first_body = i
        labels.setdefault(label, []).append(i)
    front = "\n".join(lines[:first_body or 0])
    roster = _cased_names(front)
    prose = [(m.group(1), text.count("\f", 0, m.start()) + 1) for m in MY_NAME_RE.finditer(text)]
    page_of = lambda i: "\n".join(lines[:i]).count("\f") + 1  # noqa: E731
    out = []
    for label, at in labels.items():
        kind, rest, titled = "witness", label, False
        for t in COUNCIL_TITLES:
            if label == t or label.startswith(t + " "):
                kind, rest, titled = "council", label[len(t):].strip(), True
                break
        else:
            words = label.split()
            idx = [k for k, w in enumerate(words) if w in TITLE_WORDS]
            if idx:
                kind, rest, titled = "official", " ".join(words[idx[-1] + 1:]), True
        caps = rest.split()
        if not caps:
            continue
        name, where = None, ""
        hits = sorted({c for c in roster if _same_person(caps, c) or (titled and _same_person(caps, c, True))})
        if len(hits) == 1:
            name, where = hits[0], "appearance list"
        elif len(caps) >= 2:
            for cand, page in prose:
                if _same_person(caps, cand) and fold(cand) == fold(rest):
                    name, where = cand, f"page {page}"
                    break
            if not name:
                m = re.search(r"(?<![A-Za-z])" + r"\s+".join(re.escape(w) for w in caps) + r"(?![A-Za-z])",
                              text, re.I)
                while m and m.group(0).isupper():
                    m = re.compile(m.re.pattern, re.I).search(text, m.end())
                if m:
                    name, where = re.sub(r"\s+", " ", m.group(0)), f"page {text.count(chr(12), 0, m.start()) + 1}"
        out.append(OfficialName(label, name, kind, len(at), page_of(at[0]), where))
    return out


def official_transcript(hearing_dir: Path, date: str) -> OfficialTranscript | None:
    files = official_transcript_files(hearing_dir, date)
    for f in files:
        t = pdf_text(f) if f.suffix.lower() == ".pdf" else docx_text(f)
        if t:
            return OfficialTranscript(str(f.relative_to(hearing_dir)), parse_official(t), t)
    return None


def match_name(heard: str, names: list[str]) -> str | None:
    """The one name in `names` that `heard` (a caption or a published label) most likely means.

    Same name ignoring case and accents; else the same first name and a surname that shares most
    of its letters or contains the other ("NINA KAJI" -> "Nina Lashkajian"); else the same surname
    and a close first name; else first and last names both close ("MAEDA RAMEN" -> "Medha Raman").
    None when no name fits, or two fit equally well."""
    from difflib import SequenceMatcher
    h = fold(drop_initials(heard)).split()
    if len(h) < 2:
        return None
    exact = [n for n in names if fold(drop_initials(n)).split() == h]
    if exact:
        return exact[0]
    scored = []
    for n in names:
        w = fold(drop_initials(n)).split()
        if len(w) < 2:
            continue
        last = SequenceMatcher(None, h[-1], w[-1]).ratio()
        first = SequenceMatcher(None, h[0], w[0]).ratio()
        if h[0] == w[0] and (last >= 0.5 or h[-1] in w[-1] or w[-1] in h[-1]):
            scored.append((1 + last, n))
        elif h[-1] == w[-1] and first >= 0.6:
            scored.append((1 + first, n))
        elif first >= 0.6 and last >= 0.6 and first + last >= 1.4:
            scored.append(((first + last) / 2, n))
    scored.sort(reverse=True)
    if len(scored) == 1 or (len(scored) > 1 and scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


# ---- draft -------------------------------------------------------------------------------
def caption_disagreements(hearing_dir: Path, date: str) -> list[tuple[str, str]]:
    """[(name as captioned, official transcript spelling)] where the two differ."""
    off = official_transcript(hearing_dir, date)
    names = [n.name for n in off.names if n.name] if off else []
    out = []
    for heard, _, _ in self_introductions(hearing_dir):
        m = match_name(heard, names)
        if m and fold(m) != fold(heard):
            out.append((heard, m))
    return out


def draft(hearing_dir: Path, db: Path, date: str, committees: list[str], event_id: int | None,
          topic: str = "", target: int = TARGET_TERMS) -> str:
    src = read_sources(hearing_dir)
    people = roster(db, committees, date) if db and db.is_file() else []
    lines = [
        f"# DRAFT Deepgram keyterms for the {date} hearing"
        + (f" (Legistar event {event_id})" if event_id else "") + f": {', '.join(committees)}.",
        "# Written by scripts/hearing_lexicon.py from this hearing's own sources. A person reads it,",
        "# edits it and approves it (hearing_pipeline.py approve) before anything is sent to Deepgram.",
        "# Rules: lexicon/README.md. Commented-out lines are suggestions, not terms.",
    ]
    if topic:
        lines.append(f"# Topic: {topic}")
    for n in src.notes:
        lines.append(f"# NOTE: {n}.")
    used: set[str] = set()
    n_terms = 0

    def add_block(comment: str, terms: list[str]) -> None:
        nonlocal n_terms
        terms = [t for t in terms if fold(t) not in used]
        if not terms:
            return
        lines.extend(["", f"# source: {comment}"])
        for t in terms:
            used.add(fold(t))
            if n_terms < target:
                lines.append(t)
                n_terms += 1
            else:
                lines.append(f"# suggestion (over the {target}-term target): {t}")

    by_source: dict[str, list[str]] = {}
    for name, why in people:
        by_source.setdefault(why, []).append(name)
    for why, names in by_source.items():
        add_block(why + ". Middle initials dropped: they are not spoken.", names)

    off = official_transcript(hearing_dir, date)
    official_spelled = []
    if off:
        lines.extend(["", f"# The Council's official transcript ({off.file}): {len(off.names)} speaker labels. Each",
                      "# name below opened at least one turn there; its spelling is the same document's."])
        for n in off.names:
            if not n.name:
                lines.append(f"# official transcript label {n.label!r} (page {n.page}) has no mixed-case "
                             f"spelling in the document; write it from another source before adding it")
                continue
            official_spelled.append(n.name)
            add_block(f"the Council's official transcript, {off.file}, page {n.page}: speaker label "
                      f"{n.label!r}, {n.turns} turn{'s' if n.turns != 1 else ''}; spelling from the "
                      f"{n.spelling_from}", [n.name])

    for k, (term, total, where) in enumerate(tier1_found(src, tier1_terms(), set(used))):
        times = "once" if total == 1 else f"{total} times"
        if k >= TIER1_MAX:
            lines.append(f"# suggestion (tier 1, used {times}: {where}): {term}")
            continue
        add_block(f"NYC civic dictionary (lexicon tier 1), used {times} in this hearing's sources ({where})",
                  [term])

    intros = self_introductions(hearing_dir)
    if intros:
        lines.extend(["", "# Self-introductions in the Council's captions. Captions are in capitals: write the",
                      "# spelling from another source (testimony, the committee report, a Zoom tile) before",
                      "# un-commenting one. Never add a name from memory. One that matches a name in the",
                      "# official transcript takes that spelling and is active."])
        for name, ts, fname in intros:
            official = match_name(name, official_spelled)
            if not official:
                lines.append(f"# suggestion ({fname} {ts}): {name}")
            elif fold(official) in used:
                lines.append(f"# caption ({fname} {ts}): {name} = official transcript {official!r}, active above")
            else:
                add_block(f"caption self-introduction ({fname} {ts}) {name!r}, spelled as in the "
                          f"official transcript ({off.file})", [official])
    lines.append("")
    return "\n".join(lines)


# ---- check -------------------------------------------------------------------------------
@dataclass
class Report:
    terms: list[str]
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def token_count(self) -> int:
        return sum(tokens(t) for t in self.terms)


def parse(text: str) -> list[tuple[str, str | None]]:
    """[(term, the source comment of its block or None)]. Comment lines and blanks are skipped."""
    out, source = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            source = None if source is None else source
            continue
        if line.startswith("#"):
            m = re.match(r"#\s*source:\s*(.+)", line, re.I)
            if m:
                source = m.group(1).strip()
            continue
        term = line.split("#", 1)[0].strip()
        inline = line.split("#", 1)[1].strip() if "#" in line else ""
        if term:
            out.append((term, inline if re.match(r"source:", inline, re.I) else source))
    return out


def check(text: str, sources_text: str | None = None, roster_names: list[str] | None = None,
          deny: list[str] | None = None) -> Report:
    parsed = parse(text)
    terms = [t for t, _ in parsed]
    errors, warnings = [], []
    if not terms:
        errors.append("no terms")
    if len(terms) > MAX_TERMS:
        errors.append(f"{len(terms)} terms; Deepgram allows {MAX_TERMS}")
    ntok = sum(tokens(t) for t in terms)
    if ntok > MAX_TOKENS:
        errors.append(f"about {ntok} tokens; Deepgram allows {MAX_TOKENS}")
    if len(terms) > TARGET_TERMS:
        warnings.append(f"{len(terms)} terms; Deepgram recommends 20 to 50")
    for t, src in parsed:
        if not src:
            errors.append(f"no source comment for {t!r}")
    dupes = [t for t, n in Counter(fold(t) for t in terms).items() if n > 1]
    if dupes:
        errors.append(f"listed twice: {', '.join(dupes)}")
    if deny:
        denied = {fold(d) for d in deny if d.strip()}
        for t in terms:
            if fold(t) in denied:
                errors.append(f"{t!r} is on the deny list (a name that must not be sent unless that person speaks)")
    if sources_text is not None:
        hay = fold(sources_text)
        known = {fold(n) for n in roster_names or []}
        for t in terms:
            if fold(t) not in known and fold(t) not in hay:
                warnings.append(f"{t!r} is not in this hearing's roster, documents or captions; check its source")
    return Report(terms, errors, warnings)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("draft", "check"):
        p = sub.add_parser(name)
        p.add_argument("--hearing-dir", type=Path)
        p.add_argument("--db", type=Path, help="Legistar index (default $LEGISTAR_DB_PATH)")
        p.add_argument("--date")
        p.add_argument("--committee", action="append", default=[])
        p.add_argument("--deny-file", type=Path, help="names that must never be sent (one per line, # comments)")
    sub.choices["draft"].add_argument("--event-id", type=int)
    sub.choices["draft"].add_argument("--topic", default="")
    sub.choices["draft"].add_argument("--out", type=Path, required=True)
    sub.choices["check"].add_argument("file", type=Path)
    a = ap.parse_args(argv)
    import os
    db = a.db or Path(os.environ.get("LEGISTAR_DB_PATH") or Path.home() / "legistar" / "legistar.db")
    if a.cmd == "draft":
        if not (a.hearing_dir and a.date and a.committee):
            ap.error("draft needs --hearing-dir, --date and at least one --committee")
        text = draft(a.hearing_dir, db, a.date, a.committee, a.event_id, a.topic)
        a.out.write_text(text, encoding="utf-8")
        rep = check(text)
        print(f"wrote {a.out}: {len(rep.terms)} terms, about {rep.token_count} tokens", file=sys.stderr)
        return 0 if rep.ok else 1
    deny = parse_deny(a.deny_file) if a.deny_file else None
    src_text = roster_names = None
    if a.hearing_dir:
        src_text = read_sources(a.hearing_dir).all_text()
        if a.date and a.committee and db.is_file():
            roster_names = [n for n, _ in roster(db, a.committee, a.date)]
    rep = check(a.file.read_text(encoding="utf-8"), src_text, roster_names, deny)
    for e in rep.errors:
        print(f"ERROR: {e}")
    for w in rep.warnings:
        print(f"warning: {w}")
    print(f"{len(rep.terms)} terms, about {rep.token_count} tokens: {'OK' if rep.ok else 'FAIL'}")
    return 0 if rep.ok else 1


def parse_deny(path: Path) -> list[str]:
    return [ln.split("#", 1)[0].strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.split("#", 1)[0].strip()]


if __name__ == "__main__":
    sys.exit(main())
