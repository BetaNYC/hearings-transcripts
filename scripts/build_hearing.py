#!/usr/bin/env python3
"""Build the public exports for one NYC Council hearing or City board meeting, then rebuild index.html.

Pure standard library. Tested range: Python 3.11 to 3.14.

A Council hearing's meta names its Legistar event ("legistar"). A City board meeting has no
Legistar event: its meta names the page the City posted it on ("source", an https URL) and the
body's short name ("body_kind", for example "RABRC"). See check_meta().

Inputs (all local files):
  --meta            hand-written hearing metadata (scripts/meta/<slug>.json)
  --deepgram        Deepgram intermediate JSON: {segments:[{start,end,speaker,text,
                    words:[{w,s,e}]}], duration_sec, model}
  --labels          speaker labels JSON: list indexed by turn id,
                    {i,name,role,confidence,evidence}
  --transcript      unedited transcript text  ([HH:MM:SS] Name: text, one turn per block)
  --transcript-clean  clean-verbatim transcript text (same turns, same prefixes)
  --audio-opus      optional: Opus audio to copy into media/ (must be < 100 MB)
  --panels          optional: panels.json to copy into the hearing folder (validated against
                    the turns); scripts/build_panels.py draws it
  --legistar-pre-dir [--legistar-post-dir]
                    optional: rebuild legistar/ (documents + manifest.csv) from the pre-hearing
                    scripts/fetch_legistar.py folder, plus the post-hearing re-download when there
                    is one (newer copies win). --legistar-pre-readme / --legistar-post-json read
                    the hand-made 2026-10-05 format instead.
                    If omitted, the existing legistar/manifest.csv is kept.
                    A file named in the meta's "legistar_not_hosted" ({filename: note}) is not
                    copied: manifest.csv gains "hosted" and "note" columns and the pages link
                    to the Council's copy. Used when a document shows a member of the public's
                    personal contact details.

  documents/        a City board meeting's documents are hand-built, not fetched: put the files and
                    documents/manifest.csv in the hearing folder (see DOCUMENT_FIELDS); the build
                    checks them and the pages list them. Council hearings use legistar/.

  python3 scripts/build_hearing.py --index-only     rebuilds the site's root pages only: index.html,
                                                   about.html, and the menu and footer around
                                                   whats-changed.html's generated list.

A "turn" is a run of consecutive Deepgram segments with the same speaker cluster
and a gap under 5 seconds between them. Turn ids are 0-based and match the
speaker-labels index. The script refuses to write anything if the turn count,
the [HH:MM:SS] prefixes, or the speaker names in either transcript disagree.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import itertools
import json
import re
import shutil
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import names  # noqa: E402
from feedback import (  # noqa: E402
    CORRECTIONS_EMAIL,
    ISSUES_NEW,
    SITE,
    TEMPLATE,
    WHATS_CHANGED_PAGE,
    email_url,
    repo_blob,
)
from site_menu import (  # noqa: E402
    ABOUT_PAGE,
    SITE_NAME,
    TO_TOP_CSS,
    site_footer,
    site_head,
    site_header,
    to_top,
)

REPO = Path(__file__).resolve().parent.parent
GAP_SEC = 5.0
MAX_CUE_SEC = 7.0
MAX_LINE = 42
MAX_FILE_BYTES = 100 * 1024 * 1024  # GitHub hard limit per file
VALID_CONFIDENCE = ("high", "medium", "low")

TURN_FIELDS = [
    "turn_id", "start_sec", "end_sec", "start_hms", "end_hms", "speaker_name",
    "speaker_role", "confidence", "deepgram_cluster", "text_clean", "text_unedited",
]
MIXED_FIELD = "mixed"  # added when the labels record two-voice turns (meta "mixed_turns" set)
MIXED_MARK = "MIXED:"  # how a label's evidence marks a turn that holds more than one voice
# What the published transcripts print after the speaker's name on such a turn, and the header line
# that explains it. The raw transcripts do not carry it: the build adds it (render_transcript).
MIXED_TAG = "[more than one voice]"
MIXED_LEGEND = (f"{MIXED_TAG} = the turn holds more than one person's words under one label "
                "(mixed = true in turns.csv). Check the video before quoting it, above all a roll call or vote.")
DEFAULT_WITNESS_SPELLING = ("Witness names are spelled as the transcription heard them and have not been checked "
                            "against a witness list or written testimony. Some are likely misspelled; corrections "
                            "are welcome as GitHub issues.")


def turn_fields(meta: dict) -> list[str]:
    return TURN_FIELDS + ([MIXED_FIELD] if "mixed_turns" in meta else [])


SPEAKER_FIELDS = ["speaker_name", "speaker_role", "category", "turns", "talk_seconds", "first_heard_hms"]
MANIFEST_FIELDS = ["matter_file", "matter_title", "attachment_name", "legistar_url",
                   "last_modified_utc", "filename", "bytes"]
# Added only when the meta's "legistar_not_hosted" names a file: the Council posted it, but it shows a
# member of the public's personal contact details, so it is listed and linked, not copied here.
NOT_HOSTED_FIELDS = ["hosted", "note"]

# ---- speaker categories ---------------------------------------------------------
# Derived from the label's role (and name, for unidentified speakers). Documented in README.md.
CATEGORIES = {
    "board-member": ("Board or advisory member", "#a8326e"),  # City board meetings; first, as the meeting's own body
    "council": ("Council Member or Speaker", "#2359a8"),
    "council-staff": ("Council staff", "#5a6b80"),
    "city-official": ("City official", "#1b7a5a"),
    "state-or-other-elected": ("State or other elected", "#7a3e9d"),
    "ai-company": ("AI company", "#b5470f"),
    "witness": ("Other witness", "#8a6d00"),
    "unidentified": ("Unidentified", "#6f6f6f"),
}
# Listed in a hearing README's category table only when a speaker has it, so adding a category for
# City board meetings leaves every Council hearing's README unchanged.
LISTED_WHEN_PRESENT = {"board-member"}
COUNCIL_ROLES = {"Speaker", "Council Member"}
COUNCIL_STAFF_ROLES = {"Committee Counsel", "Sergeant-at-Arms"}
ELECTED_ROLE_PREFIXES = ("NY State Senator", "NY State Assembly Member", "NYC Public Advocate",
                         "UK Member of Parliament")
WITNESS_PREFIX = "Witness — "
# The companies the Council invited to testify as AI companies: four on 2026-10-05, SpaceXAI
# (subpoenaed for 2026-10-05, testified 2026-10-16). Other companies' witnesses are "witness".
AI_COMPANY_ORGS = {"openai", "anthropic", "meta", "google", "company panel", "spacexai"}
CITY_AGENCY_ORGS = {"oti", "nyc cyber command / oti", "dcwp", "nyc emergency management",
                    "nyc equal employment practices commission",
                    # 2026 Committee on Technology backfill (2026-03-02 to 2026-09-09)
                    "hpd", "nypd", "fdny", "nyc public schools", "dohmh", "nyc health + hospitals",
                    "mayor's office to end domestic and gender-based violence (endgbv)",
                    "commission on gender equity (cge)"}
ELECTED_WITNESS_ORGS = {"ny state senate"}
# City board meetings: a seat on the board is written "<BOARD> Chair, <appointing office>",
# "<BOARD> member, <appointing office>" or "<BOARD> advisory member, <office>" (the office may be
# missing when it is not known). A board member appointed from the City Council seat is Council
# staff or a mayoral appointee, not a Council Member, so the seat never makes a speaker "council".
BOARDS = ("RABRC",)  # Report and Advisory Board Review Commission, NYC Charter section 1113
BOARD_SEATS = ("Chair", "member", "advisory member")
BOARD_ROLE = re.compile(rf"^(?:{'|'.join(map(re.escape, BOARDS))}) (?:{'|'.join(BOARD_SEATS)})(?:, .+)?$")
# City staff who present to a board without a seat on it (RABRC: the Mayor's Office of Operations
# staffs the commission).
CITY_STAFF_ROLES = {"Mayor's Office of Operations staff"}


def categorize(name: str, role: str) -> str:
    if role == "Unidentified" or name.startswith("Unidentified"):
        return "unidentified"
    if role in COUNCIL_ROLES:
        return "council"
    if role in COUNCIL_STAFF_ROLES:
        return "council-staff"
    if role.startswith(ELECTED_ROLE_PREFIXES):
        return "state-or-other-elected"
    if BOARD_ROLE.match(role):
        return "board-member"
    if role in CITY_STAFF_ROLES:
        return "city-official"
    if role.startswith(WITNESS_PREFIX):
        org = role[len(WITNESS_PREFIX):].strip().lower()
        if org in AI_COMPANY_ORGS:
            return "ai-company"
        if org in CITY_AGENCY_ORGS:
            return "city-official"
        if org in ELECTED_WITNESS_ORGS:
            return "state-or-other-elected"
        return "witness"
    raise ValueError(f"No category rule for role {role!r} (speaker {name!r}); add one to build_hearing.py")


# ---- small helpers ------------------------------------------------------------------
def log(event: str, **kw) -> None:
    parts = " ".join(f"{k}={v}" for k, v in kw.items())
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} build_hearing {event} {parts}".rstrip(), file=sys.stderr)


def die(msg: str) -> None:
    log("error", msg=json.dumps(msg))
    sys.exit(1)


def hms(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def vtt_ts(sec: float) -> str:
    ms = round(sec * 1000)
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d}.{ms % 1000:03d}"


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


ARCHIVE_PENDING_NOTE = ("The Internet Archive copy is still being processed and may not play yet; "
                        "until it does, watch the Council's video.")
RELEASE_PENDING_NOTE = "The GitHub Release may not exist yet."
OPUS_PENDING_NOTE = "The small Opus audio file has not been published yet."
BOARD_ARCHIVE_PENDING_NOTE = ("The Internet Archive copy is still being processed and may not play yet; "
                              "until it does, watch the source video.")

# ---- which body: a Council hearing (Legistar) or a City board meeting (source page) ------------
COUNCIL_BODY_KIND = "Council"  # body_kind when the meta has none: every hearing built before 2026-12-18
COUNCIL_RECORD_BY = "the New York City Council"


def body_kind(meta: dict) -> str:
    """Short name of the body, for grouping and filtering: "Council", or a board's, e.g. "RABRC"."""
    return meta.get("body_kind") or COUNCIL_BODY_KIND


def is_council(meta: dict) -> bool:
    return body_kind(meta) == COUNCIL_BODY_KIND


def body(meta: dict) -> dict:
    """The meeting's row in the body registry (bodies.json)."""
    try:
        return bodies.body_of(REPO, meta)
    except bodies.RegistryError as e:
        die(str(e))
        raise


def noun(meta: dict | None) -> str:
    """What the meeting's body calls its meetings, from bodies.json meeting_noun: "hearing" or "meeting".
    No meta (a bare slug in a test) means a Council hearing."""
    return body(meta)["meeting_noun"] if meta is not None else "hearing"


def meeting_dir(meeting: str | dict) -> Path:
    """A meeting's folder, `<body slug>/<meeting folder>/` (scripts/bodies.py), from its slug or its meta.
    A slug that is not built yet is placed by its scripts/meta/<slug>.json."""
    try:
        if isinstance(meeting, dict):
            return bodies.meeting_dir(REPO, meeting)
        return bodies.find_or_plan(REPO, meeting)
    except bodies.RegistryError as e:
        die(str(e))
        raise


def meeting_rel(meeting: str | dict) -> str:
    """A meeting's folder relative to the site root, with a trailing slash (an href from index.html)."""
    return meeting_dir(meeting).relative_to(REPO).as_posix() + "/"


def meeting_page(slug: str) -> str:
    """Where a meeting's speakers and downloads are, as an href from the site root."""
    return bodies.meeting_page(REPO, slug)


def board_page(meta: dict) -> tuple[str, str]:
    """(href from the site root, link text) of the meeting's body's own page (scripts/build_bodies.py),
    linked from each of its meetings."""
    b = body(meta)
    return f"{b['slug']}/index.html", b["all_link"]


def board_page_md(meta: dict) -> str:
    """The README line linking a meeting to its body's page on the site, for a body whose registry row
    has readme_link (READMEs are written by full builds only, so a new line waits for a rebuild)."""
    text = body(meta).get("readme_link")
    if not text:
        return ""
    url = SITE + board_page(meta)[0].removesuffix("index.html")
    return f"- {text}: [{url.removeprefix('https://')}]({url})\n"


def public_record_by(meta: dict) -> str:
    """Whose public records the video, audio and documents are: the Council, which produced them, or
    for a board meeting the City office that posted them (meta public_record_by)."""
    return meta.get("public_record_by") or COUNCIL_RECORD_BY


def record_verb(meta: dict) -> str:
    """The Council produces its own hearing video and documents. A board meeting's records were posted
    by a City office, which did not write all of them: testimony is its authors'."""
    return "produced" if is_council(meta) else "posted"


TESTIMONY_AUTHORS = "the testimony was written by the agencies and organizations named on it"


def host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc


def video_source_url(meta: dict) -> str:
    """The body's own copy of the video: the Council's (video.council_source_url) or, for a board
    meeting, wherever the City posted it (video.source_url). Empty when there is none."""
    v = meta["video"]
    return v.get("council_source_url") or v.get("source_url") or ""


def public_records_line(meta: dict, documents: list[dict] | None = None) -> str:
    """hearing.json's license.public_records. A board meeting whose documents include testimony credits
    its authors."""
    if meta.get("legistar"):
        return "Video, audio and Legistar documents are public records produced by the New York City Council."
    testimony = any(d["kind"] == "testimony" for d in documents or [])
    return (f"Video, audio and documents are public records {record_verb(meta)} by {public_record_by(meta)}"
            + (f"; {TESTIMONY_AUTHORS}." if testimony else "."))


