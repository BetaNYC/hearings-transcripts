#!/usr/bin/env python3
"""Move each new Committee on Technology hearing through the pipeline as far as it can go alone.

Python 3.11 to 3.15, standard library only, plus the tools the stages already need (ffmpeg,
and pdftotext when present). Meant to be run on a schedule; every stage checks its own output.

    python3 scripts/hearing_pipeline.py run     [--root DIR] [--db PATH] [--transcriber PATH] [--no-network]
    python3 scripts/hearing_pipeline.py fetch   <slug-or-event-id> [--root DIR]
    python3 scripts/hearing_pipeline.py approve <slug> --by NAME --yes [--file PATH]
    python3 scripts/hearing_pipeline.py redraft <slug>
    python3 scripts/hearing_pipeline.py status  [<slug>]
    python3 scripts/hearing_pipeline.py unblock --by NAME

Each hearing gets a folder `<root>/<slug>/` (BetaNYC: `~/Movies/BetaNYC/council-hearings/`, never
inside this repository) and a state file `pipeline.json` in it. Stages, in order:

| stage | what happens | who moves it on |
|---|---|---|
| queued | `watch_hearings.py` found it: Technology, or a joint hearing with Technology, with a video | the next run |
| fetched | `fetch_legistar.py` + `fetch_media.py`, then the fetch checks | the next run |
| lexicon-drafted | `hearing_lexicon.py` wrote `lexicon-draft.txt`; the run stops here | **a person**: edit, then `approve` |
| approved | `lexicon.txt` and its sha256 recorded: the yes to pay for transcription | the next run, if it has `--transcriber` |
| transcribing | the paid call has been started; never started twice | the transcriber |
| transcribed | `deepgram-intermediate.json`, the raw transcript, and their checks | the next run with `--ai-cmd`, or a person |
| drafts-ready | AI drafts in `drafts/` passed their checks (`hearing_drafts.py`); `drafts/REVIEW.md` | **a person** reviews (PIPELINE.md stage 8) |

When the official transcript is in and the hearing is published on origin/main, the run compares
every published speaker name with it (`hearing_names.py`) and, for a misspelling, opens a
correction pull request on its own branch (never merged by the pipeline).

After the post-hearing re-fetch, the run looks for the Council's official transcript once a week
(`fetch_legistar.py --transcript-only`, this hearing's own event and matters only) until it appears
or 90 days pass, and records which in `pipeline.json` under `official_transcript`.

What it never does: merge, publish, upload, make a release, or call a paid API without an
approval whose checksum still matches the file. Network calls go only to the Council's sites,
paced by `council_http.py`; one hearing's downloads per run. A 403 or 429 blocks **all** network
stages until a person runs `unblock`. A failed transcription is never retried by the pipeline.

The run writes `<root>/.pipeline-last-run.json`: the time, an exit summary and `notices`, a list
of `{kind, text}` lines (`failure` or `done`) that a scheduler can pass to a chat channel.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hearing_lexicon as hl  # noqa: E402
import watch_hearings as wh  # noqa: E402
from council_http import EXIT_BLOCKED, MIN_GAP_SEC  # noqa: E402

STAGES = ["queued", "fetched", "lexicon-drafted", "approved", "transcribing", "transcribed",
          "drafts-ready", "needs-person"]
DEFAULT_ROOT = Path.home() / "Movies" / "BetaNYC" / "council-hearings"
STATE = "pipeline.json"
BLOCK_FILE = ".pipeline-blocked.json"
LAST_RUN = ".pipeline-last-run.json"
REFETCH_AFTER_DAYS = 3
TRANSCRIPT_CHECK_EVERY_DAYS = 7   # after the re-fetch, look for the Council's official transcript weekly
TRANSCRIPT_WATCH_DAYS = 90        # ... for at most this long after the re-fetch
MIN_FREE_GB = 20
DURATION_TOLERANCE_SEC = 1.0
USD_PER_AUDIO_HOUR = 0.27  # one past Deepgram bill (workspace agent-usage log, 2026-08); an estimate
MP3 = "hearing-audio-64k.mp3"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pause_between_scripts() -> None:
    """Each fetch script paces its own requests; this keeps the 2-second gap across two scripts."""
    import time
    time.sleep(MIN_GAP_SEC)


def run_cmd(cmd: list[str]) -> int:
    """Run a stage's script, streaming its output to our stderr. Patched in tests."""
    print("$ " + " ".join(cmd), file=sys.stderr, flush=True)
    return subprocess.run(cmd, stdout=sys.stderr).returncode


