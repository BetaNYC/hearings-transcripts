#!/usr/bin/env python3
"""AI drafts of a hearing's speaker names, panels and clean edit, each checked automatically.

Python 3.11 to 3.15, standard library only. The AI itself is a command passed in (`--ai-cmd`,
for example BetaNYC's `claude -p ...`); this script only prepares its inputs, runs it with a
prompt on standard input, and checks what it wrote. Nothing here is published or committed: every
output goes to `<hearing dir>/drafts/`, and a person reviews it before stage 6 (the build).

    python3 scripts/hearing_drafts.py prepare <hearing dir> [--operator NAME --machine NAME]
    python3 scripts/hearing_drafts.py draft   <hearing dir> --ai-cmd "<command>"
    python3 scripts/hearing_drafts.py check   <hearing dir>

`<hearing dir>` is a folder made by `hearing_pipeline.py` (`pipeline.json`, `media.json`,
`legistar/`, captions and `deepgram-intermediate.json`). Prompts are filled from
`docs/prompts/speaker-naming.md`, `panels.md` and `clean-verbatim.md`, with every placeholder
taken from that hearing's own files and the local Legistar index; a placeholder left empty is an
error, never a guess.

The automatic checks (`check`), each written to `drafts/checks.json` and summed up in
`drafts/REVIEW.md`:

- **speaker labels**: one label per turn, `i` equal to its position, confidence high, medium or
  low, a name, evidence, and a role `build_hearing.py` has a category rule for;
- **names traceable**: every name other than "Unidentified ..." is found in this hearing's sources
  (Legistar roster, the Council's documents including its official transcript and testimony when
  posted, the captions, the transcript). Found whole: pass. Only its words found separately: flagged
  for a person. Not found: fail;
- **panels**: the same checks `build_hearing.py --panels` makes, and every member is a labeled name;
- **named transcript**: one turn per label, each `[HH:MM:SS] Name:` prefix exactly what the build
  will expect from the timings and labels;
- **clean edit**: `validate_clean.py`'s checks (same turns, identical prefixes), turns cut by
  more than 40% listed, and every capitalized word the edit added checked against the sources.

Passing these checks makes a draft ready for a person, not ready to publish. Names, affiliations
and meaning-changing edits still go through `docs/PIPELINE.md` stage 8.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import build_hearing as bh  # noqa: E402
import hearing_lexicon as hl  # noqa: E402
import validate_clean as vc  # noqa: E402

PROMPTS = REPO / "docs" / "prompts"
CHUNK_SEC = 2.5 * 3600
CLEAN_PART_TURNS = 120
AI_TIMEOUT_SEC = 3 * 3600
PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\b[^}]*\}\}")
GENERIC_NAMES = {"committee counsel", "sergeant-at-arms", "speaker", "chair", "moderator", "clerk"}


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- prompt templates -----------------------------------------------------------------------
def template(name: str) -> str:
    """The prompt between the first and second `---` lines of docs/prompts/<name>."""
    parts = re.split(r"^---\s*$", (PROMPTS / name).read_text(encoding="utf-8"), flags=re.M)
    if len(parts) < 2:
        raise ValueError(f"{name}: no prompt between --- lines")
    return parts[1].strip() + "\n"


def fill(text: str, values: dict[str, str]) -> str:
    used = {m.group(1) for m in PLACEHOLDER.finditer(text)}
    bad = sorted(k for k in used if not str(values.get(k, "")).strip())
    if bad:
        raise ValueError(f"placeholders without a value from the hearing's sources: {bad}")
    return PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)


# ---- turns ----------------------------------------------------------------------------------
def load_turns(hdir: Path) -> list[dict]:
    dg = json.loads((hdir / "deepgram-intermediate.json").read_text(encoding="utf-8"))
    turns = bh.merge_turns(dg["segments"])
    for i, t in enumerate(turns):
        t["i"] = i
        t["text"] = " ".join(s["text"] for s in t["segments"])
    return turns


def turn_line(t: dict) -> str:
    return f"#{t['i']} [{bh.hms(t['start'])}] S{t['cluster']}: {t['text']}"


def split_chunks(turns: list[dict], max_sec: float = CHUNK_SEC) -> list[list[dict]]:
    """Consecutive turns, a new chunk every `max_sec` of video time."""
    out: list[list[dict]] = []
    for t in turns:
        if not out or t["start"] - out[-1][0]["start"] >= max_sec:
            out.append([])
        out[-1].append(t)
    return out


def named_line(t: dict, label: dict) -> str:
    return f"[{bh.hms(t['start'])}] {bh.display_name(label['name'], label['role'], label['confidence'])}: {t['text']}"


def named_transcript(turns: list[dict], labels: list[dict]) -> str:
    return "".join(named_line(t, lab) + "\n\n" for t, lab in zip(turns, labels))


# ---- sources --------------------------------------------------------------------------------
def source_texts(hdir: Path, st: dict, db: Path | None) -> dict[str, str]:
    """{label: text} for every source a name may be traced to."""
    src = hl.read_sources(hdir).texts
    raw = next(iter(sorted(hdir.glob("*-transcript-deepgram-raw.txt"))), None)
    if raw:
        src[raw.name] = raw.read_text(encoding="utf-8")
    if db and db.is_file():
        src["Legistar roster"] = "\n".join(n for n, _ in hl.roster(db, st.get("committees", []), st["date"]))
        src["Legistar Council Members"] = "\n".join(hl.council_members(db, st["date"]))
    return src


def trace(name: str, sources: dict[str, str], _folded: dict | None = None) -> tuple[str, str]:
    """('found', where) | ('parts', where) | ('missing', '') for a person's name."""
    folded = _folded or {k: hl.fold(v) for k, v in sources.items()}
    n = hl.fold(hl.drop_initials(name))
    for label, text in folded.items():
        if n and re.search(rf"(?<![a-z]){re.escape(n)}(?![a-z])", text):
            return "found", label
    words = [w for w in re.findall(r"[a-z][a-z'\-]+", n) if len(w) >= 3]
    hits = [label for label, text in folded.items()
            if words and all(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words)]
    if hits:
        return "parts", hits[0]
    return "missing", ""