def check_meta(meta: dict) -> None:
    """Fail before writing anything when the meta names neither a Legistar event nor a source page,
    names a board without the page it came from, calls itself a Council hearing without a Legistar
    event, or has a malformed role_fixes or header_fixes list."""
    leg = meta.get("legistar")
    if leg is not None and not (isinstance(leg, dict) and leg.get("event_id") and leg.get("url")):
        die("meta legistar must have event_id and url")
    src = meta.get("source")
    if src is not None and not (isinstance(src, str) and src.startswith("https://")):
        die(f"meta source must be an https URL, got {src!r}")
    if not leg and not src:
        die("meta needs legistar (a Council hearing) or source (a City board meeting's page)")
    if not is_council(meta) and not src:
        die(f"meta body_kind is {body_kind(meta)!r}: a board meeting needs source")
    if is_council(meta) and not leg:
        # The README would say names were "checked against Legistar" for a hearing with no event.
        die("a Council hearing's meta needs legistar; a City board meeting needs body_kind and source")
    if not leg and (meta.get("oversight_topic") or meta.get("legistar_not_hosted")):
        die("meta oversight_topic and legistar_not_hosted need a legistar event")
    fixes = meta.get("role_fixes", [])
    keys = ("name", "role", "fixed_role", "why")
    if not isinstance(fixes, list) or not all(
            isinstance(f, dict) and set(f) == set(keys) and all(isinstance(f[k], str) and f[k].strip() for k in keys)
            for f in fixes):
        die(f"meta role_fixes must be a list of {{{', '.join(keys)}}} with every value filled in")
    for f in fixes:
        try:
            categorize(f["name"], f["fixed_role"])  # a fixed role must still map to a category
        except ValueError as e:
            die(f"meta role_fixes: {e}")
    hfix = meta.get("header_fixes", [])
    hkeys = ("old", "new", "why")
    if not isinstance(hfix, list) or not all(
            isinstance(f, dict) and set(hkeys) <= set(f) <= {*hkeys, "only"}
            and all(isinstance(f[k], str) and f[k].strip() for k in hkeys)
            and f.get("only", TRANSCRIPT_FILES[0]) in TRANSCRIPT_FILES
            for f in hfix):
        die(f"meta header_fixes must be a list of {{{', '.join(hkeys)}}} with every value filled in, plus "
            f"optionally only: one of {', '.join(TRANSCRIPT_FILES)}")


def opus_published(meta: dict) -> bool:
    """True when the hearing's Opus file is in the repository. A hearing can be built before its
    audio is published (PIPELINE.md stage 9); the pages then say so instead of linking it."""
    return (meeting_dir(meta) / meta["media"]["audio_opus"]["path"]).is_file()


def archive_note(meta: dict) -> str:
    """Caveat shown until meta video.archive_playable is set true."""
    if meta["video"].get("archive_playable"):
        return ""
    return ARCHIVE_PENDING_NOTE if is_council(meta) else BOARD_ARCHIVE_PENDING_NOTE


def release_note(meta: dict) -> str:
    """Caveat shown until meta media.audio_mp3.release_published is set true."""
    return "" if meta["media"]["audio_mp3"].get("release_published") else RELEASE_PENDING_NOTE


def archive_md(meta: dict) -> str:
    """README line for the Internet Archive copy; says so when there is none yet."""
    url = meta["video"].get("internet_archive_url")
    if not url:
        return "- Watch: the Internet Archive copy has not been uploaded yet."
    note = archive_note(meta)
    if note:  # not playable yet: link the copy, but do not offer it as the way to watch
        return f"- Internet Archive copy: [archive.org]({url}) ({note})"
    return f"- Watch: [Internet Archive]({url})"


PANEL_KEYS = {"panel_id", "title", "start_hms", "end_hms", "turn_ids", "members"}


def check_panels(panels: list[dict], n_turns: int) -> None:
    """panels.json: [{panel_id,title,start_hms,end_hms,turn_ids,members:[{name,role,org}]}].
    Every turn id must exist, belong to one panel only, and panels must be in time order."""
    seen: set[int] = set()
    ids = []
    for p in panels:
        missing = PANEL_KEYS - set(p)
        if missing:
            die(f"panel {p.get('panel_id')!r}: missing {sorted(missing)}")
        ids.append(p["panel_id"])
        for t in p["turn_ids"]:
            if not (isinstance(t, int) and 0 <= t < n_turns):
                die(f"panel {p['panel_id']}: turn id {t!r} out of range 0..{n_turns - 1}")
            if t in seen:
                die(f"panel {p['panel_id']}: turn {t} is already in another panel")
            seen.add(t)
        for m in p["members"]:
            if set(m) != {"name", "role", "org"}:
                die(f"panel {p['panel_id']}: member keys must be name, role, org; got {sorted(m)}")
    if len(set(ids)) != len(ids):
        die("panels.json: duplicate panel_id")
    starts = [p["start_hms"] for p in panels]
    if starts != sorted(starts):
        die("panels.json: panels are not in time order")


def clock_12h(hhmm: str) -> str:
    """'11:00' -> '11:00 AM', '14:30' -> '2:30 PM'."""
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


clock = names.clock  # '14:00' -> '2:00 pm', the pages' style
meeting_name = names.meeting_name_of  # how the pages name a meeting (scripts/names.py)


def time_place(meta: dict) -> str:
    """'1:00 pm to 2:00 pm, an online video call': the start, the scheduled end when the meta has one
    (end_time_local, from the City's page), and the place."""
    return names.when("", meta["start_time_local"], meta.get("end_time_local", ""), meta["location"])


def readme_heading(meta: dict) -> str:
    """A meeting README's title: "<body>: <Legistar title>" for a Council hearing, "<body>, <name>" for
    another body (the name starts with the date)."""
    if is_council(meta):
        return f"{meta['body']}: {meta['title']}"
    return f"{meta['body']}, {meeting_name(meta)}"


def context_md(meta: dict) -> str:
    """Optional README section: why the hearing happened (meta.context) and who attended."""
    parts = []
    ctx = meta.get("context")
    if ctx:
        parts.append(f"{ctx['text']} (Source: {ctx['source']}.)")
    present = meta.get("council_members_present")
    if present:
        names = "; ".join(f"{p['name']} ({p['role']})" for p in present)
        parts.append(f"Council Members heard on the recording: {names}. "
                     f"{meta.get('council_members_present_source', '')}".rstrip())
    return ("## Context\n\n" + "\n\n".join(parts) + "\n\n") if parts else ""


def human_dur(sec: float) -> str:
    if sec < 60:  # never show nonzero talk as "0m"
        return f"{round(sec)}s"
    m = round(sec / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    write_text(path, buf.getvalue())


def read_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---- turns ----------------------------------------------------------------------------
def merge_turns(segments: list[dict]) -> list[dict]:
    turns: list[dict] = []
    for seg in segments:
        if turns and turns[-1]["cluster"] == seg["speaker"] and seg["start"] - turns[-1]["end"] < GAP_SEC:
            turns[-1]["end"] = max(turns[-1]["end"], seg["end"])
            turns[-1]["segments"].append(seg)
        else:
            turns.append({"cluster": seg["speaker"], "start": seg["start"], "end": seg["end"], "segments": [seg]})
    return turns


TURN_LINE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\] ")
TURN_LINE_ANY = re.compile(r"^\[\d{2}:\d{2}:\d{2}\] ", re.MULTILINE)  # the first turn, wherever it starts
# A board meeting transcript's naming line, as the RABRC import wrote it (2026-12-17).
BOARD_NAMES_LINE = re.compile(r"^Speaker names assigned by AI assistants from [^\n]*?; not reviewed by staff\.", re.MULTILINE)


def parse_transcript(path: Path) -> list[tuple[str, str]]:
    """Return [(hms, 'Name[ [?]]: text'), ...] for each turn block, skipping the header."""
    try:
        return parse_transcript_text(path.read_text(encoding="utf-8"))
    except ValueError as e:
        die(f"{path}: {e}")


def parse_transcript_text(text: str) -> list[tuple[str, str]]:
    """Turn blocks are separated by a line that is empty or whitespace only; a block is a turn
    when it starts with `[HH:MM:SS] `. Lines inside a block are joined with one space.

    Blocks before the first turn are a free-text header. After the first turn, every block must
    be a turn: a block without a timestamp (for example text cut off from its turn by a stray
    blank line) raises ValueError instead of being dropped. validate_clean.py uses this same
    function, so it sees exactly the turns the build sees."""
    blocks = re.split(r"\n\s*\n", text)
    out = []
    for b in blocks:
        b = b.strip("\n")
        m = TURN_LINE.match(b)
        if m:
            out.append((m.group(1), " ".join(line.strip() for line in b[m.end():].splitlines())))
        elif out and b.strip():
            raise ValueError(f"text after turn {len(out) - 1} ([{out[-1][0]}]) is not a turn: "
                             f"{b.strip()[:60]!r}. A blank line inside a turn splits it; remove it.")
    return out


def display_name(name: str, role: str, confidence: str, mixed: bool = False) -> str:
    """The speaker string the transcripts print before the colon. `mixed` adds MIXED_TAG, which only the
    published transcripts carry."""
    if role == "Speaker":
        d = f"Speaker {name}"
    elif role == "Council Member":
        d = f"CM {name}"
    elif role.startswith(WITNESS_PREFIX):
        d = f"{name} ({role[len(WITNESS_PREFIX):]})"
    elif role != name:
        d = f"{name} ({role})"
    else:
        d = name
    return d + (" [?]" if confidence == "low" else "") + (f" {MIXED_TAG}" if mixed else "")


def split_turn_text(rest: str, label: dict, which: str, i: int, role: str | None = None, mixed: bool = False) -> str:
    """The turn's words after its `Name (role): ` prefix. The prefix is the label's as written, or, for a
    rebuild from the published transcripts, the published one: the fixed role (meta role_fixes) and the
    MIXED_TAG."""
    roles = dict.fromkeys([label["role"], role or label["role"]])
    prefixes = sorted({display_name(label["name"], r, label["confidence"], m) + ": "
                       for r in roles for m in dict.fromkeys([False, mixed])}, key=len, reverse=True)
    for prefix in prefixes:
        if rest.startswith(prefix):
            return rest[len(prefix):]
    die(f"{which} turn {i}: expected speaker {prefixes[-1][:-2]!r}, got {rest[:60]!r}")


def role_fixes(meta: dict) -> dict[tuple[str, str], str]:
    """meta role_fixes as {(name, role as labeled): fixed role}."""
    return {(f["name"], f["role"]): f["fixed_role"] for f in meta.get("role_fixes", [])}


def build_turns(dg: dict, labels: list[dict], t_unedited: Path, t_clean: Path,
                fixes: dict[tuple[str, str], str] | None = None) -> list[dict]:
    """One dict per turn. `fixes` (meta role_fixes) replaces a speaker's role everywhere it is published;
    each fix must match at least one label."""
    fixes = fixes or {}
    raw = merge_turns(dg["segments"])
    if len(raw) != len(labels):
        die(f"turn count {len(raw)} != label count {len(labels)}")
    unedited, clean = parse_transcript(t_unedited), parse_transcript(t_clean)
    for which, parsed in (("unedited", unedited), ("clean", clean)):
        if len(parsed) != len(raw):
            die(f"{which} transcript has {len(parsed)} turns, expected {len(raw)}")
    turns, used = [], set()
    for i, (t, lab) in enumerate(zip(raw, labels)):
        if lab["i"] != i:
            die(f"label index {lab['i']} at position {i}")
        if lab["confidence"] not in VALID_CONFIDENCE:
            die(f"turn {i}: bad confidence {lab['confidence']!r}")
        for which, parsed in (("unedited", unedited), ("clean", clean)):
            if parsed[i][0] != hms(t["start"]):
                die(f"{which} turn {i}: prefix {parsed[i][0]} != computed {hms(t['start'])}")
        key = (lab["name"], lab["role"])
        role = fixes.get(key, lab["role"])
        if key in fixes:
            used.add(key)
        mixed = MIXED_MARK in lab.get("evidence", "")
        turns.append({
            "turn_id": i,
            "start_sec": round(t["start"], 3),
            "end_sec": round(t["end"], 3),
            "start_hms": hms(t["start"]),
            "end_hms": hms(t["end"]),
            "speaker_name": lab["name"],
            "speaker_role": role,
            "confidence": lab["confidence"],
            "deepgram_cluster": t["cluster"],
            "text_clean": split_turn_text(clean[i][1], lab, "clean", i, role, mixed),
            "text_unedited": split_turn_text(unedited[i][1], lab, "unedited", i, role, mixed),
            MIXED_FIELD: mixed,
            "_raw_role": lab["role"],
            "_segments": t["segments"],
        })
    unused = sorted(set(fixes) - used)
    if unused:
        die("meta role_fixes match no speaker label: " + "; ".join(f"{n} ({r})" for n, r in unused))
    return turns


TRANSCRIPT_FILES = ("transcript.txt", "transcript-clean.txt")


def fix_header(head: str, meta: dict, name: str = "") -> str:
    """meta header_fixes ({old, new, why}, optional only): replace text in a transcript's header lines
    (never a turn), for example to add the AI disclosure to a header written before the wording was
    settled. `only` limits a fix to one file (`name`, transcript.txt or transcript-clean.txt), for a line
    that only one header has. Each fix must match the header exactly once, unless the header already
    carries its new text (a rebuild from the published transcript)."""
    for f in meta.get("header_fixes", []):
        if f.get("only") and f["only"] != name:
            continue
        if f["new"] in head:
            continue
        if head.count(f["old"]) != 1:
            die(f"meta header_fixes: {f['old']!r} appears {head.count(f['old'])} times in the transcript header, "
                "expected once")
        head = head.replace(f["old"], f["new"])
    return head