class Run:
    """One invocation: the notices to send and whether the network is still allowed."""

    def __init__(self, root: Path, network: bool = True):
        self.root = root
        self.notices: list[dict] = []
        self.network_left = 1 if network else 0
        self.blocked = blocked_reason(root)
        if self.blocked:
            self.network_left = 0

    def notice(self, kind: str, text: str) -> None:
        self.notices.append({"kind": kind, "text": text})
        print(f"NOTICE {kind}: {text}", file=sys.stderr)

    def take_network(self) -> bool:
        if self.network_left <= 0:
            return False
        self.network_left -= 1
        return True

    def block(self, slug: str, what: str) -> None:
        info = {"at": now_utc(), "slug": slug, "what": what}
        (self.root / BLOCK_FILE).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        self.blocked, self.network_left = info, 0
        self.notice("failure", f"Council site refused a request (403 or 429) during {what} for {slug}. "
                               f"No retries; all downloads paused until a person runs "
                               f"`hearing_pipeline.py unblock`.")


def blocked_reason(root: Path) -> dict | None:
    f = root / BLOCK_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


# ---- state ---------------------------------------------------------------------------------
def load(hdir: Path) -> dict:
    return json.loads((hdir / STATE).read_text(encoding="utf-8"))


def save(hdir: Path, st: dict) -> None:
    tmp = hdir / (STATE + ".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(hdir / STATE)


def set_stage(st: dict, stage: str, note: str = "") -> None:
    assert stage in STAGES, stage
    st["stage"] = stage
    st.setdefault("history", []).append({"at": now_utc(), "stage": stage, "note": note})


def known(root: Path) -> dict[str, Path]:
    return {p.parent.name: p.parent for p in sorted(root.glob(f"*/{STATE}"))}


def queue(root: Path, h: wh.Hearing) -> Path | None:
    """Create the hearing's folder and state, unless one of its events is already queued."""
    for hdir in known(root).values():
        if set(load(hdir).get("event_ids", [])) & set(h.event_ids):
            return None
    hdir = root / h.slug
    hdir.mkdir(parents=True, exist_ok=True)
    st = {k: v for k, v in asdict(h).items() if k not in ("in_repo",)}
    st |= {"queued_at": now_utc(), "checks": {}, "approval": None}
    set_stage(st, "queued", "found in the local Legistar index")
    save(hdir, st)
    return hdir


# ---- checks ---------------------------------------------------------------------------------
def check_legistar(folder: Path, event_id: int, day: str) -> tuple[bool, str]:
    try:
        raw = json.loads((folder / "event.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return False, f"event.json unreadable: {type(e).__name__}"
    ev = raw.get("event") or {}
    if ev.get("EventId") != event_id:
        return False, f"event.json is event {ev.get('EventId')}, expected {event_id}"
    if (ev.get("EventDate") or "")[:10] != day:
        return False, f"event.json date {(ev.get('EventDate') or '')[:10]}, expected {day}"
    import csv
    with open(folder / "manifest.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    bad = [r["filename"] for r in rows
           if not (folder / r["filename"]).is_file() or str((folder / r["filename"]).stat().st_size) != r["bytes"]]
    if bad:
        return False, f"missing or wrong size: {', '.join(bad[:5])}"
    return True, f"event {event_id}, {len(rows)} files"


def check_media(folder: Path, video_page: str) -> tuple[bool, str]:
    try:
        m = json.loads((folder / "media.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return False, f"media.json unreadable: {type(e).__name__}"
    files = {f["file"]: f for f in m.get("files", [])}
    durs = {name: f.get("duration_sec") for name, f in files.items() if f.get("duration_sec") is not None}
    need = [n for n in files if n.endswith(".mp4")] + [MP3, "hearing-audio-16k.opus"]
    missing = [n for n in need if n not in durs]
    if missing or not any(n.endswith(".mp4") for n in files):
        return False, f"media.json lacks {', '.join(missing) or 'an MP4'}"
    spread = max(durs.values()) - min(durs.values())
    if spread > DURATION_TOLERANCE_SEC:
        return False, f"durations disagree by {spread:.1f} s: {durs}"
    vname = video_page.split("v=")[-1] if "v=" in video_page else ""
    if vname and vname not in files:
        return False, f"video file is not {vname} named in the Council's link"
    for name, f in files.items():
        p = folder / name
        if not p.is_file() or p.stat().st_size != f["bytes"]:
            return False, f"{name} missing or not {f['bytes']} bytes"
    note = "" if any(n.endswith(".vtt") for n in files) else "; no captions file"
    return True, f"{len(files)} files, {max(durs.values()) / 3600:.2f} h, durations within {spread:.2f} s{note}"


def check_transcript(hdir: Path) -> tuple[bool, str]:
    try:
        d = json.loads((hdir / "deepgram-intermediate.json").read_text(encoding="utf-8"))
        media = json.loads((hdir / "media.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return False, f"unreadable: {type(e).__name__}"
    segs = d.get("segments") or []
    if not segs:
        return False, "no segments"
    audio = next((f["duration_sec"] for f in media["files"] if f["file"] == MP3), None)
    last = max(s["end"] for s in segs)
    if audio and last > audio + DURATION_TOLERANCE_SEC:
        return False, f"last segment ends at {last:.0f} s, after the audio ({audio:.0f} s)"
    if any(s["end"] < s["start"] for s in segs):
        return False, "a segment ends before it starts"
    clusters = len({s["speaker"] for s in segs})
    if clusters < 2:
        return False, f"only {clusters} speaker cluster: diarization may have failed"
    raw = next(hdir.glob("*-transcript-deepgram-raw.txt"), None)
    if not raw or raw.stat().st_size == 0:
        return False, "raw transcript not written"
    return True, f"{len(segs)} segments, {clusters} clusters, last word at {last / 3600:.2f} h"


def estimate_usd(hdir: Path) -> float | None:
    try:
        media = json.loads((hdir / "media.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    sec = next((f.get("duration_sec") for f in media["files"] if f["file"] == MP3), None)
    return round(sec / 3600 * USD_PER_AUDIO_HOUR, 2) if sec else None


# ---- stages ---------------------------------------------------------------------------------
def stage_fetch(run: Run, hdir: Path, st: dict, py: str = sys.executable) -> bool:
    if run.blocked:
        return False
    if shutil.disk_usage(hdir).free < MIN_FREE_GB * 1024 ** 3:
        run.notice("failure", f"{st['slug']}: less than {MIN_FREE_GB} GB free on {hdir}; not downloading")
        return False
    if not run.take_network():
        return False
    eid = st.get("tech_event_id") or st["video_event_id"]
    rc = run_cmd([py, str(HERE / "fetch_legistar.py"), str(eid), "--out", str(hdir / "legistar")])
    if rc == EXIT_BLOCKED:
        run.block(st["slug"], "the documents download")
        return False
    if rc != 0:
        run.notice("failure", f"{st['slug']}: fetch_legistar.py exited {rc}; will try once more on the next run")
        return False
    pause_between_scripts()
    rc = run_cmd([py, str(HERE / "fetch_media.py"), "--viebit-url", st["video"], "--out", str(hdir)])
    if rc == EXIT_BLOCKED:
        run.block(st["slug"], "the video download")
        return False
    if rc != 0:
        run.notice("failure", f"{st['slug']}: fetch_media.py exited {rc}; will try once more on the next run")
        return False
    checks = {"legistar": check_legistar(hdir / "legistar", eid, st["date"]),
              "media": check_media(hdir, st["video"])}
    st["checks"].update({k: {"ok": ok, "detail": d, "at": now_utc()} for k, (ok, d) in checks.items()})
    st["fetched_at"] = now_utc()
    st["refetch_due"] = (Date.today() + timedelta(days=REFETCH_AFTER_DAYS)).isoformat()
    failed = [f"{k}: {d}" for k, (ok, d) in checks.items() if not ok]
    if failed:
        set_stage(st, "needs-person", "fetch checks failed: " + "; ".join(failed))
        run.notice("failure", f"{st['slug']}: fetch checks failed: {'; '.join(failed)}")
        return False
    set_stage(st, "fetched", "documents and media downloaded and checked")
    return True


def keep_previous(path: Path) -> Path | None:
    """Rename `path` to `<stem>-before-<UTC time>.<ext>` beside it, never over another file."""
    if not path.is_file():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest, n = path.with_name(f"{path.stem}-before-{stamp}{path.suffix}"), 1
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.stem}-before-{stamp}-{n}{path.suffix}")
    path.rename(dest)
    return dest


def stage_lexicon(run: Run, hdir: Path, st: dict, db: Path, previous: Path | None = None) -> None:
    out = hdir / "lexicon-draft.txt"
    text = hl.draft(hdir, db, st["date"], st["committees"], st.get("tech_event_id"), st.get("topic", ""))
    out.write_text(text, encoding="utf-8")
    rep = hl.check(text)
    st["checks"]["lexicon_draft"] = {"ok": rep.ok, "detail": f"{len(rep.terms)} terms, about {rep.token_count} tokens",
                                     "errors": rep.errors, "at": now_utc()}
    if previous:
        st["checks"]["lexicon_draft"]["previous"] = previous.name
    set_stage(st, "lexicon-drafted", f"draft at {out.name}" + (f"; previous kept as {previous.name}" if previous else ""))
    usd = estimate_usd(hdir)
    run.notice("done", f"Technology hearing {st['date']} downloaded; keyterm list drafted ({len(rep.terms)} terms). "
                       f"Read and edit {out}, then: hearing_pipeline.py approve {st['slug']} --by <name> --yes"
                       + (f" (transcription about ${usd:.2f})" if usd else ""))


def stage_refetch(run: Run, hdir: Path, st: dict, today: Date, py: str = sys.executable) -> None:
    if st.get("refetched_at") or not st.get("refetch_due") or today.isoformat() < st["refetch_due"]:
        return
    if run.blocked or not run.take_network():
        return
    eid = st.get("tech_event_id") or st["video_event_id"]
    out = hdir / "legistar" / f"{today.isoformat()}-post-hearing"
    rc = run_cmd([py, str(HERE / "fetch_legistar.py"), str(eid), "--out", str(out)])
    if rc == EXIT_BLOCKED:
        run.block(st["slug"], "the post-hearing documents download")
    elif rc == 0:
        ok, d = check_legistar(out, eid, st["date"])
        st["checks"]["legistar_post"] = {"ok": ok, "detail": d, "at": now_utc()}
        st["refetched_at"] = now_utc()
        st.setdefault("history", []).append({"at": now_utc(), "stage": st["stage"], "note": f"post-hearing re-fetch: {d}"})
    else:
        run.notice("failure", f"{st['slug']}: post-hearing re-fetch exited {rc}")


def stage_transcript_watch(run: Run, hdir: Path, st: dict, today: Date, py: str = sys.executable) -> None:
    """After the post-hearing re-fetch, look for the Council's official transcript ("Hearing
    Transcript") once a week until it appears or TRANSCRIPT_WATCH_DAYS pass. Each look lists only
    this hearing's event and its own matters' attachments, paced, and downloads only the transcript.
    The outcome is kept in pipeline.json `official_transcript`."""
    if not st.get("refetched_at"):
        return
    first = (today + timedelta(days=TRANSCRIPT_CHECK_EVERY_DAYS)).isoformat()  # the re-fetch was a look
    ot = st.setdefault("official_transcript", {"status": "watching", "since": today.isoformat(),
                                               "next_check": first, "checks": []})
    if ot["status"] != "watching":
        return
    found = hl.official_transcript_files(hdir, st["date"])
    if found:
        ot |= {"status": "found", "file": str(found[0].relative_to(hdir)), "found_at": now_utc()}
        st.setdefault("history", []).append({"at": now_utc(), "stage": st["stage"],
                                             "note": f"official transcript found: {ot['file']}"})
        run.notice("done", f"Technology hearing {st['date']}: the Council's official transcript is in "
                           f"({ot['file']}); speaker names can be checked against it.")
        return
    if today >= Date.fromisoformat(ot["since"]) + timedelta(days=TRANSCRIPT_WATCH_DAYS):
        ot |= {"status": "gave-up", "gave_up_at": now_utc()}
        st.setdefault("history", []).append({"at": now_utc(), "stage": st["stage"], "note":
                                             f"no official transcript after {TRANSCRIPT_WATCH_DAYS} days; stopped looking"})
        run.notice("done", f"Technology hearing {st['date']}: no official transcript from the Council after "
                           f"{TRANSCRIPT_WATCH_DAYS} days of weekly checks; stopped looking.")
        return
    if today.isoformat() < ot["next_check"] or run.blocked or not run.take_network():
        return
    eid = st.get("tech_event_id") or st["video_event_id"]
    out = hdir / "legistar" / f"{today.isoformat()}-transcript-check"
    rc = run_cmd([py, str(HERE / "fetch_legistar.py"), str(eid), "--transcript-only", "--out", str(out)])
    if rc == EXIT_BLOCKED:
        run.block(st["slug"], "the weekly official-transcript check")
        return
    ot["checks"].append({"on": today.isoformat(), "exit": rc})
    ot["next_check"] = (today + timedelta(days=TRANSCRIPT_CHECK_EVERY_DAYS)).isoformat()
    if rc != 0:
        run.notice("failure", f"{st['slug']}: official-transcript check exited {rc}; next try {ot['next_check']}")
        return
    if hl.official_transcript_files(hdir, st["date"]):
        stage_transcript_watch(run, hdir, st, today, py)  # records it as found


def approval_ok(hdir: Path, st: dict) -> tuple[bool, str]:
    ap = st.get("approval") or {}
    f = hdir / "lexicon.txt"
    if not ap:
        return False, "no approval"
    if not f.is_file():
        return False, "lexicon.txt is missing"
    if sha256(f) != ap.get("sha256"):
        return False, "lexicon.txt changed after it was approved; approve it again"
    return True, "approved"


def stage_transcribe(run: Run, hdir: Path, st: dict, transcriber: Path, py: str) -> None:
    ok, why = approval_ok(hdir, st)
    if not ok:
        set_stage(st, "needs-person", f"transcription refused: {why}")
        run.notice("failure", f"{st['slug']}: transcription refused: {why}")
        return
    outs = [hdir / "deepgram-intermediate.json", hdir / "deepgram-response.json"]
    if any(p.exists() for p in outs):
        set_stage(st, "needs-person", "a Deepgram output already exists; not paying twice")
        run.notice("failure", f"{st['slug']}: a Deepgram output already exists; rename it (*-run1-*) to rerun")
        return
    set_stage(st, "transcribing", f"paid call started, estimate ${estimate_usd(hdir) or 0:.2f}")
    save(hdir, st)  # recorded BEFORE the call: a crash mid-call must not lead to a second paid call
    rc = run_cmd([py, str(transcriber), str(hdir / MP3), "--out", str(outs[0]), "--raw-out", str(outs[1]),
                  "--keyterms-file", str(hdir / "lexicon.txt"), "--no-core"])
    if rc != 0 or not outs[0].is_file():
        set_stage(st, "needs-person", f"transcriber exited {rc}; not retried")
        run.notice("failure", f"{st['slug']}: transcription failed (exit {rc}); not retried. "
                              f"Check {outs[1].name} before any rerun.")
        return
    raw = hdir / f"{st['slug']}-transcript-deepgram-raw.txt"
    rc = run_cmd([sys.executable, str(HERE / "render_deepgram_raw.py"), str(outs[0]), str(raw)])
    ok, d = check_transcript(hdir) if rc == 0 else (False, f"render_deepgram_raw.py exited {rc}")
    st["checks"]["transcript"] = {"ok": ok, "detail": d, "at": now_utc()}
    if not ok:
        set_stage(st, "needs-person", f"transcript checks failed: {d}")
        run.notice("failure", f"{st['slug']}: transcript checks failed: {d}")
        return
    set_stage(st, "transcribed", d)
    run.notice("done", f"Technology hearing {st['date']} transcribed ({d}); ready for speaker naming.")


def stage_drafts(run: Run, hdir: Path, st: dict, db: Path, ai: dict) -> None:
    """Phase 2: AI drafts of names, panels and the clean edit. Tried once; never re-run alone."""
    import hearing_drafts as hd
    if st.get("drafts_attempted_at"):
        return
    st["drafts_attempted_at"] = now_utc()
    save(hdir, st)
    try:
        checks = hd.draft(hdir, st, db, ai["cmd"], ai.get("operator", "unknown"), ai.get("machine", "unknown"))
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
        set_stage(st, "needs-person", f"AI drafts stopped: {type(e).__name__}: {e}")
        run.notice("failure", f"{st['slug']}: AI drafts stopped: {e}")
        return
    hd.write_review(hdir, st, checks)
    st["checks"]["drafts"] = {k: {"ok": v["ok"], "errors": len(v["errors"]), "warnings": len(v["warnings"])}
                              for k, v in checks.items()}
    review = hdir / "drafts" / "REVIEW.md"
    if hd.all_ok(checks):
        n = len((checks.get("names") or {}).get("errors", []))
        set_stage(st, "drafts-ready", f"AI drafts passed their structural checks; {n} names need a source")
        run.notice("done", f"Technology hearing {st['date']}: AI drafts of names, panels and the clean edit are "
                           f"ready for review ({n} names need a source). Start with {review}")
    else:
        bad = [k for k in hd.STRUCTURAL if not (checks.get(k) or {}).get("ok")]
        set_stage(st, "needs-person", f"AI drafts failed checks: {', '.join(bad)}")
        run.notice("failure", f"{st['slug']}: AI drafts failed checks ({', '.join(bad)}); see {review}")


NAMES_FINAL = ("agree", "pr-opened", "branch-exists", "committed", "failed")


def stage_names_recheck(run: Run, hdir: Path, st: dict, today: Date, names: dict) -> None:
    """Once the official transcript is in and the hearing is published, compare every published
    speaker name with it and open a correction pull request for any misspelling (hearing_names.py).
    Done once; a hearing not yet published is tried again on later runs."""
    if (st.get("official_transcript") or {}).get("status") != "found":
        return
    if (st.get("names_recheck") or {}).get("status") in NAMES_FINAL:
        return
    import hearing_names as hn
    try:
        res = hn.correct(hdir, st, today.isoformat(), names["repo"], names.get("gh", "gh"),
                         fetch=not names.get("fetched"))
        names["fetched"] = True  # one `git fetch` per run
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        res = {"status": "failed", "errors": [f"{type(e).__name__}: {e}"]}
    if res["status"] in ("not-published", "no-official-transcript"):
        return
    st["names_recheck"] = res | {"at": now_utc()}
    fixes = ", ".join(f"{a} -> {b}" for a, b in res.get("fix", []))
    if res["status"] == "agree":
        run.notice("done", f"Technology hearing {st['date']}: every published speaker name agrees with the "
                           f"Council's official transcript" + (f"; not in it: {', '.join(res['not_found'])}"
                                                               if res.get("not_found") else ""))
    elif res["status"] == "pr-opened":
        run.notice("done", f"Technology hearing {st['date']}: name correction PR opened ({fixes}): {res.get('pr', '')}")
    elif res["status"] == "failed":
        run.notice("failure", f"{st['slug']}: name recheck stopped ({'; '.join(res.get('errors', []))[:300]}); "
                              f"fixes found: {fixes or 'none'}")
    else:
        run.notice("done", f"{st['slug']}: name recheck {res['status']} ({fixes}) on {res.get('branch', '')}")


def advance(run: Run, hdir: Path, db: Path, today: Date, transcriber: Path | None, transcriber_py: str,
            ai: dict | None = None, names: dict | None = None) -> None:
    st = load(hdir)
    try:
        if st["stage"] == "queued" and stage_fetch(run, hdir, st):
            stage_lexicon(run, hdir, st, db)
        elif st["stage"] == "fetched":
            stage_lexicon(run, hdir, st, db)
        if st["stage"] == "approved" and transcriber:
            stage_transcribe(run, hdir, st, transcriber, transcriber_py)
        if st["stage"] == "transcribed" and ai and ai.get("cmd"):
            stage_drafts(run, hdir, st, db, ai)
        elif st["stage"] == "transcribing":
            set_stage(st, "needs-person", "found mid-transcription from an earlier run; not retried")
            run.notice("failure", f"{st['slug']}: an earlier transcription did not finish; not retried")
        if st["stage"] not in ("queued",):
            stage_refetch(run, hdir, st, today)
            stage_transcript_watch(run, hdir, st, today)
            if names:
                stage_names_recheck(run, hdir, st, today, names)
    finally:
        save(hdir, st)


# ---- commands --------------------------------------------------------------------------------
def cmd_run(a) -> int:
    root, today = a.root, Date.today()
    root.mkdir(parents=True, exist_ok=True)
    run = Run(root, network=not a.no_network)
    if run.blocked:
        run.notice("failure", f"downloads still paused since {run.blocked['at']} ({run.blocked['what']} for "
                              f"{run.blocked['slug']}); run `hearing_pipeline.py unblock` after checking")
    new = []
    try:
        hearings = wh.find(a.db, a.since)
    except FileNotFoundError as e:
        run.notice("failure", str(e))
        hearings = []
    for h in sorted(hearings, key=lambda h: h.date, reverse=True):  # newest first
        if h.is_new and h.date < today.isoformat():
            hdir = queue(root, h)
            if hdir:
                new.append(h.slug)
    names = None if a.no_names_pr or a.no_network else {"repo": a.repo, "gh": a.gh}
    for slug, hdir in sorted(known(root).items(), key=lambda kv: kv[0], reverse=True):
        advance(run, hdir, a.db, today, a.transcriber, a.transcriber_python,
                {"cmd": a.ai_cmd, "operator": a.operator, "machine": a.machine} if a.ai_cmd else None, names)
    summary = {"at": now_utc(), "queued": new, "notices": run.notices,
               "stages": {s: load(d)["stage"] for s, d in known(root).items()},
               "blocked": run.blocked}
    (root / LAST_RUN).write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"queued": new, "stages": summary["stages"], "notices": len(run.notices)}))
    return 1 if any(n["kind"] == "failure" for n in run.notices) else 0


def find_hearing(root: Path, key: str) -> Path:
    for slug, hdir in known(root).items():
        if key == slug or (key.isdigit() and int(key) in load(hdir).get("event_ids", [])):
            return hdir
    sys.exit(f"ERROR: no queued hearing {key!r} under {root}; `run --no-network` queues new ones")


def cmd_fetch(a) -> int:
    hdir = find_hearing(a.root, a.hearing)
    run = Run(a.root)
    st = load(hdir)
    if st["stage"] != "queued":
        print(f"{st['slug']} is at stage {st['stage']}; nothing to fetch", file=sys.stderr)
        return 0
    try:
        if stage_fetch(run, hdir, st):
            stage_lexicon(run, hdir, st, a.db)
    finally:
        save(hdir, st)
    print(json.dumps({"slug": st["slug"], "stage": st["stage"], "notices": run.notices}, indent=2))
    return 0 if st["stage"] == "lexicon-drafted" else 1


def cmd_approve(a) -> int:
    hdir = find_hearing(a.root, a.hearing)
    st = load(hdir)
    if st["stage"] not in ("lexicon-drafted", "approved", "needs-person"):
        sys.exit(f"ERROR: {st['slug']} is at stage {st['stage']}; approve needs a drafted keyterm list")
    if (hdir / "deepgram-intermediate.json").exists():
        sys.exit("ERROR: already transcribed; approving again would not start a new run")
    src = a.file or hdir / "lexicon-draft.txt"
    text = src.read_text(encoding="utf-8")
    sources = hl.read_sources(hdir)
    names = [n for n, _ in hl.roster(a.db, st["committees"], st["date"])] if a.db.is_file() else []
    rep = hl.check(text, sources.all_text(), names, hl.parse_deny(a.deny_file) if a.deny_file else None)
    for w in rep.warnings:
        print(f"warning: {w}", file=sys.stderr)
    if not rep.ok:
        for e in rep.errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    usd = estimate_usd(hdir)
    print(f"{st['slug']}: {len(rep.terms)} terms, about {rep.token_count} tokens. "
          f"Transcription will cost about ${usd or 0:.2f} (estimate).", file=sys.stderr)
    if not a.yes:
        print("Not approved: add --yes to approve this list and the paid transcription.", file=sys.stderr)
        return 2
    dest = hdir / "lexicon.txt"
    if src.resolve() != dest.resolve():
        dest.write_text(text, encoding="utf-8")
    st["approval"] = {"sha256": sha256(dest), "by": a.by, "at": now_utc(), "terms": len(rep.terms),
                      "estimate_usd": usd, "from": src.name}
    set_stage(st, "approved", f"keyterm list approved by {a.by}")
    save(hdir, st)
    print(f"approved {dest} (sha256 {st['approval']['sha256'][:12]}…). The next scheduled run transcribes it.")
    return 0


REDRAFT_STAGES = ("fetched", "lexicon-drafted", "needs-person")


def cmd_redraft(a) -> int:
    """Draft the keyterm list again (after a change to hearing_lexicon.py or new documents),
    keeping the previous draft beside it. Never touches an approved list."""
    hdir = find_hearing(a.root, a.hearing)
    st = load(hdir)
    if st["stage"] not in REDRAFT_STAGES or st.get("approval"):
        sys.exit(f"ERROR: {st['slug']} is at stage {st['stage']}"
                 + (" with an approved list" if st.get("approval") else "")
                 + f"; redraft works at {', '.join(REDRAFT_STAGES)} before approval")
    if not (hdir / "legistar").is_dir():
        sys.exit(f"ERROR: {st['slug']} has no legistar/ folder; fetch it first")
    run = Run(a.root, network=False)
    prev = keep_previous(hdir / "lexicon-draft.txt")
    stage_lexicon(run, hdir, st, a.db, prev)
    save(hdir, st)
    print(json.dumps({"slug": st["slug"], "draft": str(hdir / "lexicon-draft.txt"),
                      "previous": str(prev) if prev else None, "check": st["checks"]["lexicon_draft"]["detail"]}))
    return 0 if st["checks"]["lexicon_draft"]["ok"] else 1


def cmd_status(a) -> int:
    dirs = [find_hearing(a.root, a.hearing)] if a.hearing else list(known(a.root).values())
    b = blocked_reason(a.root)
    if b:
        print(f"BLOCKED since {b['at']}: {b['what']} for {b['slug']}")
    for hdir in dirs:
        st = load(hdir)
        last = (st.get("history") or [{}])[-1]
        print(f"{st['slug']:<55} {st['stage']:<16} {last.get('at', '')}  {last.get('note', '')}")
    return 0


def cmd_unblock(a) -> int:
    f = a.root / BLOCK_FILE
    if not f.is_file():
        print("not blocked")
        return 0
    info = json.loads(f.read_text(encoding="utf-8"))
    log = a.root / ".pipeline-blocks.log"
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(info | {"unblocked_by": a.by, "unblocked_at": now_utc()}) + "\n")
    f.unlink()
    print(f"unblocked (was: {info['what']} for {info['slug']} at {info['at']}); recorded in {log.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("HEARINGS_RAW_ROOT") or DEFAULT_ROOT),
                    help="raw hearing folders (default $HEARINGS_RAW_ROOT or ~/Movies/BetaNYC/council-hearings)")
    ap.add_argument("--db", type=Path, default=wh.default_db(), help="Legistar index (default $LEGISTAR_DB_PATH)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="find new hearings and advance every hearing")
    r.add_argument("--since", default=wh.DEFAULT_SINCE)
    r.add_argument("--no-network", action="store_true", help="queue and draft only; no downloads")
    r.add_argument("--transcriber", type=Path,
                   help="path to BetaNYC's workspace deepgram_transcribe.py; without it, approved hearings wait")
    r.add_argument("--transcriber-python", default=sys.executable,
                   help="Python that runs the transcriber (it needs the Deepgram SDK)")
    r.add_argument("--ai-cmd", help="AI command for the phase 2 drafts (prompt on stdin), e.g. 'claude -p ...'; "
                                    "without it, transcribed hearings wait for a person")
    r.add_argument("--operator", default=os.environ.get("HEARINGS_OPERATOR", "unknown"),
                   help="who runs this, written into the AI prompts")
    r.add_argument("--machine", default=os.environ.get("HEARINGS_MACHINE", "unknown"))
    r.add_argument("--repo", type=Path, default=HERE.parent,
                   help="hearings-transcripts checkout whose origin/main is published (default: this one); "
                        "name corrections branch from it in their own worktree")
    r.add_argument("--gh", default="gh", help="GitHub CLI used to open a name-correction pull request")
    r.add_argument("--no-names-pr", action="store_true",
                   help="do not compare published names with the official transcript or open a PR")
    f = sub.add_parser("fetch", help="download and check one queued hearing now")
    f.add_argument("hearing", help="slug or Legistar event id")
    p = sub.add_parser("approve", help="approve a hearing's keyterm list, and so its paid transcription")
    p.add_argument("hearing")
    p.add_argument("--by", required=True, help="who approves")
    p.add_argument("--yes", action="store_true", help="confirm: this approves spending on transcription")
    p.add_argument("--file", type=Path, help="list to approve (default lexicon-draft.txt)")
    p.add_argument("--deny-file", type=Path, help="names never to send (one per line)")
    rd = sub.add_parser("redraft", help="draft a hearing's keyterm list again, keeping the previous draft")
    rd.add_argument("hearing")
    s = sub.add_parser("status")
    s.add_argument("hearing", nargs="?")
    u = sub.add_parser("unblock", help="allow downloads again after a 403 or 429")
    u.add_argument("--by", required=True)
    a = ap.parse_args(argv)
    return {"run": cmd_run, "fetch": cmd_fetch, "approve": cmd_approve, "redraft": cmd_redraft,
            "status": cmd_status, "unblock": cmd_unblock}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