def is_person(name: str, role: str) -> bool:
    n = name.strip().lower()
    return bool(n) and not n.startswith("unidentified") and n not in GENERIC_NAMES and name != role


# ---- checks ---------------------------------------------------------------------------------
def result(errors: list[str], warnings: list[str] | None = None, **extra) -> dict:
    return {"ok": not errors, "errors": errors, "warnings": warnings or [], **extra, "at": now_utc()}


def check_labels(labels: object, n_turns: int) -> dict:
    errors = []
    if not isinstance(labels, list):
        return result(["speaker labels are not a JSON list"])
    if len(labels) != n_turns:
        errors.append(f"{len(labels)} labels for {n_turns} turns")
    for pos, lab in enumerate(labels):
        if not isinstance(lab, dict):
            errors.append(f"label {pos} is not an object")
            continue
        if lab.get("i") != pos:
            errors.append(f"label at position {pos} has i={lab.get('i')!r}")
        if lab.get("confidence") not in bh.VALID_CONFIDENCE:
            errors.append(f"turn {pos}: confidence {lab.get('confidence')!r}")
        if not str(lab.get("name") or "").strip():
            errors.append(f"turn {pos}: no name")
        if not str(lab.get("evidence") or "").strip():
            errors.append(f"turn {pos}: no evidence")
        try:
            bh.categorize(str(lab.get("name") or ""), str(lab.get("role") or ""))
        except ValueError as e:
            errors.append(f"turn {pos}: {e}")
        if len(errors) > 25:
            errors.append("... more")
            break
    conf = {c: sum(1 for x in labels if isinstance(x, dict) and x.get("confidence") == c) for c in bh.VALID_CONFIDENCE}
    return result(errors, counts=conf)