def render_transcript(text: str, turns: list[dict], meta: dict, name: str = "") -> str:
    """The published copy of a raw transcript: each turn's prefix is rewritten from its turn (fixed role,
    MIXED_TAG when the meta counts mixed turns), and the header gains MIXED_LEGEND when a turn is mixed.
    A board meeting's header names this meeting's own naming sources; meta header_fixes edit the header
    (`name` is the published file's name, for a fix limited to one file).
    Spacing is kept; running it on its own output changes nothing."""
    marks = MIXED_FIELD in turn_fields(meta)
    blocks = re.split(r"(\n\s*\n)", text)
    k = 0
    for b, block in enumerate(blocks):
        m = TURN_LINE.match(block)
        if not m:
            continue
        t = turns[k]
        k += 1
        rest = block[m.end():]
        lab = {"name": t["speaker_name"], "role": t["speaker_role"], "confidence": t["confidence"]}
        # The words, whichever prefix (raw label or published) the block carries.
        body = split_turn_text(rest, {**lab, "role": t["_raw_role"]}, "published", t["turn_id"],
                               t["speaker_role"], bool(marks and t[MIXED_FIELD]))
        blocks[b] = block[:m.end()] + display_name(**lab, mixed=bool(marks and t[MIXED_FIELD])) + ": " + body
    out = "".join(blocks)
    first = TURN_LINE_ANY.search(out)
    head, rest = (out[:first.start()], out[first.start():]) if first else (out, "")
    head = fix_header(head, meta, name)
    if not is_council(meta) and meta.get("naming_sources"):
        head = BOARD_NAMES_LINE.sub(lambda _: f"Speaker names assigned by AI assistants from {meta['naming_sources']}; "
                                              "not reviewed by staff.", head, count=1)
    if marks and any(t[MIXED_FIELD] for t in turns) and MIXED_LEGEND not in head:
        top = head.rstrip("\n")
        head = top + "\n" + MIXED_LEGEND + head[len(top):]
    return head + rest


def public_turn(t: dict, fields: list[str] = TURN_FIELDS) -> dict:
    return {k: t[k] for k in fields}


# ---- words + captions ----------------------------------------------------------------
def build_words(turns: list[dict]) -> list[dict]:
    return [{"turn_id": t["turn_id"], "word": w["w"], "start": w["s"], "end": w["e"]}
            for t in turns for seg in t["_segments"] for w in seg.get("words", [])]


def two_lines(text: str) -> str:
    if len(text) <= MAX_LINE:
        return text
    mid = len(text) // 2
    spaces = [m.start() for m in re.finditer(" ", text)]
    if not spaces:
        return text
    cut = min(spaces, key=lambda p: abs(p - mid))
    return text[:cut] + "\n" + text[cut + 1:]


def build_cues(turns: list[dict]) -> list[dict]:
    cues: list[dict] = []
    for t in turns:
        voice = display_name(t["speaker_name"], t["speaker_role"], t["confidence"])
        for seg in t["_segments"]:
            words = seg.get("words") or []
            if not words:
                if seg["text"].strip():
                    cues.append({"start": seg["start"], "end": seg["end"], "voice": voice, "text": seg["text"].strip()})
                continue
            chunk: list[dict] = []
            for w in words:
                candidate = " ".join(x["w"] for x in chunk + [w])
                if chunk and (w["e"] - chunk[0]["s"] > MAX_CUE_SEC or len(candidate) > 2 * MAX_LINE):
                    cues.append({"start": chunk[0]["s"], "end": chunk[-1]["e"], "voice": voice,
                                 "text": " ".join(x["w"] for x in chunk)})
                    chunk = []
                chunk.append(w)
            cues.append({"start": chunk[0]["s"], "end": chunk[-1]["e"], "voice": voice,
                         "text": " ".join(x["w"] for x in chunk)})
    cues.sort(key=lambda c: c["start"])
    for a, b in itertools.pairwise(cues):  # no overlaps: a cue ends no later than the next begins
        a["end"] = min(a["end"], b["start"])
    for c in cues:
        if c["end"] <= c["start"]:
            c["end"] = c["start"] + 0.01
    return cues


def vtt_names_line(meta: dict) -> str:
    """Who assigned the speaker names, for the captions' NOTE. A board meeting's names were assigned by
    AI assistants and no one at BetaNYC has reviewed them, so its captions say so."""
    if is_council(meta):
        return "Speaker names assigned by BetaNYC"
    return "Speaker names assigned by AI assistants, not reviewed by BetaNYC staff"


def render_vtt(cues: list[dict], meta: dict) -> str:
    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = ["WEBVTT", "",
           "NOTE",
           f"{meta['body']}: {meta['title']}, {meta['date']}.",
           "Machine transcript (Deepgram Nova-3), unedited words with their real timings.",
           f"{vtt_names_line(meta)}; [?] = low confidence. Not an official record.",
           "Transcript data CC BY 4.0, BetaNYC. https://github.com/BetaNYC/hearings-transcripts", ""]
    for n, c in enumerate(cues, 1):
        out += [str(n), f"{vtt_ts(c['start'])} --> {vtt_ts(c['end'])}",
                f"<v {esc(c['voice'])}>{esc(two_lines(c['text']))}", ""]
    return "\n".join(out)


# ---- speakers -------------------------------------------------------------------------
def build_speakers(turns: list[dict]) -> list[dict]:
    agg: dict[tuple[str, str], dict] = {}
    for t in turns:
        key = (t["speaker_name"], t["speaker_role"])
        a = agg.setdefault(key, {"speaker_name": key[0], "speaker_role": key[1],
                                 "category": categorize(*key), "turns": 0, "talk_seconds": 0.0,
                                 "first_heard_hms": t["start_hms"]})
        a["turns"] += 1
        a["talk_seconds"] += t["end_sec"] - t["start_sec"]
    rows = sorted(agg.values(), key=lambda r: -r["talk_seconds"])
    for r in rows:
        r["talk_seconds"] = round(r["talk_seconds"], 2)
    return rows


