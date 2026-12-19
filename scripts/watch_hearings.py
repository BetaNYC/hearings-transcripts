#!/usr/bin/env python3
"""Find NYC Council Committee on Technology hearings, joint hearings included, in a local index.

Python 3.11 to 3.15, standard library only. No network access.

    python3 scripts/watch_hearings.py check [--db PATH] [--since 2026-01-01] [--json]

Reads the SQLite index that BetaNYC's nyc-council-mcp builds from the jehiah/nyc_legislation
archive of the Council's Legistar data (`LEGISTAR_DB_PATH`, default `~/legistar/legistar.db`),
read-only. Table `events` keeps each Legistar event's record in `source_json`, with the fields
`ID`, `BodyID`, `BodyName`, `Date`, `Comment`, `AgendaStatusName`, `VideoPath`, `VideoStatus`,
`InSiteURL` and `Items` (each with `MatterID`, `MatterFile`, `MatterName`).

**Joint hearings.** The Council files a joint hearing as one Legistar event per committee, all
at the same date and time, each with a note such as "Jointly with the Committee on Technology".
The video is linked on only one of those events, and often not on Technology's: on 2026-06-24
Technology's event 22555 has no video but Education's event 22554 does. So events are grouped
by their exact start time, a group counts when one of its events is the Committee on Technology
or names it in its note, and the video comes from whichever event in the group has one.

A hearing is listed as **new** when it is not Deferred, has a public video, and none of its
event ids appears in a `<body>/<meeting>/hearing.json` in this repository (bodies.json). Whether it has been queued
already is the pipeline's business (`hearing_pipeline.py`), not this script's.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TECH_BODY = "Committee on Technology"
TECH_BODY_ID = 5213
DEFAULT_SINCE = "2026-01-01"  # the current Council term began in January 2026
SLUG_STOPWORDS = {
    "oversight", "examining", "examine", "continuing", "discussion", "about", "the", "of", "a", "an",
    "and", "to", "in", "on", "for", "by", "with", "new", "york", "city", "citys", "nyc", "s",
    "posed", "relation", "relating", "into", "its", "their", "how", "what", "at", "from",
}


def default_db() -> Path:
    return Path(os.environ.get("LEGISTAR_DB_PATH") or Path.home() / "legistar" / "legistar.db")


@dataclass
class Event:
    event_id: int
    body: str
    body_id: int | None
    start: str          # Legistar `Date`, e.g. 2026-09-09T10:00:00-04:00
    status: str         # AgendaStatusName: Final, Deferred, ...
    comment: str
    video: str          # VideoPath, "" when none
    video_public: bool
    url: str
    items: list[dict] = field(default_factory=list)

    @property
    def is_tech(self) -> bool:
        return self.body_id == TECH_BODY_ID or self.body == TECH_BODY

    @property
    def names_tech(self) -> bool:
        return TECH_BODY.lower() in (self.comment or "").lower()


@dataclass
class Hearing:
    date: str
    start: str
    committees: list[str]
    event_ids: list[int]
    tech_event_id: int | None
    video_event_id: int | None
    video: str
    topic: str
    matter_files: list[str]
    joint: bool
    deferred: bool
    vote_meeting: bool
    in_repo: bool
    slug: str

    @property
    def ready(self) -> bool:
        return bool(self.video) and not self.deferred

    @property
    def is_new(self) -> bool:
        return self.ready and not self.in_repo


def event_from_json(j: dict) -> Event:
    return Event(event_id=int(j["ID"]), body=(j.get("BodyName") or "").strip(), body_id=j.get("BodyID"),
                 start=j.get("Date") or "", status=j.get("AgendaStatusName") or "",
                 comment=(j.get("Comment") or "").strip(), video=(j.get("VideoPath") or "").strip(),
                 video_public=(j.get("VideoStatus") or "Public") == "Public", url=j.get("InSiteURL") or "",
                 items=j.get("Items") or [])


def load_events(db: Path, since: str) -> list[Event]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT source_json FROM events WHERE date >= ? ORDER BY date, event_id",
                           (since,)).fetchall()
    finally:
        con.close()
    return [event_from_json(json.loads(r[0])) for r in rows]


def is_joint_note(text: str) -> bool:
    return bool(re.match(r"^\s*joint(ly)?\b", text or "", re.I))


def topic_of(events: list[Event]) -> tuple[str, list[str]]:
    """The hearing's topic and every matter file on its agendas.

    The topic is the first "Oversight - ..." matter (the hearing's subject when there is one),
    else the first matter on Technology's agenda. A 'Jointly with' note is never the topic.
    """
    names, files = [], []
    ordered = sorted(events, key=lambda e: (not e.is_tech, e.event_id))
    for e in ordered:
        for it in sorted(e.items, key=lambda i: i.get("AgendaSequence") or 0):
            name = (it.get("MatterName") or it.get("Title") or "").strip()
            mf = (it.get("MatterFile") or "").strip()
            if mf and mf not in files:
                files.append(mf)
            if it.get("MatterID") and name and not is_joint_note(name) and name not in names:
                names.append(name)
    oversight = [n for n in names if n.lower().startswith("oversight")]
    topic = (oversight or names or [""])[0].rstrip(".")
    return topic, files


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def topic_slug(topic: str, max_words: int = 4) -> str:
    words = re.findall(r"[a-z0-9]+", ascii_fold(topic).lower().replace("’", "").replace("'", ""))
    keep = [w for w in words if w not in SLUG_STOPWORDS and w != "technology"]  # the slug already says it
    return "-".join(keep[:max_words]) or "hearing"


def make_slug(date: str, topic: str) -> str:
    return f"{date}-technology-{topic_slug(topic)}"


def repo_event_ids(repo: Path = REPO) -> set[int]:
    ids = set()
    for f in sorted(repo.glob("*/*/hearing.json")):  # every body's meeting folders (bodies.json)
        try:
            eid = (json.loads(f.read_text(encoding="utf-8")).get("legistar") or {}).get("event_id")
        except (OSError, json.JSONDecodeError):
            continue
        if eid:
            ids.add(int(eid))
    return ids


def group_hearings(events: list[Event], in_repo_ids: set[int]) -> list[Hearing]:
    """Technology hearings, each joint hearing as one entry, oldest first."""
    by_start: dict[str, list[Event]] = {}
    for e in events:
        if e.start:
            by_start.setdefault(e.start, []).append(e)
    out = []
    for start, evs in sorted(by_start.items()):
        techs = [e for e in evs if e.is_tech]
        if not techs and not any(e.names_tech for e in evs):
            continue
        tech_names = {t.body for t in techs} | {TECH_BODY}
        # Same start time is not enough: two unrelated committees can sit at 10:00. A partner
        # must name Technology in its note, or be named in Technology's note.
        tech_notes = " ".join(t.comment for t in techs).lower()
        members = [e for e in evs if e.is_tech or e.names_tech or (e.body and e.body.lower() in tech_notes)]
        members = [e for e in members if e.is_tech or e.body not in tech_names]
        with_video = [e for e in members if e.video and e.video_public]
        video_ev = next((e for e in with_video if e.is_tech), with_video[0] if with_video else None)
        topic, files = topic_of(members)
        date = start[:10]
        committees = sorted({e.body for e in members}, key=lambda b: (b != TECH_BODY, b))
        ids = sorted(e.event_id for e in members)
        tech_id = techs[0].event_id if techs else None
        status_ev = techs[0] if techs else members[0]
        out.append(Hearing(
            date=date, start=start, committees=committees, event_ids=ids, tech_event_id=tech_id,
            video_event_id=video_ev.event_id if video_ev else None, video=video_ev.video if video_ev else "",
            topic=topic, matter_files=files, joint=len(committees) > 1,
            deferred=status_ev.status == "Deferred",
            vote_meeting="VOTE" in (status_ev.comment or "").upper() and len(committees) == 1,
            in_repo=bool(set(ids) & in_repo_ids), slug=make_slug(date, topic)))
    return out


def find(db: Path | None = None, since: str = DEFAULT_SINCE, repo: Path = REPO) -> list[Hearing]:
    db = db or default_db()
    if not db.is_file():
        raise FileNotFoundError(f"no Legistar index at {db}; set LEGISTAR_DB_PATH")
    return group_hearings(load_events(db, since), repo_event_ids(repo))


def index_state(db: Path) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        return dict(con.execute("SELECT key, value FROM index_state").fetchall())
    finally:
        con.close()


def describe(h: Hearing) -> str:
    flag = "new" if h.is_new else ("in repo" if h.in_repo else ("deferred" if h.deferred else "no video yet"))
    kind = "joint: " + " + ".join(h.committees) if h.joint else h.committees[0]
    vote = " [vote meeting]" if h.vote_meeting else ""
    return f"{h.date}  {flag:<12} events {','.join(map(str, h.event_ids))}  {kind}{vote}  — {h.topic or '(no topic)'}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="list Technology hearings and which are new")
    c.add_argument("--db", type=Path, default=None, help="Legistar index (default $LEGISTAR_DB_PATH)")
    c.add_argument("--since", default=DEFAULT_SINCE, help="earliest date, YYYY-MM-DD")
    c.add_argument("--json", action="store_true", help="JSON, one object per hearing")
    c.add_argument("--new-only", action="store_true")
    a = ap.parse_args(argv)
    db = a.db or default_db()
    hearings = find(db, a.since)
    if a.new_only:
        hearings = [h for h in hearings if h.is_new]
    if a.json:
        print(json.dumps([asdict(h) | {"is_new": h.is_new} for h in hearings], indent=2, ensure_ascii=False))
    else:
        st = index_state(db)
        print(f"# index {db}, last indexed {st.get('last_indexed_at', '?')}, archive {st.get('archive_commit_date', '?')}")
        for h in hearings:
            print(describe(h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