def check_names(labels: list[dict], sources: dict[str, str]) -> dict:
    folded = {k: hl.fold(v) for k, v in sources.items()}
    errors, warnings, found = [], [], {}
    for name, role in sorted({(x.get("name", ""), x.get("role", "")) for x in labels if isinstance(x, dict)}):
        if not is_person(name, role):
            continue
        how, where = trace(name, sources, folded)
        found[name] = {"trace": how, "where": where}
        if how == "missing":
            errors.append(f"{name!r} ({role}) is in none of this hearing's sources")
        elif how == "parts":
            warnings.append(f"{name!r}: only its words separately, in {where}; check the spelling")
    return result(errors, warnings, names=found)


def check_panels(panels: object, n_turns: int, labels: list[dict]) -> dict:
    if not isinstance(panels, list):
        return result(["panels are not a JSON list"])
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            bh.check_panels(panels, n_turns)
    except SystemExit:
        msg = buf.getvalue().strip().rsplit("msg=", 1)[-1]
        return result([f"build_hearing.py would stop: {msg}"])
    names = {x.get("name") for x in labels if isinstance(x, dict)}
    errors = [f"panel {p['panel_id']}: member {m['name']!r} is not a labeled speaker"
              for p in panels for m in p["members"] if m["name"] not in names]
    covered = sum(len(p["turn_ids"]) for p in panels)
    return result(errors, [] if covered else ["no turn is in any panel"], panels=len(panels), turns_covered=covered)


def check_named(text: str, turns: list[dict], labels: list[dict]) -> dict:
    try:
        got = bh.parse_transcript_text(text)
    except ValueError as e:
        return result([str(e)])
    if len(got) != len(turns):
        return result([f"{len(got)} turns, expected {len(turns)}"])
    bad = []
    for (h, rest), t, lab in zip(got, turns, labels):
        want = bh.display_name(lab["name"], lab["role"], lab["confidence"]) + ": "
        if h != bh.hms(t["start"]) or not rest.startswith(want):
            bad.append(f"turn {t['i']}: [{h}] {rest[:40]!r}, expected [{bh.hms(t['start'])}] {want!r}")
    return result(bad[:20])