# ---- legistar ---------------------------------------------------------------------------
README_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|\s*([^|]*?)\s*\|\s*`([^`]+)`")


def fetched_rows(folder: Path) -> list[tuple[str, str, str, str, str, int]]:
    """(matter, attachment, last_modified_utc, url, filename, bytes) from a scripts/fetch_legistar.py
    download folder's manifest.csv."""
    with open(folder / "manifest.csv", encoding="utf-8", newline="") as f:
        return [(r["matter_file"], r["attachment_name"], r["last_modified_utc"], r["legistar_url"],
                 r["filename"], int(r["bytes"])) for r in csv.DictReader(f)]


def build_legistar(meta: dict, out: Path, pre_readme: Path | None, pre_dir: Path,
                   post_json: Path | None, post_dir: Path | None) -> list[dict]:
    """Rebuild legistar/ from the pre-hearing download and, if given, the post-hearing one.

    Each download is either a scripts/fetch_legistar.py folder (its manifest.csv is read) or the
    2026-10-05 hand-made format (a README attachment table for the pre-hearing download, a JSON list
    of [matter, attachment, last_modified_utc, url, filename, bytes] for the post-hearing one)."""
    if not meta.get("legistar"):
        die("--legistar-* options need a legistar event in the meta")
    titles = {b["file"]: b["name"] for b in meta.get("bills", [])}
    topic = meta.get("oversight_topic") or {}
    if topic:
        titles[topic["file"]] = topic["name"]
    titles["Meeting"] = f"Meeting agenda, Legistar event {meta['legistar']['event_id']}"
    rows: dict[tuple[str, str], dict] = {}
    if pre_readme:
        for line in pre_readme.read_text(encoding="utf-8").splitlines():
            m = README_ROW.match(line)
            if not m:
                continue
            matter, name, url, mod, fname = m.groups()
            rows[(matter, name)] = {"matter_file": matter, "attachment_name": name, "legistar_url": url,
                                    "last_modified_utc": mod, "filename": fname, "_src": pre_dir / fname}
    else:
        for matter, name, mod, url, fname, nbytes in fetched_rows(pre_dir):
            src = pre_dir / fname
            if src.stat().st_size != nbytes:
                die(f"pre-hearing {fname}: {src.stat().st_size} bytes on disk, manifest says {nbytes}")
            rows[(matter, name)] = {"matter_file": matter, "attachment_name": name, "legistar_url": url,
                                    "last_modified_utc": mod, "filename": fname, "_src": src}
    post = read_json(post_json) if post_json else (fetched_rows(post_dir) if post_dir else [])
    for matter, name, mod, url, fname, nbytes in post:
        src = post_dir / fname
        if src.stat().st_size != nbytes:
            die(f"post-hearing {fname}: {src.stat().st_size} bytes on disk, manifest says {nbytes}")
        rows[(matter, name)] = {"matter_file": matter, "attachment_name": name, "legistar_url": url,
                                "last_modified_utc": mod, "filename": fname, "_src": src}
    not_hosted = meta.get("legistar_not_hosted", {})
    unknown = sorted(set(not_hosted) - {r["filename"] for r in rows.values()})
    if unknown:
        die(f"legistar_not_hosted names files not in the download: {', '.join(unknown)}")
    # A filename shared by several matters (or re-saved post-hearing) resolves to the newest copy.
    newest: dict[str, Path] = {}
    for r in rows.values():
        if (post_dir and r["_src"].parent == post_dir) or r["filename"] not in newest:
            newest[r["filename"]] = r["_src"]
    dest = out / "legistar"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for fname, src in sorted(newest.items()):
        if not src.is_file():
            die(f"legistar source missing: {src}")
        if fname not in not_hosted:
            shutil.copy2(src, dest / fname)
    manifest = []
    for r in sorted(rows.values(), key=lambda r: (r["matter_file"] != topic.get("file"),
                                                   r["matter_file"], r["attachment_name"])):
        if r["matter_file"] not in titles:
            die(f"no title for matter {r['matter_file']!r}")
        fname = r["filename"]
        row = {**{k: r[k] for k in ("matter_file", "attachment_name", "legistar_url",
                                    "last_modified_utc", "filename")},
               "matter_title": titles[r["matter_file"]],
               # Not hosted: the size of the Council's file.
               "bytes": (newest[fname] if fname in not_hosted else dest / fname).stat().st_size}
        if not_hosted:
            row.update(hosted="no" if fname in not_hosted else "yes", note=not_hosted.get(fname, ""))
        manifest.append(row)
    write_csv(dest / "manifest.csv", MANIFEST_FIELDS + (NOT_HOSTED_FIELDS if not_hosted else []), manifest)
    return manifest


# ---- documents/ (City board meetings) --------------------------------------------------------------
# A board meeting has no Legistar event, so its documents are listed by hand in documents/manifest.csv,
# one row per document on the page the City posted the meeting on (meta "source").
DOCUMENT_FIELDS = ["kind", "title", "source_url", "last_modified_utc", "retrieved", "filename", "bytes",
                   "hosted", "note"]
# kind: what the document is, so the pages can say so. "recording" is a video kept at its source.
DOCUMENT_KINDS = ("agenda", "deck", "minutes", "waiver determination", "resolution", "testimony",
                  "recording", "other")
LAST_MODIFIED = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")  # same form as legistar/manifest.csv
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def read_documents(out: Path) -> list[dict]:
    """documents/manifest.csv rows, or [] when the hearing has none."""
    p = out / "documents" / "manifest.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != DOCUMENT_FIELDS:
            raise ValueError(f"{p}: columns must be {','.join(DOCUMENT_FIELDS)}; got {','.join(reader.fieldnames or [])}")
        return list(reader)


def plain_filename(fname: str) -> bool:
    """A file name with no directory part, not hidden, and not the manifest itself."""
    return not ("/" in fname or "\\" in fname or fname.startswith(".") or fname == "manifest.csv")


def document_errors(out: Path, docs: list[dict]) -> list[str]:
    """Every problem with documents/: a bad row, a hosted file that is missing or the wrong size, or a
    file in the folder that the manifest does not list."""
    errors, hosted = [], set()
    for n, d in enumerate(docs, 2):  # line numbers, after the header
        where = f"documents/manifest.csv line {n}"
        if d["kind"] not in DOCUMENT_KINDS:
            errors.append(f"{where}: kind {d['kind']!r} is not one of {', '.join(DOCUMENT_KINDS)}")
        if not d["title"].strip():
            errors.append(f"{where}: no title")
        if not d["source_url"].startswith("https://"):
            errors.append(f"{where}: source_url must be an https URL")
        if d["last_modified_utc"] and not LAST_MODIFIED.match(d["last_modified_utc"]):
            errors.append(f"{where}: last_modified_utc must be YYYY-MM-DD HH:MM or empty")
        if not DAY.match(d["retrieved"]):
            errors.append(f"{where}: retrieved must be YYYY-MM-DD")
        if d["bytes"] and not d["bytes"].isdigit():
            errors.append(f"{where}: bytes must be a whole number or empty")
        fname = d["filename"]
        if d["hosted"] == "yes" and not fname:
            errors.append(f"{where}: a hosted document needs a plain filename, got {fname!r}")
            continue
        if fname and not plain_filename(fname):  # hosted or not: never a path out of documents/
            errors.append(f"{where}: filename must be a plain file name, got {fname!r}")
            continue
        if d["hosted"] == "yes":
            if fname in hosted:
                errors.append(f"{where}: {fname} is listed twice")
            hosted.add(fname)
            f = out / "documents" / fname
            if not f.is_file():
                errors.append(f"{where}: documents/{fname} is missing")
            elif str(f.stat().st_size) != d["bytes"]:
                errors.append(f"{where}: documents/{fname} is {f.stat().st_size} bytes, manifest says {d['bytes'] or 'nothing'}")
        elif d["hosted"] == "no":
            if not d["note"].strip():
                errors.append(f"{where}: a document that is not hosted needs a note saying why")
            if fname and (out / "documents" / fname).exists():
                errors.append(f"{where}: documents/{fname} is marked hosted = no but is in the folder")
        else:
            errors.append(f"{where}: hosted must be yes or no")
    if (out / "documents").is_dir():
        for f in sorted((out / "documents").iterdir()):
            if f.name != "manifest.csv" and f.name not in hosted and not f.name.startswith("."):
                errors.append(f"documents/{f.name} is not in manifest.csv")
    return errors


def check_documents(out: Path) -> list[dict]:
    """documents/manifest.csv, checked; dies naming the folder and the first ten problems."""
    try:
        docs = read_documents(out)
    except ValueError as e:
        die(str(e))
    errors = document_errors(out, docs)
    if errors:
        where = f"{out.relative_to(REPO).as_posix()}/" if out.is_relative_to(REPO) else f"{out}/"
        die(where + ("; " + where).join(errors[:10]) + (f"; and {len(errors) - 10} more" if len(errors) > 10 else ""))
    return docs


def is_hosted(m: dict) -> bool:
    return m.get("hosted", "yes") != "no"


def check_not_hosted(meta: dict, out: Path, manifest: list[dict]) -> None:
    """When legistar/ is kept as it is, every file the meta says not to host must already be marked
    in manifest.csv and absent from the folder."""
    marked = {m["filename"] for m in manifest if not is_hosted(m)}
    for fname in meta.get("legistar_not_hosted", {}):
        if fname not in marked or (out / "legistar" / fname).exists():
            die(f"legistar/{fname} is in legistar_not_hosted but legistar/ was built without it; "
                "rebuild with --legistar-pre-dir")


def read_manifest(out: Path) -> list[dict]:
    p = out / "legistar" / "manifest.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---- per-hearing READMEs -----------------------------------------------------------------
def where_md(meta: dict) -> str:
    """The README's first lines after the date: the Legistar event, or a board meeting's source page."""
    leg = meta.get("legistar")
    if leg:
        return f"Legistar event\n[{leg['event_id']}]({leg['url']})."
    return f"Meeting page:\n[{host(meta['source'])}]({meta['source']})."


def video_source_md(meta: dict) -> str:
    url = video_source_url(meta)
    if not url:
        return ""
    if meta["video"].get("council_source_url"):
        return f"- Council's own video: [councilnyc.viebit.com]({url})\n"
    return f"- Source video: [{host(url)}]({url})\n"


def recording_of(meta: dict) -> str:
    return "the Council's recording" if is_council(meta) else "the recording"


def video_word(meta: dict) -> str:
    """What to check before quoting: the Council's video, or another body's recording."""
    return "video" if is_council(meta) else "recording"


def bills_md(meta: dict) -> str:
    """The "Bills and topics heard" section: Council hearings only (a board meeting has neither)."""
    topic, bill_list = meta.get("oversight_topic"), meta.get("bills", [])
    if not topic and not bill_list:
        return ""
    bills = "\n".join(f"| {b['file']} | {b['name']} | {b['lead_sponsor']} |" for b in bill_list)
    table = (('| File | Subject | Lead sponsor |' + chr(10) + '|---|---|---|' + chr(10) + bills) if bills
             else 'No bills were on the agenda; this was an oversight hearing only.')
    head = f"Oversight topic: {topic['file']}, {topic['name']}.\n\n" if topic else ""
    return f"## Bills and topics heard\n\n{head}{table}\n\n"


def default_naming_sources(meta: dict) -> str:
    if is_council(meta):
        return 'self-introductions, the chair calling on people, the on-screen name\n  banner (shown only for the Speaker), and voice clusters'
    return "self-introductions, the chair calling on people, and voice clusters"


COUNCIL_NAMING_CHECK = ("Elected officials were checked against Legistar and NYS Open Legislation. "
                        "Other names were not individually verified by a person.")


def naming_check(meta: dict) -> str:
    """How names were checked. Council hearings: elected officials against Legistar and NYS Open
    Legislation. A board meeting says so in its meta ("naming_check"), or that no one checked them."""
    if meta.get("naming_check"):
        return meta["naming_check"]
    return COUNCIL_NAMING_CHECK if is_council(meta) else "Names were not individually verified by a person."


def hearing_json_row(meta: dict) -> str:
    if meta.get("legistar"):
        return "Machine-readable metadata: body, date, Legistar ids, video links, bills heard, counts"
    return "Machine-readable metadata: body, date, source page, video links, counts"


def documents_row(documents: list[dict]) -> str:
    """The README's documents/ row, when the hearing has a documents/manifest.csv."""
    if not documents:
        return ""
    copied = sum(is_hosted(d) for d in documents)
    linked = len(documents) - copied
    more = (f". {linked} more {'is listed in `manifest.csv` and links' if linked == 1 else 'are listed in `manifest.csv` and link'} "
            "to the source instead of being copied here, for the reason in its `note` column") if linked else ""
    return (f"| `documents/` | {copied} document{'' if copied == 1 else 's'} copied from the meeting's source page "
            "plus `manifest.csv`: each document's kind, title, source URL, last-modified time (when known) and "
            f"the day BetaNYC copied it{more} |\n")


BOARD_NAMES_NOTE = ("Speaker names were assigned by AI assistants and have not been reviewed by BetaNYC "
                    "staff.")
COUNCIL_PAGE_NOTE = ("This is a machine transcript, not an official record of the Council. Speaker names were "
                     "assigned by AI assistants working at BetaNYC's direction; elected officials were checked "
                     "against Legistar and NYS Open Legislation, and other names were not checked by a person. "
                     "Check the video before quoting anyone.")
BOARD_PAGE_NOTE = f"This is a machine transcript, not an official record. {BOARD_NAMES_NOTE} Check the recording before quoting anyone."


def page_note(meta: dict) -> str:
    """The meeting page's warning: a search result or a shared link lands on this page, not on the front
    page, so it says what the transcript is and who named the speakers."""
    return COUNCIL_PAGE_NOTE if is_council(meta) else BOARD_PAGE_NOTE


def intro_md(meta: dict) -> str:
    """The README's warning under the links. A board meeting's names were assigned by AI assistants from
    roll calls, name tiles and the meeting's documents, and no one at BetaNYC has reviewed them."""
    if is_council(meta):
        return ("This is a machine transcript with speaker names added by BetaNYC. **It is not an official\n"
                "record.** Check the video before quoting anyone.")
    return ("This is a machine transcript. **Speaker names were assigned by AI assistants and have not\n"
            "been reviewed by BetaNYC staff.** **It is not an official record.** Check the recording before\n"
            "quoting anyone.")


def hearing_readme(meta: dict, stats: dict, speakers: list[dict], manifest: list[dict],
                   documents: list[dict] | None = None) -> str:
    conf = stats["confidence_counts"]
    cats = {}
    for s in speakers:
        cats[s["category"]] = cats.get(s["category"], 0) + 1
    # A board meeting lists only the categories it has: Council-only rows (council, ai-company...) would be noise.
    cat_lines = "\n".join(f"| `{k}` | {CATEGORIES[k][0]} | {cats.get(k, 0)} |" for k in CATEGORIES
                          if cats.get(k) or (is_council(meta) and k not in LISTED_WHEN_PRESENT))
    docs = len({m["filename"] for m in manifest if is_hosted(m)})
    linked = len({m["filename"] for m in manifest if not is_hosted(m)})
    linked_notes = {m["note"] for m in manifest if not is_hosted(m)}
    why = ("because they include a member of the public's personal contact details"
           if all("personal contact details" in n for n in linked_notes) else "for the reason in its `note` column")
    linked_note = (f". {linked} more are listed in `manifest.csv` and link to the Council's site instead of being "
                   f"copied here, {why}" if linked else "")
    notes = [archive_note(meta) if meta["video"].get("internet_archive_url")
             else "The video has not been uploaded to the Internet Archive yet.",
             release_note(meta) if meta["media"]["audio_mp3"].get("release_url")
             else "The full-quality MP3 has not been published as a GitHub Release yet.",
             "" if opus_published(meta) else OPUS_PENDING_NOTE]
    pending = "".join(f"- {n}\n" for n in notes if n)
    legistar_row = (f"| `legistar/` | {docs} documents from Legistar plus `manifest.csv` with each document's Legistar "
                    f"URL and last-modified time{linked_note} |\n") if meta.get("legistar") else ""
    legistar_row += documents_row(documents or [])
    unid = stats["unidentified_turns"]
    if unid == 0:
        unid_line = "No turn is labeled Unidentified."
    elif is_council(meta):
        unid_line = (f"{unid} turns are labeled Unidentified: short interjections, audience\n"
                     "  remarks, off-mic presiding remarks, and a few witnesses whose names were not audible.")
    else:  # a board meeting
        unid_line = (f"{unid} turn{' is' if unid == 1 else 's are'} labeled Unidentified: remarks whose speaker\n"
                     "  neither the recording nor the meeting's documents show.")
    return f"""# {readme_heading(meta)}

**{long_date(meta['date'])}**, {time_place(meta)}. {where_md(meta)} Video length {meta['video']['duration_hms']}.

{archive_md(meta)}
{video_source_md(meta)}{board_page_md(meta)}
{intro_md(meta)}
{(chr(10) + meta['disclosure'] + chr(10)) if meta.get('disclosure') else ''}
## Files

| File | What it is |
|---|---|
| `hearing.json` | {hearing_json_row(meta)} |
| `transcript/transcript.txt` | Unedited transcript, one turn per paragraph: `[HH:MM:SS] Name: text` |
| `transcript/transcript-clean.txt` | Clean verbatim, an AI-assisted edit: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. |
| `transcript/turns.csv`, `turns.json` | One row per speaker turn: `{', '.join(turn_fields(meta))}`{mixed_field_note(meta)} |
| `transcript/words.json` | Every word with its start and end time in seconds and its `turn_id` (unedited words) |
| `transcript/captions.vtt` | WebVTT captions, speaker in a `<v>` tag, cues of 7 seconds or less |
| `speakers.csv` | One row per speaker: `{', '.join(SPEAKER_FIELDS)}` |
{legistar_row}| `media/` | {'16 kbps Opus audio, and pointers' if opus_published(meta) else 'Pointers'} to the video and the full-quality MP3{'' if opus_published(meta) else ' (the 16 kbps Opus audio is not published yet)'} |
{panels_file_rows(meta['slug'])}{lexicon_file_row(meta['slug'], meta)}
Times are seconds from the start of {recording_of(meta)} (00:00:00 is the first frame,
not {clock(meta['start_time_local'])}).

{bills_md(meta)}{context_md(meta)}## Counts

- Turns: {stats['turns']}; speakers (name and role pairs): {stats['speakers']}; words (unedited Deepgram transcript): {stats['words']}
- Speaker-name confidence by turn: high {conf['high']}, medium {conf['medium']}, low {conf['low']}
- Turns with no identified speaker (category `unidentified`): {stats['unidentified_turns']}

Speaker categories (derived from the role, see the repository README for the rule):

| Category | Meaning | Speakers |
|---|---|---|
{cat_lines}

{panels_readme_section(meta['slug'])}{wordclouds_readme_section(meta['slug'])}## Known gaps

- Speaker names were assigned after transcription. A low-confidence name shows `[?]` in the
  transcripts and `low` in `turns.csv`. Some turns contain two voices (for example a question
  and the start of an answer) because the diarization did not split them.
- {unid_line}
- Speaker names come from {meta.get('naming_sources') or default_naming_sources(meta)}. Names were assigned by AI assistants working from these sources, at BetaNYC's direction. {naming_check(meta)}
- {meta.get('witness_spelling') or DEFAULT_WITNESS_SPELLING}
- The clean verbatim copy edit was AI-assisted: fillers, stutters and false starts removed; punctuation, spelling and number formatting fixed; and words the transcription clearly misheard, including names, corrected. Speaker labels and timestamps are unchanged. The build checks that every turn's
  timestamp and speaker label match the unedited transcript, which is kept alongside in every
  export.
- Talk time is approximate because {mixed_turns_phrase(meta)}. It runs from each turn's start to its end, so it
  includes short pauses (under 5 seconds) inside a turn.{(' They are marked `mixed` in `turns.csv` and `' + MIXED_TAG + '` after the name in the transcripts; check the video before quoting one of them.') if 'mixed_turns' in meta else ''}
{''.join('- ' + g + chr(10) for g in meta.get('known_gaps', []))}{pending}"""


def media_readme(meta: dict) -> str:
    mp3 = meta["media"]["audio_mp3"]
    opus = meta["media"]["audio_opus"]
    if meta["video"].get("council_source_url"):
        video_row = f"| Video (Council source) | {meta['video']['council_source_url']} |\n"
    else:
        video_row = f"| Video (source) | {video_source_url(meta)} |\n" if video_source_url(meta) else ""
    return f"""# Media: {meta['title'] + ' (' + meta['date'] + ')' if is_council(meta) else meeting_name(meta)}

The video and audio are a public record {record_verb(meta)} by {public_record_by(meta)}. BetaNYC's
license does not cover them.

| What | Where |
|---|---|
| Video (Internet Archive copy) | {(meta['video']['internet_archive_url'] + ' ' + archive_note(meta)) if meta['video']['internet_archive_url'] else 'Not uploaded yet.'} |
{video_row}| Audio, small | {('`' + Path(opus['path']).name + '` in this folder. ' + opus['format']) if opus_published(meta) else opus['format'] + ': not published yet.'} |
| Audio, full quality | GitHub Release `{mp3['release_tag']}`, asset `{mp3['asset_name']}` ({human_bytes(mp3['bytes'])}, {mp3['format']}): {(mp3['release_url'] + ' ' + release_note(meta)) if mp3['release_url'] else 'not published yet.'} |

The MP3 is the file that was transcribed. MP3s are never committed: git holds only the small
Opus copy, and the full-quality MP3 goes to a GitHub Release (GitHub also refuses files over 100 MB). The Opus file was encoded from the same audio and plays the same timeline, so
transcript timestamps line up with both.
"""


# ---- index.html -----------------------------------------------------------------------------
def esc(s) -> str:
    return html.escape(str(s), quote=True)


def chart_svg(speakers: list[dict], slug: str, top: int = 25) -> str:
    rows = speakers[:top]
    label_w, bar_w, value_w, row_h, top_pad = 400, 300, 80, 26, 8
    width = label_w + bar_w + value_w
    height = top_pad * 2 + row_h * len(rows)
    mx = max(r["talk_seconds"] for r in rows) or 1
    desc = "; ".join(f"{r['speaker_name']} ({CATEGORIES[r['category']][0]}): {human_dur(r['talk_seconds'])}"
                     for r in rows)
    parts = [(f'<svg class="chart" viewBox="0 0 {width} {height}" width="100%" role="img" '
              f'aria-labelledby="chart-title-{slug} chart-desc-{slug}" xmlns="http://www.w3.org/2000/svg">'),
             f'<title id="chart-title-{slug}">{top_phrase(speakers)} by talk time</title>',
             f'<desc id="chart-desc-{slug}">Horizontal bar chart, longest first. {esc(desc)}.</desc>']
    for n, r in enumerate(rows):
        y = top_pad + n * row_h
        w = max(2, bar_w * r["talk_seconds"] / mx)
        color = CATEGORIES[r["category"]][1]
        role = r["speaker_role"].replace(WITNESS_PREFIX, "")
        label = r["speaker_name"] if len(r["speaker_name"]) <= 34 else r["speaker_name"][:33] + "…"
        parts.append(
            f'<g><title>{esc(r["speaker_name"])}, {esc(r["speaker_role"])}: {human_dur(r["talk_seconds"])} '
            f'in {r["turns"]} turn{"" if r["turns"] == 1 else "s"}</title>'
            f'<text x="{label_w - 8}" y="{y + 17}" text-anchor="end" class="lbl">{esc(label)}'
            f'<tspan class="role"> · {esc(role if len(role) <= 30 else role[:29] + "…")}</tspan></text>'
            f'<rect x="{label_w}" y="{y + 4}" width="{w:.1f}" height="{row_h - 8}" fill="{color}"/>'
            f'<text x="{label_w + w + 6:.1f}" y="{y + 17}" class="val">{human_dur(r["talk_seconds"])}</text></g>')
    parts.append("</svg>")
    return "".join(parts)


WC_START, WC_END = "<!-- wordclouds:start -->", "<!-- wordclouds:end -->"


def wordclouds_card_section(slug: str) -> str:
    """Landing-page link to the word cloud gallery, if build_wordclouds.py has made one."""
    if not (meeting_dir(slug) / "wordclouds" / "index.html").is_file():
        return ""
    return (f'<h3>What each group talked about</h3>\n  <p>For each group of speakers, and for some '
            f'individual speakers, the phrases they used far more than everyone else at the hearing. '
            f'<a href="wordclouds/index.html">See what each group talked about</a>.</p>')


def qa_card_section(slug: str) -> str:
    """Landing-page link to the City Q&A page, if build_qa.py has made one."""
    if not (meeting_dir(slug) / "city-qa.html").is_file():
        return ""
    return (f'<h3>What the City said</h3>\n  <p>Every question Council Members asked the City\'s panel, '
            f'and the administration\'s answers, from the transcript. '
            f'<a href="city-qa.html">Read the questions and answers</a>.</p>')


def wordclouds_config_md(slug: str) -> str:
    own = REPO / "scripts" / "meta" / f"{slug}-wordclouds.json"
    if own.is_file():
        return f"`scripts/meta/{slug}-wordclouds.json` (which builds on `scripts/meta/wordclouds.json`)"
    return "`scripts/meta/wordclouds.json`"


def wordclouds_readme_section(slug: str) -> str:
    """Hearing README section (between markers), if the word cloud gallery exists."""
    if not (meeting_dir(slug) / "wordclouds" / "index.html").is_file():
        return ""
    return (f"{WC_START}\n## What each group talked about\n\n"
            "[`wordclouds/index.html`](wordclouds/index.html) shows, for each speaker group and for some\n"
            "individual speakers, the phrases they used far more than everyone else at the hearing, as a\n"
            "word cloud, a bar chart and a table. Each `wordclouds/<group>.csv` (and\n"
            "`wordclouds/people/<person>.csv`) lists every phrase that passed: `phrase, group_count,\n"
            "others_count, z`. Built by `scripts/build_wordclouds.py`; groups and word lists are in\n"
            f"{wordclouds_config_md(slug)}.\n"
            + ("\n[`city-qa.html`](city-qa.html) lists every question Council Members asked the City's panel,\n"
               "with the administration's answers from the transcript. Built by\n"
               "`scripts/build_qa.py`; question headlines and follow-ups are in\n"
               f"`scripts/meta/{slug}-city-qa.json`.\n"
               if (meeting_dir(slug) / "city-qa.html").is_file() else "")
            + f"{WC_END}\n\n")


PN_START, PN_END = "<!-- panels:start -->", "<!-- panels:end -->"


def panels_file_rows(slug: str) -> str:
    if not (meeting_dir(slug) / "panels.json").is_file():
        return ""
    return ("| `panels.json` | The hearing's parts in order: `[{panel_id, title, start_hms, end_hms, "
            "turn_ids, members:[{name, role, org}]}]`. `turn_ids` are `turn_id`s in `turns.csv`; each turn is "
            "in at most one panel |\n"
            "| `panels.html` | Who spoke, panel by panel: a timeline of every turn and talk time per panel "
            "(built by `scripts/build_panels.py`) |\n")


def lexicon_file_row(slug: str, meta: dict | None = None) -> str:
    """The README's lexicon.txt row, when the hearing has one (with or without panels)."""
    if not (meeting_dir(slug) / "lexicon.txt").is_file():
        return ""
    return f"| `lexicon.txt` | The keyterms sent to Deepgram for this {noun(meta)}, with their sources |\n"


def panels_readme_section(slug: str) -> str:
    if not (meeting_dir(slug) / "panels.html").is_file():
        return ""
    return (f"{PN_START}\n## Who spoke, panel by panel\n\n"
            "[`panels.html`](panels.html) shows every speaker turn on a timeline of the hearing, with the\n"
            "panels as bands, and each panel's talk time by speaker, Council and witnesses side by side.\n"
            "Built by `scripts/build_panels.py` from `panels.json` and `transcript/turns.csv`.\n"
            f"{PN_END}\n\n")


def panels_card_section(slug: str) -> str:
    if not (meeting_dir(slug) / "panels.html").is_file():
        return ""
    return (f'<h3>Who spoke, panel by panel</h3>\n  <p>Every speaker turn on a timeline of the hearing, and '
            f'talk time for each panel. <a href="panels.html">See who spoke, panel by panel</a>.</p>')


def mixed_field_note(meta: dict) -> str:
    if "mixed_turns" not in meta:
        return ""
    return (". `mixed` is `true` when the speaker labels record more than one voice in the turn; the turn "
            "is credited to the person named on it")


def mixed_turns_phrase(meta: dict) -> str:
    n = meta.get("mixed_turns")
    return (f"{n} turns contain two voices" if n else
            "some turns contain two voices (this hearing's labels do not mark or count them)")


def sync_readme_section(slug: str, start: str, end: str, section: str) -> None:
    """Insert or refresh a marked section in an existing hearing README, before Known gaps."""
    path = meeting_dir(slug) / "README.md"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if start in text:
        head, rest = text.split(start, 1)
        new = head + section + rest.split(end, 1)[1].lstrip("\n")
    elif section and "## Known gaps" in text:
        anchor = WC_START if WC_START in text else "## Known gaps"
        new = text.replace(anchor, section + anchor, 1)
    else:
        new = text
    if new != text:
        write_text(path, new)
        log("readme_section_synced", slug=slug, section=start)


def sync_readme_wordclouds(slug: str) -> None:
    """Insert or refresh the word cloud section in an existing hearing README. Idempotent."""
    path = meeting_dir(slug) / "README.md"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    section = wordclouds_readme_section(slug)
    if WC_START in text:
        head, rest = text.split(WC_START, 1)
        new = head + section + rest.split(WC_END, 1)[1].lstrip("\n")
    elif section and "## Known gaps" in text:
        new = text.replace("## Known gaps", section + "## Known gaps", 1)
    else:
        new = text
    if new != text:
        write_text(path, new)
        log("readme_wordclouds_synced", slug=slug)


def file_row(base: Path, rel: str, label: str, fmt: str) -> str:
    size = human_bytes((base / rel).stat().st_size)
    return f'<li><a href="{esc(rel)}" download>{esc(label)}</a> <span class="meta">{esc(fmt)}, {size}</span></li>'


def top_phrase(speakers: list) -> str:
    return f"Top 25 of {len(speakers)} speakers" if len(speakers) > 25 else f"All {len(speakers)} speakers"