def check_clean(unedited: str, clean: str, sources: dict[str, str]) -> dict:
    try:
        a, b = vc.turns_of(unedited), vc.turns_of(clean)
    except ValueError as e:
        return result([str(e)])
    r = vc.compare(a, b)
    errors = []
    if not r["ok"]:
        errors.append(f"turns in {r['turns_in']}, out {r['turns_out']}, {len(r['mismatches'])} prefix mismatches")
    added, _removed, where = vc.name_changes(a, b)
    hay = hl.fold("\n".join(sources.values()))

    def traced(token: str) -> bool:
        # "Grok-generated" and "SpaceX's" are traced through their parts.
        parts = [w for w in re.split(r"[-'’]", hl.fold(token)) if len(w) >= 3]
        return all(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", hay) for w in parts)

    untraced = sorted(k for k in added if not traced(k))
    warnings = [f"turn cut by more than 40%: {s}" for s in r["short"][:20]]
    warnings += [f"edit added {k!r} (at {', '.join(where['+' + k][:3])}), which no source has" for k in untraced]
    return result(errors, warnings, length_ratio=round(r["ratio"], 3), changed=r["changed"],
                  names_added=sorted(added))


# ---- the AI step ------------------------------------------------------------------------------
def run_ai(ai_cmd: str, prompt: str, cwd: Path, log: Path) -> int:
    """Run the AI command once with the prompt on standard input. Output is logged, not parsed."""
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(f"\n===== {now_utc()} $ {ai_cmd}\n")
        fh.flush()
        try:
            r = subprocess.run(shlex.split(ai_cmd), input=prompt, text=True, cwd=cwd, stdout=fh,
                               stderr=subprocess.STDOUT, timeout=AI_TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            fh.write("TIMEOUT\n")
            return 124
    return r.returncode


# ---- prepare and draft ----------------------------------------------------------------------
def hearing_values(hdir: Path, st: dict, db: Path | None, operator: str, machine: str) -> dict[str, str]:
    others = [c for c in st.get("committees", []) if c != "Committee on Technology"]
    body = "Committee on Technology" + (f" (jointly with the {', the '.join(others)})" if others else "")
    media = json.loads((hdir / "media.json").read_text(encoding="utf-8"))
    sec = max((f.get("duration_sec") or 0) for f in media.get("files", []))
    roster = hl.roster(db, st.get("committees", []), st["date"]) if db and db.is_file() else []
    chairs = [f"{n} ({why.split(',')[1].strip()})" for n, why in roster if "CHAIR" in why.upper()]
    speaker = [n for n, why in roster if "The Speaker" in why]
    docs = sorted(str(p.relative_to(hdir)) for p in (hdir / "legistar").rglob("*") if p.is_file()
                  and p.suffix.lower() in (".pdf", ".docx"))
    vtt = next(iter(sorted(hdir.glob("*.vtt"))), None)
    return {
        "BODY": body, "TITLE": st.get("topic") or "(no title in Legistar)", "DATE": st["date"],
        "DURATION": f"{int(sec // 3600)}:{int(sec % 3600 // 60):02d}:{int(sec % 60):02d}",
        "OPERATOR": operator, "MACHINE": machine,
        "CAPTIONS_PATH": str(vtt) if vtt else "(no captions file; there is no second source)",
        "CHAIRS": "Chairs on the hearing date, from Legistar OfficeRecords: " + "; ".join(chairs)
                  + (f". The Speaker is {speaker[0]}." if speaker else "."),
        "ROSTER": ", ".join(n for n, _ in roster),
        "WITNESSES": "read them from the Council's documents for this hearing, in " + str(hdir / "legistar")
                     + ": " + ", ".join(docs) + ". The committee report usually names invited witnesses; a "
                     "'hearing-transcript' file is the Council's official transcript, a second source for names "
                     "but not for who spoke",
        "EVIDENCE_NOTES": "There are no on-screen name notes in this file.",
        "KNOWN_GARBLES": "none recorded for this hearing yet; use the roster and the captions",
    }


def prepare(hdir: Path, st: dict, db: Path | None, operator: str, machine: str) -> list[Path]:
    d = hdir / "drafts"
    d.mkdir(exist_ok=True)
    turns = load_turns(hdir)
    (d / "turns.txt").write_text("\n".join(turn_line(t) for t in turns) + "\n", encoding="utf-8")
    base = hearing_values(hdir, st, db, operator, machine)
    prompts = []
    chunks = split_chunks(turns)
    for k, chunk in enumerate(chunks, 1):
        cpath = d / f"naming-chunk-{k:02d}.txt"
        cpath.write_text("\n".join(turn_line(t) for t in chunk) + "\n", encoding="utf-8")
        note = (f" (part {k} of {len(chunks)}, video time {bh.hms(chunk[0]['start'])} to "
                f"{bh.hms(chunk[-1]['end'])}{'; it starts mid-hearing' if k > 1 else ''})")
        values = base | {"CHUNK_PATH": str(cpath), "CHUNK_NOTE": note,
                         "OUTPUT_PATH": str(d / f"naming-chunk-{k:02d}.json")}
        p = d / f"prompt-naming-{k:02d}.md"
        p.write_text(fill(template("speaker-naming.md"), values), encoding="utf-8")
        prompts.append(p)
    return prompts


def merge_naming(d: Path) -> list[dict]:
    labels = []
    for f in sorted(d.glob("naming-chunk-*.json")):
        labels += json.loads(f.read_text(encoding="utf-8"))
    return sorted(labels, key=lambda x: x.get("i", -1) if isinstance(x, dict) else -1)


def run_checks(hdir: Path, st: dict, db: Path | None) -> dict:
    d = hdir / "drafts"
    turns = load_turns(hdir)
    sources = source_texts(hdir, st, db)
    out: dict[str, dict] = {}
    lab_f = d / "speaker-labels.json"
    labels = json.loads(lab_f.read_text(encoding="utf-8")) if lab_f.is_file() else None
    if labels is None:
        out["speaker_labels"] = result(["no draft yet"])
        return out
    out["speaker_labels"] = check_labels(labels, len(turns))
    if not out["speaker_labels"]["ok"]:
        return out
    out["names"] = check_names(labels, sources)
    named = d / f"{st['slug']}-transcript.txt"
    if named.is_file():
        out["named_transcript"] = check_named(named.read_text(encoding="utf-8"), turns, labels)
    pan = d / "panels.json"
    if pan.is_file():
        try:
            out["panels"] = check_panels(json.loads(pan.read_text(encoding="utf-8")), len(turns), labels)
        except json.JSONDecodeError as e:
            out["panels"] = result([f"panels.json does not parse: {e}"])
    clean = d / f"{st['slug']}-transcript-clean.txt"
    if clean.is_file() and named.is_file():
        out["clean"] = check_clean(named.read_text(encoding="utf-8"), clean.read_text(encoding="utf-8"), sources)
    return out


def write_review(hdir: Path, st: dict, checks: dict) -> Path:
    d = hdir / "drafts"
    lines = [f"# Drafts for review: {st['slug']}", "",
             f"Checked {now_utc()} by `scripts/hearing_drafts.py check`. These are AI drafts. Passing the "
             "checks means they are ready for a person to review, not ready to publish: names, affiliations "
             "and meaning-changing edits still go through `docs/PIPELINE.md` stage 8.", "",
             ]
    names = checks.get("names") or {}
    if names.get("errors"):
        lines += [f"**{len(names['errors'])} names need a source before publishing.** They are in none of this "
                  "hearing's documents, captions, transcript or the Legistar rosters. Check each against a video "
                  "frame, testimony or the organization's own pages, and never publish an inferred affiliation "
                  "for a private person (stage 8b).", ""]
    lines += ["| Check | Result | Detail |", "|---|---|---|"]
    for name, r in checks.items():
        detail = "; ".join(r["errors"][:3] or r["warnings"][:3]) or ""
        lines.append(f"| {name} | {'pass' if r['ok'] else 'FAIL'}{' (flags)' if r['ok'] and r['warnings'] else ''} "
                     f"| {detail.replace('|', '/')} |")
    for name, r in checks.items():
        if r["errors"] or r["warnings"]:
            lines += ["", f"## {name}", ""] + [f"- FAIL: {e}" for e in r["errors"]] + [f"- check: {w}" for w in r["warnings"]]
    p = d / "REVIEW.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (d / "checks.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def clean_parts(named: str, d: Path, values: dict[str, str]) -> list[tuple[Path, Path, Path]]:
    """Split the named transcript into parts of CLEAN_PART_TURNS turns; one prompt per part."""
    blocks = [b for b in re.split(r"\n\s*\n", named) if b.strip()]
    parts = [blocks[i:i + CLEAN_PART_TURNS] for i in range(0, len(blocks), CLEAN_PART_TURNS)]
    out = []
    for k, part in enumerate(parts, 1):
        inp, outp = d / f"clean-part-{k:02d}-in.txt", d / f"clean-part-{k:02d}-out.txt"
        inp.write_text("\n\n".join(part) + "\n\n", encoding="utf-8")
        v = values | {"N": str(k), "PARTS": str(len(parts)), "INPUT_PATH": str(inp), "OUTPUT_PATH": str(outp),
                      "TERMS": "the organizations, agencies, laws and bill numbers in the Council's documents for "
                               "this hearing, in " + str(d.parent / "legistar"),
                      "WITNESS_SPELLINGS": "as the speaker labels give them; they come from the sources listed there"}
        p = d / f"prompt-clean-{k:02d}.md"
        p.write_text(fill(template("clean-verbatim.md"), v), encoding="utf-8")
        out.append((p, inp, outp))
    return out


def draft(hdir: Path, st: dict, db: Path | None, ai_cmd: str, operator: str, machine: str) -> dict:
    """Run every AI step whose output is missing, once each, checking as it goes."""
    d = hdir / "drafts"
    log = d / "ai.log"
    prompts = prepare(hdir, st, db, operator, machine)
    turns = load_turns(hdir)
    values = hearing_values(hdir, st, db, operator, machine)
    labels_f = d / "speaker-labels.json"
    if not labels_f.is_file():
        for k, p in enumerate(prompts, 1):
            if not (d / f"naming-chunk-{k:02d}.json").is_file():
                run_ai(ai_cmd, p.read_text(encoding="utf-8"), REPO, log)
        missing = [f"naming-chunk-{k:02d}.json" for k in range(1, len(prompts) + 1)
                   if not (d / f"naming-chunk-{k:02d}.json").is_file()]
        if missing:
            return {"speaker_labels": result([f"the AI wrote no {', '.join(missing)}; see {log.name}"])}
        try:
            labels = merge_naming(d)
        except (json.JSONDecodeError, OSError) as e:
            return {"speaker_labels": result([f"a naming chunk does not parse: {e}"])}
        labels_f.write_text(json.dumps(labels, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    labels = json.loads(labels_f.read_text(encoding="utf-8"))
    first = check_labels(labels, len(turns))
    if not first["ok"]:
        return {"speaker_labels": first}
    named = d / f"{st['slug']}-transcript.txt"
    named.write_text(named_transcript(turns, labels), encoding="utf-8")
    if not (d / "panels.json").is_file():
        listing = d / "panels-turns.txt"
        listing.write_text("\n".join(f"#{t['i']} [{bh.hms(t['start'])}] {lab['name']} ({lab['role']}): {t['text'][:120]}"
                                     for t, lab in zip(turns, labels)) + "\n", encoding="utf-8")
        p = fill(template("panels.md"), values | {"TURNS_PATH": str(listing), "OUTPUT_PATH": str(d / "panels.json")})
        (d / "prompt-panels.md").write_text(p, encoding="utf-8")
        run_ai(ai_cmd, p, REPO, log)
    clean = d / f"{st['slug']}-transcript-clean.txt"
    if not clean.is_file():
        parts = clean_parts(named.read_text(encoding="utf-8"), d, values)
        for p, _inp, outp in parts:
            if not outp.is_file():
                run_ai(ai_cmd, p.read_text(encoding="utf-8"), REPO, log)
        if all(o.is_file() for _, _, o in parts):
            clean.write_text("".join(o.read_text(encoding="utf-8").rstrip("\n") + "\n\n" for _, _, o in parts),
                             encoding="utf-8")
    checks = run_checks(hdir, st, db)
    write_review(hdir, st, checks)
    return checks


STRUCTURAL = ("speaker_labels", "named_transcript", "panels", "clean")


def all_ok(checks: dict) -> bool:
    """Every draft exists and passes its structural checks.

    The names check is reported, not required: a name read from a video frame (a Zoom tile, a
    banner) is in none of the text sources, so a failed name means "a person must confirm this
    name", which `REVIEW.md` lists first. It never means the draft can skip review."""
    return all(k in checks and checks[k]["ok"] for k in STRUCTURAL)


def main(argv: list[str] | None = None) -> int:
    import os
    import watch_hearings as wh
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, default=wh.default_db())
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "draft", "check"):
        p = sub.add_parser(name)
        p.add_argument("hearing_dir", type=Path)
        p.add_argument("--operator", default=os.environ.get("HEARINGS_OPERATOR", "unknown"))
        p.add_argument("--machine", default=os.environ.get("HEARINGS_MACHINE", "unknown"))
    sub.choices["draft"].add_argument("--ai-cmd", required=True, help="AI command; the prompt goes to its stdin")
    a = ap.parse_args(argv)
    st = json.loads((a.hearing_dir / "pipeline.json").read_text(encoding="utf-8"))
    if a.cmd == "prepare":
        for p in prepare(a.hearing_dir, st, a.db, a.operator, a.machine):
            print(p)
        return 0
    if a.cmd == "draft":
        checks = draft(a.hearing_dir, st, a.db, a.ai_cmd, a.operator, a.machine)
    else:
        checks = run_checks(a.hearing_dir, st, a.db)
        write_review(a.hearing_dir, st, checks)
    for name, r in checks.items():
        print(f"{name:<18} {'pass' if r['ok'] else 'FAIL'}  {'; '.join(r['errors'][:2])}")
    return 0 if all_ok(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