def mixed_seconds(hdir: Path) -> dict[tuple[str, str], float] | None:
    """Seconds each (name, role) spent in turns marked mixed, or None if the hearing's turns.csv
    has no mixed column (it records two-voice turns only from 2026-10-16 on)."""
    with open(hdir / "transcript" / "turns.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or MIXED_FIELD not in rows[0]:
        return None
    out: dict[tuple[str, str], float] = {}
    for t in rows:
        if t[MIXED_FIELD] == "true":
            key = (t["speaker_name"], t["speaker_role"])
            out[key] = out.get(key, 0.0) + float(t["end_sec"]) - float(t["start_sec"])
    return out


def top_two_note(hdir: Path, speakers: list[dict]) -> str:
    """Numbers audit D1: when the gap between the two longest talkers is smaller than the time
    either spent in mixed turns (whose other voice is credited to them), the chart cannot rank
    them, so say so. speakers is sorted longest first."""
    mixed = mixed_seconds(hdir)
    if mixed is None or len(speakers) < 2:
        return ""
    a, b = speakers[0], speakers[1]
    gap = a["talk_seconds"] - b["talk_seconds"]
    margin = max(mixed.get((s["speaker_name"], s["speaker_role"]), 0.0) for s in (a, b))
    if gap >= margin:
        return ""
    ma, mb = round(a["talk_seconds"] / 60), round(b["talk_seconds"] / 60)
    about = f"each spoke about {ma} minutes" if ma == mb else f"spoke about {ma} and {mb} minutes"
    return (f'<p class="meta">{esc(a["speaker_name"])} and {esc(b["speaker_name"])} {about}. The gap '
            f'between them is smaller than the time in their turns that hold two voices, so this chart '
            f'does not show which of them spoke longer.</p>')


def hearing_card(slug: str) -> str:
    """The main content of a meeting's own page (<body>/<meeting>/index.html): links are relative to
    the meeting's folder; ROOT_FROM_MEETING leads back to the site root."""
    hdir = meeting_dir(slug)
    meta = read_json(hdir / "hearing.json")
    with open(hdir / "speakers.csv", encoding="utf-8", newline="") as f:
        speakers = [{**r, "talk_seconds": float(r["talk_seconds"]), "turns": int(r["turns"])}
                    for r in csv.DictReader(f)]
    speakers.sort(key=lambda r: -r["talk_seconds"])
    manifest = read_manifest(hdir)
    p = ""  # hrefs are relative to the meeting's own page, in its folder
    root = ROOT_FROM_MEETING
    files = [
        ("transcript/transcript-clean.txt", "Transcript, clean verbatim", "Plain text"),
        ("transcript/transcript.txt", "Transcript, unedited", "Plain text"),
        ("transcript/turns.csv", "Speaker turns", "CSV"),
        ("transcript/turns.json", "Speaker turns", "JSON"),
        ("transcript/words.json", "Word-level timings", "JSON"),
        ("transcript/captions.vtt", "Captions", "WebVTT"),
        ("speakers.csv", "Speakers and talk time", "CSV"),
        ("hearing.json", f"{noun(meta).capitalize()} metadata", "JSON"),
    ]
    if meta.get("legistar"):
        files.append(("legistar/manifest.csv", "Legistar document list", "CSV"))
    documents = check_documents(hdir)  # --index-only reads it too: never trust an unchecked manifest
    if documents:
        files.append(("documents/manifest.csv", "Document list", "CSV"))
    opus = meta["media"]["audio_opus"]
    if opus_published(meta):
        files.append((opus["path"], "Audio, small", opus["format"]))
    file_items = "\n".join(file_row(hdir, rel, label, fmt) for rel, label, fmt in files)
    if not opus_published(meta):
        file_items += f'\n<li>Audio, small (not published yet) <span class="meta">{esc(opus["format"])}</span></li>'
    mp3 = meta["media"]["audio_mp3"]
    if (hdir / "panels.json").is_file():
        file_items += "\n" + file_row(hdir, "panels.json", "Panels and their turns", "JSON")
    mp3_label = (f'<a href="{esc(mp3["release_url"])}">Audio, full quality (GitHub Release)</a>' if mp3["release_url"]
                 else "Audio, full quality (GitHub Release, not published yet)")
    file_items += (f'\n<li>{mp3_label} '
                   f'<span class="meta">{esc(mp3["format"])}, {human_bytes(mp3["bytes"])}{(". " + esc(release_note(meta))) if release_note(meta) and mp3["release_url"] else ""}</span></li>')
    seen, doc_items = set(), []
    for m in manifest:
        if m["filename"] in seen:
            continue
        seen.add(m["filename"])
        ext = Path(m["filename"]).suffix.lstrip(".").upper()
        if not is_hosted(m):
            doc_items.append(f'<li><a href="{esc(m["legistar_url"])}">{esc(m["matter_file"])}: '
                             f'{esc(m["attachment_name"])}</a> <span class="meta">{ext}. On the Council\'s site '
                             f'(not copied here: {esc(m["note"])})</span></li>')
            continue
        doc_items.append(f'<li><a href="{esc(p + "legistar/" + m["filename"])}" download>'
                         f'{esc(m["matter_file"])}: {esc(m["attachment_name"])}</a> '
                         f'<span class="meta">{ext}, {human_bytes(int(m["bytes"]))}</span></li>')
    linked = sum(not is_hosted(m) for m in {m["filename"]: m for m in manifest}.values())
    docs_summary = (f"{len(doc_items)} files" if not linked else
                    f"{len(doc_items) - linked} files, {linked} more on the Council's site")
    legend = "".join(f'<li><span class="sw" style="background:{c}" aria-hidden="true"></span>{esc(n)}</li>'
                     for k, (n, c) in CATEGORIES.items() if any(s["category"] == k for s in speakers[:25]))
    table = "".join(f"<tr><td>{esc(s['speaker_name'])}</td><td>{esc(s['speaker_role'])}</td>"
                    f"<td>{esc(CATEGORIES[s['category']][0])}</td><td>{s['turns']}</td>"
                    f"<td>{human_dur(s['talk_seconds'])}</td></tr>" for s in speakers[:25])
    bill_list = meta.get("bills", [])
    bills = "".join(f"<li>{esc(b['file'])}: {esc(b['name'])} <span class=\"meta\">(lead sponsor "
                    f"{esc(b['lead_sponsor'])})</span></li>" for b in bill_list)
    ia = meta["video"].get("internet_archive_url")
    council = esc(video_source_url(meta))
    # A Council hearing links "the Council's video"; a board meeting links the copy the City posted.
    own_video, own_source = (("the Council\'s video", "Council video source") if meta["video"].get("council_source_url")
                             else ("the City&rsquo;s recording", "The City&rsquo;s recording"))
    if ia and not archive_note(meta):
        watch = (f'<a class="button" href="{esc(ia)}">Watch on the Internet Archive</a>\n    '
                 + (f'<a href="{council}">{own_source}</a> ·' if council else ''))
    elif ia and council:  # uploaded but not playable yet: the source video stays the main way to watch
        watch = (f'<a class="button" href="{council}">Watch {own_video}</a>\n    '
                 f'<a href="{esc(ia)}">Internet Archive copy</a> ·')
    elif council:
        watch = f'<a class="button" href="{council}">Watch {own_video}</a>'
    elif ia:
        watch = f'<a class="button" href="{esc(ia)}">Internet Archive copy</a> ·'
    else:
        watch = ""
    leg = meta.get("legistar")
    where = (f'<a href="{esc(leg["url"])}">Legistar event {leg["event_id"]}</a> ·' if leg
             else f'<a href="{esc(meta["source"])}">Meeting page on {esc(host(meta["source"]))}</a> ·')
    if board_page(meta):
        where += f'\n    <a href="{esc(root + board_page(meta)[0])}">{esc(board_page(meta)[1])}</a> ·'
    topic = meta.get("oversight_topic")
    bills_block = (f"<summary>Bills heard ({len(bill_list)}){' and oversight topic' if topic else ''}</summary>" if bill_list
                   else "<summary>Oversight topic</summary>")
    bills_details = f"""<details>
    {bills_block}
    {('<p>Oversight topic ' + esc(topic['file']) + ': ' + esc(topic['name']) + '.</p>') if topic else ''}
    {('<ul>' + bills + '</ul>') if bills else ''}
  </details>""" if topic or bill_list else ""
    docs_details = f"""<details>
    <summary>Legistar documents ({docs_summary})</summary>
    <ul class="files">{''.join(doc_items)}</ul>
  </details>""" if leg else ""
    if documents:
        docs_details += ("\n  " if docs_details else "") + documents_details(p, documents)
    st = meta["stats"]
    return f"""
<article class="meeting" aria-labelledby="h-{slug}">
  <p class="crumbs"><a href="{root}index.html">Home</a> › <a href="{esc(root + board_page(meta)[0])}">{esc(body(meta)['short_name'])}</a></p>
  <h1 id="h-{slug}">{esc(meeting_name(meta))}</h1>
  <p class="sub">{esc(meta['body'])}</p>
  <p class="facts"><strong>{esc(long_date(meta['date']))}</strong>, {esc(time_place(meta))}.
    Duration {esc(meta['video']['duration_hms'])}. {st['turns']} speaker turns, {st['speakers']} speakers.</p>
  <p class="actions">
    {watch}
    {where}
    <a href="{esc(repo_blob(meeting_rel(slug) + 'README.md'))}">{noun(meta).capitalize()} README</a>
  </p>
  {('<p class="meta">' + esc(archive_note(meta)) + '</p>') if archive_note(meta) and ia else ''}
  <p class="meta">{esc(page_note(meta))}</p>
  {('<p>' + esc(meta['disclosure']) + '</p>') if meta.get('disclosure') else ''}
  <h2 id="downloads">Downloads</h2>
  <ul class="files">
{file_items}
  </ul>
  {docs_details}
  {bills_details}
  {to_top()}
  {more_pages(slug)}
  <h2 id="longest">Who spoke the longest</h2>
  <p>{top_phrase(speakers)} by total talk time. Colors show the speaker category; the role is also written next to each name.</p>
  <ul class="legend" aria-label="Chart legend">{legend}</ul>
  {chart_svg(speakers, slug)}
  {top_two_note(hdir, speakers)}
  <p class="meta">Talk time is approximate because {esc(mixed_turns_phrase(meta))}.</p>
  <details>
    <summary>Chart data as a table</summary>
    <nys-table bordered><table><caption>{top_phrase(speakers)} by talk time</caption>
      <thead><tr><th scope="col">Speaker</th><th scope="col">Role</th><th scope="col">Category</th><th scope="col">Turns</th><th scope="col">Talk time</th></tr></thead>
      <tbody>{table}</tbody></table></nys-table>
  </details>
  {to_top()}
</article>"""


def more_pages(slug: str) -> str:
    """The meeting page's section linking its panel, word-cloud and Q&A pages, when any exists."""
    parts = [s for s in (panels_card_section(slug), wordclouds_card_section(slug), qa_card_section(slug)) if s]
    if not parts:
        return ""
    what = noun(read_json(meeting_dir(slug) / "hearing.json"))
    return f'<h2 id="more">More about this {what}</h2>\n  ' + "\n  ".join(parts) + f"\n  {to_top()}"


def kind_label(d: dict, sep: str) -> str:
    """A document's kind for its list item ("Deck" + sep), or "" when its title already says it
    ("December 13, 2024 Recording" is not followed by "Recording", nor "Testimony from DSS" by "Testimony")."""
    kind = d["kind"][:1].upper() + d["kind"][1:]
    return "" if d["kind"].lower() in d["title"].lower() else esc(kind) + sep


def documents_details(p: str, documents: list[dict]) -> str:
    """The card's list of a board meeting's documents, from documents/manifest.csv, in its order."""
    items, elsewhere = [], set()
    for d in documents:
        if is_hosted(d):
            ext = Path(d["filename"]).suffix.lstrip(".").upper()
            items.append(f'<li><a href="{esc(p + "documents/" + d["filename"])}" download>{esc(d["title"])}</a> '
                         f'<span class="meta">{kind_label(d, ", ")}{ext}, {human_bytes(int(d["bytes"]))}</span></li>')
        else:
            elsewhere.add(host(d["source_url"]))
            items.append(f'<li><a href="{esc(d["source_url"])}">{esc(d["title"])}</a> <span class="meta">'
                         f'{kind_label(d, ". ")}On {esc(host(d["source_url"]))} (not copied here: {esc(d["note"])})</span></li>')
    copied = sum(is_hosted(d) for d in documents)
    linked = len(documents) - copied
    where = f"on {next(iter(elsewhere))}" if len(elsewhere) == 1 else "linked at their source"
    summary = f"{copied} file{'' if copied == 1 else 's'}" + (f", {linked} more {where}" if linked else "")
    return f"""<details>
    <summary>Documents ({esc(summary)})</summary>
    <ul class="files">{''.join(items)}</ul>
  </details>"""


def hearing_slugs() -> list[str]:
    """Every built hearing, newest first by its hearing.json date (slug breaks ties)."""
    try:
        found = [(read_json(d / "hearing.json")["date"], slug) for _, slug, d in bodies.meetings(REPO)]
    except bodies.RegistryError as e:
        die(str(e))
    return [slug for _, slug in sorted(found, reverse=True)]


long_date = names.long_date  # '2024-12-13' -> 'December 13, 2024'


def plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


LATEST = 3  # meetings named under each body on the front page


def body_section(b: dict, slugs: list[str]) -> str:
    """One body on the front page, from its registry row: what it is, how many of its meetings are
    here, its newest few, and the link to its own page (scripts/build_bodies.py)."""
    page = f"{b['slug']}/index.html"
    metas = [read_json(meeting_dir(s) / "hearing.json") for s in slugs]
    if metas:
        dates = sorted(m["date"] for m in metas)
        span = (f"from {long_date(dates[0])} to {long_date(dates[-1])}" if len(dates) > 1
                else f"on {long_date(dates[0])}")
        facts = f"{plural(len(metas), b['meeting_noun'])} transcribed here, {span}."
    else:
        facts = f"No {b['meeting_noun']}s transcribed yet."
    # The newest few of every meeting on the body's page, with or without a transcript (a meeting with
    # none links to its entry on the body's page). A Council title has no date, so the date follows it.
    import build_bodies  # noqa: PLC0415 (build_bodies imports this module)
    rows = build_bodies.all_meetings(b)[:LATEST]
    items = "".join(
        f'<li><a href="{esc(meeting_rel(m["slug"]) + "index.html" if m.get("slug") else page + "#" + m["anchor"])}">'
        f'{esc(m["name"])}</a>'
        + (f' <span class="meta">{esc(long_date(m["date"]))}</span>' if b["kind"] == names.COUNCIL_BODY_KIND else "")
        + "</li>" for m in rows)
    latest = f'<h3>Newest</h3>\n  <ul class="links">{items}</ul>' if rows else ""
    return f"""<section class="card body" aria-labelledby="b-{esc(b['slug'])}">
  <h2 id="b-{esc(b['slug'])}"><a href="{esc(page)}">{esc(b['name'])}</a></h2>
  <p>{esc(b['description'])}</p>
  <p class="facts">{esc(facts)}</p>
  {latest}
  <p><a class="button" href="{esc(page)}">{esc(b['all_link'])}</a></p>
  {to_top()}
</section>"""


def old_anchor_script(slugs: list[str]) -> str:
    """Before 2026-12-18 each meeting was a card on the front page, index.html#h-<slug>. Send such a
    link to the meeting's own page."""
    pages = {s: meeting_rel(s) + "index.html" for s in sorted(slugs)}
    return ("<script>(()=>{const P=" + json.dumps(pages, ensure_ascii=False, sort_keys=True)
            + ",m=location.hash.match(/^#h-(.+)$/);if(m&&P[m[1]])location.replace(P[m[1]])})();</script>")


PAGE_STYLE = """
/* Colors come from NYSDS's tokens, themed in BetaNYC Blue (assets/nysds-betanyc.css). */
:root { --blue:var(--nys-color-theme); --text:var(--nys-color-text); --border:var(--nys-color-neutral-400); --bg-blue:var(--nys-color-theme-faint); --bg-light:var(--nys-color-theme-faint); }
body { margin:0; font-family:Poppins, sans-serif; font-size:17px; line-height:30px; color:var(--text); background:#fff; }
.wrap { max-width:1230px; margin:0 auto; padding:0 max(1.25rem, 5vw); }
h1 { font-family:Poppins, sans-serif; font-weight:700; font-size:clamp(32px, 5vw, 51px); line-height:1.4; color:#000; margin:36px 0 16px; }
h2, h3, h4 { font-family:Roboto, sans-serif; font-weight:700; color:#000; }
h2 { font-size:32px; line-height:46px; margin:54px 0 16px; }
h3 { font-size:22px; line-height:30px; margin:0 0 11px; }
h4 { font-size:20px; line-height:30px; margin:24px 0 8px; }
.lede { max-width:750px; }
.card { border:1px solid var(--border); border-radius:0; padding:24px; margin:24px 0; background:#fff; }
.button { margin:0 11px 8px 0; } /* NYSDS's filled button (assets/nysds-betanyc.css) */
.meta { color:#595959; font-size:15px; }
ul.files { list-style:none; padding:0; margin:0; columns:2 340px; }
ul.files li { break-inside:avoid; padding:2px 0; }
details { margin:11px 0; }
summary { cursor:pointer; color:var(--blue); }
.legend { list-style:none; padding:0; display:flex; flex-wrap:wrap; gap:4px 24px; }
.legend .sw { display:inline-block; width:14px; height:14px; margin-right:7px; vertical-align:-1px; border:1px solid #414141; }
svg.chart { max-width:860px; height:auto; display:block; margin:11px 0; }
svg.chart text { font-family:Roboto, sans-serif; font-size:13px; fill:#414141; }
svg.chart .role { fill:#595959; font-size:12px; }
table { border-collapse:collapse; font-size:15px; line-height:22px; }
th, td { border:1px solid var(--border); padding:4px 8px; text-align:left; }
.note { background:var(--bg-blue); padding:16px 24px; max-width:750px; }
nav.toc h2 { margin-top:32px; }
.tablewrap { overflow-x:auto; }
table.toc { width:100%; }
table.toc th[scope=row] { font-weight:700; }
table.toc thead th { background:var(--bg-blue); }
table.toc td.pages a { white-space:nowrap; }
table.toc .body-name { display:block; font-weight:700; }
table.toc abbr { text-decoration:none; }
.nowrap { white-space:nowrap; }
.vh { position:absolute; left:-9999px; }
/* The workflow: one ordered list drawn as a flow. Each step is a box with its number and title,
   its explanation beside it (under it on a phone), and a decorative arrow down to the next box. */
ol.flow { list-style:none; padding:0; margin:24px 0 16px; max-width:960px; counter-reset:step; }
ol.flow li { counter-increment:step; display:grid; grid-template-columns:240px 1fr; gap:6px 24px; align-items:start; position:relative; padding-bottom:40px; }
ol.flow li:last-child { padding-bottom:0; }
ol.flow .stage { margin:0; border:2px solid var(--blue); background:var(--bg-blue); padding:10px 14px; font-family:Roboto, sans-serif; font-weight:700; line-height:24px; color:#000; }
ol.flow .stage::before { content:counter(step) ". "; color:var(--blue); }
ol.flow .what { margin:0; padding-top:8px; }
ol.flow li:not(:last-child)::after { content:"\\2193" / ""; position:absolute; left:120px; bottom:4px; transform:translateX(-50%); font-size:24px; line-height:32px; color:var(--text); }
@media (max-width: 620px) {
  ol.flow li { grid-template-columns:1fr; }
  ol.flow .what { padding-top:0; }
  ol.flow li:not(:last-child)::after { left:24px; transform:none; }
}
ul.links li { margin:4px 0; }
/* Keep this page's look where the template's site.css styles the same elements. */
table { width:auto; margin:0; }
th { background:none; color:inherit; }
"""

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;700&family=Roboto:wght@400;700'
         '&display=swap" rel="stylesheet">')


def site_page(*, file: str, title: str, description: str, body: str, extra_style: str = "",
              head_note: str = "", current: str = "", hearing: dict | None = None, head_extra: str = "") -> str:
    """Any generated page: one head, menu and footer. `file` is the page's path from the site root,
    which sets the relative path back to the root; `current` is its menu entry, if it has one."""
    root = "../" * file.count("/")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
{FONTS}
{site_head(root)}
{head_note}<style>{PAGE_STYLE}{TO_TOP_CSS}{extra_style}</style>
{head_extra}</head>
<body>
{site_header(root, current)}
<main id="main" class="wrap">
{body}
</main>
{site_footer(root, file, hearing)}
</body>
</html>
"""


def root_page(*, file: str, title: str, description: str, body: str, extra_style: str = "",
              head_note: str = "", head_extra: str = "") -> str:
    """A page at the site root (index.html, about.html, whats-changed.html)."""
    current = "index.html" if file == "index.html" else (ABOUT_PAGE if file == ABOUT_PAGE else WHATS_CHANGED_PAGE)
    return site_page(file=file, title=title, description=description, body=body, extra_style=extra_style,
                     head_note=head_note, current=current, head_extra=head_extra)


# Moved from index.html to about.html on 2026-12-09 (issue #30). Restored on 2026-12-19 after #78 removed it:
# Noel wanted it kept, in shorter items with space between them (HOW_CSS), not cut.
HOW_CSS = """
ol.how > li { margin-bottom:1.1em; }
ol.how > li > ul { margin:.4em 0; font-size:inherit; line-height:inherit; }
ol.how > li > ul > li { margin:.2em 0; }
"""


def how_made_html() -> str:
    return f"""<h2 id="how">How this was made</h2>
<ol class="lede how">
<li><strong>Audio.</strong> The published video (the Council&#x27;s, or for another body the recording the City posted) was converted to audio with ffmpeg.</li>
<li><strong>Transcription.</strong> Deepgram&#x27;s Nova-3 model transcribed the audio. Its speaker diarization groups speech by voice, but it does not know names.</li>
<li><strong>Speaker names at Council hearings.</strong> AI assistants, working at BetaNYC&#x27;s direction, assigned names from:
<ul>
<li>self-introductions and the chair calling on people;</li>
<li>on-screen labels: the Speaker&#x27;s name banner on 2026-10-05, and Zoom name labels on 2026-12-15, 2026-12-11, 2026-10-16 and 2026-09-30, read from video frames;</li>
<li>the Council&#x27;s captions and, for 2026-09-30, the Council&#x27;s official transcript;</li>
<li>voice clusters.</li>
</ul>
Names were cross-checked against the Legistar roster, titles and bill sponsors, and NYS Open Legislation member and sponsor records. Elected officials were checked against Legistar and NYS Open Legislation. Other names were not individually verified by a person.</li>
<li><strong>Speaker names at RABRC meetings.</strong> AI assistants assigned names from roll calls, people calling on each other, on-screen name labels and the meeting&#x27;s documents. BetaNYC staff have not reviewed them.</li>
<li><strong>Clean verbatim copy.</strong> AI assistants removed fillers, stutters and false starts; fixed punctuation, spelling and number formatting; and corrected words the transcription clearly misheard, including names. Speaker labels and timestamps are unchanged: the build script checks that every turn&#x27;s timestamp and speaker label match the unedited copy.</li>
<li><strong>Pages and exports.</strong> <code>scripts/build_hearing.py</code> wrote the transcripts, CSV and JSON exports, captions and this page. <code>build_panels.py</code>, <code>build_wordclouds.py</code> and <code>build_qa.py</code> wrote the panel, word-cloud and Q&amp;A pages. See <a href="{esc(repo_blob('scripts/README.md'))}">scripts/README.md</a>.</li>
</ol>"""


KNOWN_LIMITS_HTML = """<h2 id="limits">Known limits</h2>
<div class="note">
<p><strong>This is a machine transcript, not an official record of the Council or of any other City body.</strong> Words can be wrong, and a speaker name can be wrong.</p>
<ul>
<li><code>[?]</code> after a name marks a low-confidence speaker label. Some hearings and meetings have short turns labeled Unidentified; each one&#x27;s README gives the count.</li>
<li>Unless a hearing&#x27;s or meeting&#x27;s README says otherwise, witness names are spelled as the transcription heard them and have not been checked against a witness list or written testimony. Some are likely misspelled; corrections are welcome as GitHub issues.</li>
<li>Talk time is approximate because some turns contain two voices, credited to the person named on the turn. Where a hearing records them, <code>turns.csv</code> marks them in a <code>mixed</code> column and the transcripts print <code>[more than one voice]</code> after the name. Check the video before quoting such a turn. Talk time runs from a turn&#x27;s start to its end, so it includes short pauses inside a turn.</li>
<li>Check the video at the timestamp before quoting anyone.</li>
<li>Timestamps count from the start of the recording, not the clock time of the hearing or meeting.</li>
<li><strong><a href="rabrc/index.html">RABRC meetings</a></strong>: the recordings are video calls and in-person meetings that the NYC Mayor&#x27;s Office of Operations posted. Speaker names were assigned by AI assistants and have not been reviewed by BetaNYC staff. The City has posted no official transcript of these meetings, so there is none to check ours against. <a href="rabrc/index.html#limits">More on these meetings&#x27; limits</a>.</li>
</ul>
</div>"""

# BetaNYC's public tools (each checked PUBLIC with `gh repo view` on 2026-12-09).
TOOLS = [
    ("https://civicaitools.org", "CivicAITools.org",
     "Ask questions about New York open data with AI assistants, and compare answers with and without live data."),
    ("https://github.com/BetaNYC/nyc-council-mcp", "nyc-council-mcp",
     "NYC Council legislation, hearings, votes and members, from Legistar."),
    ("https://github.com/BetaNYC/nys-openlegislation-mcp", "nys-openlegislation-mcp",
     "New York State bills, laws, votes and transcripts, from NYS Open Legislation."),
    ("https://github.com/BetaNYC/nyc-charter-laws-rules", "nyc-charter-laws-rules",
     "The NYC Charter, Administrative Code and Rules of the City of New York."),
    ("https://github.com/BetaNYC/New-York-City-Budget", "New-York-City-Budget",
     "Checked NYC Council budget data, with an explorer and a tool for AI assistants."),
    ("https://github.com/BetaNYC/nyc-checkbook-mcp", "nyc-checkbook-mcp",
     "City spending, contracts, budget, payroll and revenue, from Checkbook NYC."),
    ("https://github.com/BetaNYC/nyc-record-mcp", "nyc-record-mcp",
     "City Record notices: public hearings, procurement and more."),
    ("https://github.com/BetaNYC/nyc-311-mcp", "nyc-311-mcp",
     "The 311 city-services calendar, status alerts and service requests."),
    ("https://github.com/BetaNYC/ny-data-registry-mcp", "ny-data-registry-mcp",
     "Finds open data across New York's portals: which one covers a place, and how to query it."),
]

DICT = "lexicon/civic-dictionary/"


def dictionary_count() -> int:
    with open(REPO / DICT / "terms.csv", encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


# How the About page names each source in the dictionary's SOURCES.json. Several sources share a phrase
# (three NYC Open Data datasets). None marks a source of spelling words only (words.txt), not of terms.
# A source missing here is named by its own "name", so a new source is never left out.
DICT_SOURCE_PHRASES = {
    "agencies": "NYC Open Data",
    "greenbook": "NYC Open Data",
    "neighborhoods": "NYC Open Data",
    "checkbook": "the Comptroller&#x27;s Checkbook NYC",
    "council": "the Council&#x27;s Legistar records",
    "nys": "NYS Open Legislation",
    "nys-legislature": "the State Senate&#x27;s transcripts, the State Assembly&#x27;s website and BetaNYC&#x27;s registry of New York governments",
    "rabrc": "the Report and Advisory Board Review Commission&#x27;s meeting records",
    "civic-terms": "a hand-picked list of State and City laws and City web pages",
    "charter-code-rules": None,
    "pdd-1993-reviewed": None,
}


def dictionary_sources() -> str:
    """The About page's list of the dictionary's term sources, from SOURCES.json, so it stays right when
    a source is added."""
    sources = read_json(REPO / DICT / "SOURCES.json")
    phrases = []
    for key, src in sources.items():
        phrase = DICT_SOURCE_PHRASES[key] if key in DICT_SOURCE_PHRASES else esc(src.get("name", key))
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    return phrases[0] if len(phrases) == 1 else ", ".join(phrases[:-1]) + " and " + phrases[-1]


def build_about() -> None:
    steps = "".join(f'<li><p class="stage">{esc(t)}</p><p class="what">{d}</p></li>' for t, d in (
        ("Video and records", "For a Council hearing, the Council's video and captions, and the Legistar documents that were before the Council (<code>fetch_media.py</code>, <code>fetch_legistar.py</code>). For another body, the recording and documents the City posted on the meeting's page."),
        ("Audio", "The video is converted to audio with ffmpeg."),
        ("Names to listen for", "A short list of the people, organizations and terms at each hearing or meeting, for the transcription tool to listen for, taken from its own documents and captions. The NYC civic dictionary supplies the City's spellings (see below)."),
        ("Transcription", "Deepgram's Nova-3 model turns speech into text, with speaker diarization: it groups speech by voice but does not know names."),
        ("Speaker names", "AI assistants, working at BetaNYC's direction, name each speaker from introductions, the chair calling on people, on-screen labels and the Council's captions, checked against Legistar and NYS Open Legislation. At RABRC meetings they work from roll calls, on-screen labels and the meeting's documents, and BetaNYC staff have not reviewed those names. Details: How this was made, below."),
        ("Clean verbatim copy", "An AI-assisted copy edit removes fillers and false starts and fixes misheard words. The build checks that every timestamp and speaker label still matches the unedited copy."),
        ("Exports and pages", "The build scripts write the transcripts, CSV and JSON exports, captions, the panel-by-panel pages, the word clouds and the &ldquo;What the City said&rdquo; Q&amp;A pages."),
        ("This website", "Everything is published here and on GitHub, free to read, download and reuse."),
    ))
    tools = "".join(f'<li><a href="{esc(u)}">{esc(n)}</a>: {esc(d)}</li>' for u, n, d in TOOLS)

    def dfile(name: str) -> str:
        return f'<a href="{DICT}{name}"><code>{name}</code></a>'

    body = f"""<h1>About these transcripts</h1>
<p class="lede">BetaNYC turns the videos of public hearings and meetings of New York City bodies into open, speaker-labeled transcripts and data. This page explains how, what the transcripts can and cannot be trusted for, and the other public tools BetaNYC makes.</p>

<h2 id="workflow">From a hearing or meeting to this website</h2>
<ol id="flow-steps" class="flow">{steps}</ol>
<p class="lede">Step by step, with every command: <a href="{esc(repo_blob('docs/PIPELINE.md'))}">docs/PIPELINE.md</a>.</p>
{to_top()}

{how_made_html()}
{to_top()}

{KNOWN_LIMITS_HTML}
{to_top()}

<h2 id="dictionary">The transcription dictionary</h2>
<p class="lede">The NYC civic dictionary is a list of {dictionary_count():,} New York City civic names spelled the way the City spells them: agencies and their acronyms, job titles, Council Members, committees, State legislators, community boards and neighborhoods. Every term comes from a named public source: {dictionary_sources()}.</p>
<p class="lede">We use it to pick the names a transcription tool should listen for at each hearing or meeting, and to check spellings. It is a list to pick from, never a list to send whole: a tool given a name that is not in the room can put it in someone&#x27;s mouth. So only the names of the people and organizations at a hearing go into that hearing&#x27;s list.</p>
<ul class="lede links">
<li><a href="{esc(repo_blob(DICT + 'README.md'))}">README</a>: what each file holds, the sources, and how to refresh it.</li>
<li>{dfile('terms.csv')}: one row per term, with its kind, what an acronym stands for, and its sources.</li>
<li>{dfile('hotwords.txt')}: names a speech-to-text tool is likely to get wrong.</li>
<li>{dfile('misheard.csv')}: what a tool heard, and the right spelling. A person adds a row only after checking the recording.</li>
<li>{dfile('words.txt')}: every word in the terms plus the words of the City&#x27;s laws, for spell-checking.</li>
<li>{dfile('SOURCES.json')}: each source, who publishes it, its link and the date it was pulled.</li>
</ul>
{to_top()}

<h2 id="corrections">Report a correction</h2>
<p class="lede">See a wrong word, a wrong name or a missing document? Tell us in either of two ways. Say which hearing or meeting, the time in the video, and what is wrong.</p>
<ul class="lede links">
<li><strong>Email, no account needed.</strong> <a href="{esc(email_url(ABOUT_PAGE, None))}">Email {CORRECTIONS_EMAIL}</a>. You don&#x27;t need an account.</li>
<li><strong>GitHub, if you have an account.</strong> <a href="{esc(ISSUES_NEW + '?template=' + TEMPLATE)}">Open a correction issue on GitHub</a>. This needs a GitHub account.</li>
</ul>
<p class="lede">Every page also has both links at the bottom, with the page and, on a hearing or meeting page, its name filled in. BetaNYC staff check each report against the recording and the posted records. Fixes are listed on <a href="{WHATS_CHANGED_PAGE}">What&rsquo;s changed</a>.</p>
{to_top()}

<h2 id="tools">Related tools from BetaNYC</h2>
<p class="lede">These let AI assistants look up New York City and State public records. The source code for each is on GitHub.</p>
<ul class="lede links">{tools}</ul>
{to_top()}"""
    page = root_page(file=ABOUT_PAGE, title=f"About · {SITE_NAME} · BetaNYC",
                     description="How BetaNYC makes its transcripts of hearings and meetings of New York City bodies, "
                                 "their known limits, the civic dictionary behind them, and related tools.",
                     body=body, extra_style=HOW_CSS)
    write_text(REPO / ABOUT_PAGE, page)
    log("about_written")


CHANGES_START, CHANGES_END = "<!-- whats-changed:start -->", "<!-- whats-changed:end -->"
WC_NOTE = """<!-- The list between the whats-changed markers is generated from WHATS-CHANGED.md; do not
     edit it by hand. Rebuild it with:
       python3 scripts/whats_changed.py render WHATS-CHANGED.md --format fragment \\
         --into whats-changed.html --repo-url https://github.com/BetaNYC/hearings-transcripts
     scripts/test_whats_changed.py fails when it is stale. Everything outside the markers (head,
     menu, footer) is written by scripts/build_hearing.py. -->
"""


def build_whats_changed_shell() -> None:
    """Rewrite whats-changed.html around its generated list, so it carries the same menu and
    footer as every other page. The list itself is whats_changed.py's and is kept as is."""
    path = REPO / WHATS_CHANGED_PAGE
    text = path.read_text(encoding="utf-8")
    if CHANGES_START not in text or CHANGES_END not in text:
        die(f"{path.name} has no whats-changed markers")
    fragment = text[text.index(CHANGES_START):text.index(CHANGES_END) + len(CHANGES_END)]
    page = root_page(file=WHATS_CHANGED_PAGE, title=f"What's changed · {SITE_NAME} · BetaNYC",
                     description="Every change to BetaNYC's transcripts of hearings and meetings of New York City bodies "
                                 "that a reader would notice, newest first.",
                     body=fragment + "\n" + to_top(), head_note=WC_NOTE)
    write_text(path, page)


ROOT_FROM_MEETING = "../../"  # a meeting's page is <body>/<meeting>/index.html

MEETING_CSS = """
.crumbs { margin:24px 0 0; font-size:15px; }
.meeting h1 { font-size:clamp(28px, 4vw, 40px); margin:8px 0 4px; }
.meeting .sub { margin:0 0 16px; color:#595959; }
.meeting h2 { font-size:24px; line-height:32px; margin:36px 0 8px; }
"""

# The front page uses the type of BetaNYC's weekly newsletter: body text 18px at 1.6, the intro at
# 1.65, section headings 26px in BetaNYC Blue over a 3px blue rule, item headings 19px.
FRONT_CSS = """
main { font-size:18px; line-height:1.6; }
main .lede { line-height:1.65; }
section.body { border-top:3px solid var(--blue); }
section.body h2 { margin-top:0; font-size:26px; line-height:1.25; color:var(--blue); }
section.body h2 a { color:inherit; }
section.body h3 { font-size:19px; line-height:1.35; margin:16px 0 4px; }
section.body ul.links li { margin:0; padding:6px 0; line-height:1.4; }
"""


def page_title(meta: dict) -> str:
    """A meeting page's <title>. A Council hearing's Legistar title has no date, so the date follows it;
    another body's name starts with its date."""
    if is_council(meta):
        return f"{esc(meta['title'])} · {esc(long_date(meta['date']))} · {esc(body(meta)['short_name'])} · BetaNYC"
    return f"{esc(meeting_name(meta))} · {esc(body(meta)['short_name'])} · BetaNYC"


def page_description(meta: dict) -> str:
    if is_council(meta):
        return (f"Transcript, speaker data and documents for the {esc(long_date(meta['date']))} "
                f"{esc(meta['body'])} {noun(meta)}: {esc(meta['title'])}.")
    return f"Transcript, speaker data and documents for the {esc(meta['body'])} {noun(meta)} of {esc(meeting_name(meta))}."


def build_meeting_page(slug: str) -> None:
    """A meeting's own page, <body>/<meeting>/index.html: its speakers, downloads and documents."""
    hdir = meeting_dir(slug)
    meta = read_json(hdir / "hearing.json")
    rel = meeting_rel(slug)
    page = site_page(file=rel + "index.html",
                     title=page_title(meta), description=page_description(meta),
                     body=hearing_card(slug), extra_style=MEETING_CSS, hearing=meta)
    write_text(hdir / "index.html", page)


def build_index() -> None:
    slugs = hearing_slugs()
    for s in slugs:
        sync_readme_section(s, PN_START, PN_END, panels_readme_section(s))
        sync_readme_wordclouds(s)
        build_meeting_page(s)
    by_body = {b["slug"]: [] for b in bodies.load(REPO)}
    for s in slugs:  # newest first
        by_body[body(read_json(meeting_dir(s) / "hearing.json"))["slug"]].append(s)
    sections = "\n".join(body_section(b, by_body[b["slug"]]) for b in bodies.load(REPO))
    page_body = f"""<h1>{SITE_NAME}</h1>
<p class="lede">Searchable transcripts, speaker data, captions and documents for public hearings and meetings of New York City bodies, free to download and reuse.</p>
<p class="lede">Each body has its own section below. Each hearing or meeting has a plain-text transcript, a table of every speaker turn with timestamps, word-level timings, captions, a speaker list, and the documents that were before the body or posted with the recording.</p>
<p class="lede">Use them to read, quote (after checking the video), search, or chart who said what.</p>
<p class="lede">These are machine transcripts, not an official record of the Council or of any other City body. AI assistants assigned the speaker names and made the clean edit. See <a href="about.html#how">how they were made</a> and their <a href="about.html#limits">known limits</a>.</p>

{sections}"""
    page = root_page(file="index.html", title=f"{SITE_NAME} · BetaNYC",
                     description="Open transcripts, speaker data and documents for public hearings and meetings of New York "
                                 "City bodies, from BetaNYC.",
                     body=page_body, extra_style=FRONT_CSS, head_extra=old_anchor_script(slugs) + "\n")
    write_text(REPO / "index.html", page)
    log("index_written", hearings=len(slugs))
    build_forwards()
    build_about()
    build_whats_changed_shell()
    import build_bodies  # noqa: PLC0415 (it imports this module)
    build_bodies.build_all()
    import build_search  # noqa: PLC0415 (it imports this module)
    build_search.write_page()  # the page only; its index needs Node: python3 scripts/build_search.py


def build_forwards() -> None:
    """A forwarding page at every old address of a moved meeting folder (moved.json), and 404.html.
    The old folder itself goes to the meeting's speakers and downloads (meeting_page)."""
    def folder_page(new_rel: str) -> str:
        return meeting_page(read_json(REPO / new_rel / "hearing.json")["slug"])
    try:
        n = bodies.write_forwards(REPO, folder_page, write_text)
    except bodies.RegistryError as e:
        die(str(e))
    log("forwards_written", pages=n)


# ---- main -----------------------------------------------------------------------------------
def build_hearing(a: argparse.Namespace) -> None:
    for p in (a.meta, a.deepgram, a.labels, a.transcript, a.transcript_clean):
        if not p or not Path(p).is_file():
            die(f"required input missing: {p}")
    meta = read_json(Path(a.meta))
    check_meta(meta)
    out = meeting_dir(meta)
    leg = (a.legistar_pre_readme, a.legistar_pre_dir, a.legistar_post_json, a.legistar_post_dir)
    # Everything that can refuse the build does so here, before the first file is written.
    pre_readme, pre_dir, post_json, post_dir = (Path(x) if x else None for x in leg)
    if any(leg):
        if not meta.get("legistar"):
            die("--legistar-* options need a legistar event in the meta")
        if not pre_dir:
            die("--legistar-* options need --legistar-pre-dir")
        if not pre_readme and not (pre_dir / "manifest.csv").is_file():
            die(f"{pre_dir} has no manifest.csv (fetch_legistar.py writes one); else give --legistar-pre-readme")
        if post_json and not post_dir:
            die("--legistar-post-json needs --legistar-post-dir")
        if post_dir and not post_json and not (post_dir / "manifest.csv").is_file():
            die(f"{post_dir} has no manifest.csv (fetch_legistar.py writes one); else give --legistar-post-json")
    else:
        check_not_hosted(meta, out, read_manifest(out))
    documents = check_documents(out)
    dg = read_json(Path(a.deepgram))
    labels = read_json(Path(a.labels))
    turns = build_turns(dg, labels, Path(a.transcript), Path(a.transcript_clean), role_fixes(meta))
    t_unedited = render_transcript(Path(a.transcript).read_text(encoding="utf-8"), turns, meta, TRANSCRIPT_FILES[0])
    t_clean = render_transcript(Path(a.transcript_clean).read_text(encoding="utf-8"), turns, meta, TRANSCRIPT_FILES[1])
    panels = read_json(Path(a.panels)) if a.panels else None
    if panels is not None:
        check_panels(panels, len(turns))
    if a.audio_opus and Path(a.audio_opus).stat().st_size >= MAX_FILE_BYTES:
        die(f"{a.audio_opus} is {Path(a.audio_opus).stat().st_size} bytes; GitHub refuses files over 100 MB")
    words = build_words(turns)
    cues = build_cues(turns)
    speakers = build_speakers(turns)
    log("parsed", turns=len(turns), words=len(words), cues=len(cues), speakers=len(speakers))

    fields = turn_fields(meta)
    if MIXED_FIELD in fields:
        n_mixed = sum(t[MIXED_FIELD] for t in turns)
        if n_mixed != meta["mixed_turns"]:
            die(f"meta mixed_turns is {meta['mixed_turns']}, but {n_mixed} labels are marked {MIXED_MARK!r}")
    tdir = out / "transcript"
    tdir.mkdir(parents=True, exist_ok=True)
    write_text(tdir / "transcript.txt", t_unedited)
    write_text(tdir / "transcript-clean.txt", t_clean)
    pub = [public_turn(t, fields) for t in turns]
    write_csv(tdir / "turns.csv", fields,
              [{k: (str(v).lower() if isinstance(v, bool) else v) for k, v in r.items()} for r in pub])
    write_text(tdir / "turns.json", json.dumps(pub, ensure_ascii=False, indent=1) + "\n")
    write_text(tdir / "words.json", json.dumps(words, ensure_ascii=False, separators=(",", ":")) + "\n")
    write_text(tdir / "captions.vtt", render_vtt(cues, meta))
    write_csv(out / "speakers.csv", SPEAKER_FIELDS, speakers)

    if a.audio_opus:
        src = Path(a.audio_opus)
        dst = out / meta["media"]["audio_opus"]["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copyfile(src, dst)
    write_text(out / "media" / "README.md", media_readme(meta))

    if panels is not None:
        write_text(out / "panels.json", json.dumps(panels, ensure_ascii=False, indent=2) + "\n")

    if any(leg):
        manifest = build_legistar(meta, out, pre_readme, pre_dir, post_json, post_dir)
    else:
        manifest = read_manifest(out)

    conf = {c: sum(t["confidence"] == c for t in turns) for c in VALID_CONFIDENCE}
    stats = {"turns": len(turns), "speakers": len(speakers), "words": len(words),
             "duration_sec": dg.get("duration_sec"), "confidence_counts": conf,
             "unidentified_turns": sum(categorize(t["speaker_name"], t["speaker_role"]) == "unidentified"
                                       for t in turns)}
    if meta.get("legistar"):
        stats["legistar_documents"] = len({m["filename"] for m in manifest if is_hosted(m)})
    if documents:
        stats["documents"] = sum(is_hosted(d) for d in documents)
    hearing = {**meta, "stats": stats,
               "license": {"data": "CC-BY-4.0 (BetaNYC's transcripts, labels and exports)",
                           "public_records": public_records_line(meta, documents)}}
    write_text(out / "hearing.json", json.dumps(hearing, ensure_ascii=False, indent=2) + "\n")
    write_text(out / "README.md", hearing_readme(meta, stats, speakers, manifest, documents))

    for f in out.rglob("*"):
        if f.is_file() and f.stat().st_size >= MAX_FILE_BYTES:
            die(f"{f} is over 100 MB")
    log("hearing_written", slug=meta["slug"], out=out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index-only", action="store_true", help="only rebuild index.html, about.html and whats-changed.html")
    ap.add_argument("--meta")
    ap.add_argument("--deepgram")
    ap.add_argument("--labels")
    ap.add_argument("--transcript")
    ap.add_argument("--transcript-clean")
    ap.add_argument("--audio-opus")
    ap.add_argument("--panels")
    ap.add_argument("--legistar-pre-readme")
    ap.add_argument("--legistar-pre-dir")
    ap.add_argument("--legistar-post-json")
    ap.add_argument("--legistar-post-dir")
    a = ap.parse_args(argv)
    if not a.index_only:
        build_hearing(a)
    build_index()


if __name__ == "__main__":
    main()
