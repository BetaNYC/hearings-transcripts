#!/usr/bin/env python3
"""Check a published hearing's speaker names against the Council's official transcript, and
open a correction pull request when one is misspelled.

Python 3.11 to 3.15, standard library only (plus `pdftotext`, `git` and `gh`).

    python3 scripts/hearing_names.py check   <hearing dir> [--repo DIR]
    python3 scripts/hearing_names.py correct <hearing dir> [--repo DIR] [--gh gh] [--no-pr]

`<hearing dir>` is the raw folder `hearing_pipeline.py` keeps (`pipeline.json`, `legistar/`). The
published hearing is read from the repository's `origin/main` (`council/<slug>/`), never from a
local checkout, so the check sees what readers see.

What `check` does: every person in the published `speakers.csv` and `transcript/turns.csv` is
looked up in the official transcript. A name found there (ignoring case and accents) agrees. A
name not found, which matches exactly one official speaker (`hearing_lexicon.match_name`: same
first name and a close surname, and so on), is a misspelling: the pair is the fix. A name that
matches nobody is listed for a person and never changed.

What `correct` does with the fixes, on a new branch `correction/<slug>-names-<date>` in its own
git worktree beside the repository (no other checkout is touched):

- replaces each old name with the official spelling in the published hearing's files: the
  speaker fields of `speakers.csv`, `turns.csv` and `turns.json`; the speaker prefix of
  `transcript.txt` (its words are the machine record and stay as heard); the prefix and the
  words of `transcript-clean.txt`, and so `text_clean`; and every other text file of the hearing
  (README, `hearing.json`, panels, captions, word clouds, Q&A page), the site index and the
  hearing's `scripts/meta/` files. Nothing is transcribed again; timings, turn counts and talk
  times do not change;
- rebuilds the pages made from that data alone (panels, word clouds, City Q&A, site index), and
  updates the repository's tests where they pin the hearing's published names;
- checks the result as the build does: same turns, every `[HH:MM:SS] Name:` prefix equal to the
  turn's start and label in both transcripts, and `text_clean` equal to the clean transcript; then
  runs the repository's tests in the worktree. Any failure stops before a commit;
- adds a "Correction" entry to WHATS-CHANGED.md, re-renders `whats-changed.html` and runs
  `whats_changed.py check`;
- commits, pushes the branch and opens a pull request with `gh` (`--gh` names the program; the
  tests pass a stub). Merging stays with a person.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
import sys
from datetime import date as Date
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import hearing_lexicon as hl  # noqa: E402

SITE = "https://betanyc.github.io/hearings-transcripts"
REPO_URL = "https://github.com/BetaNYC/hearings-transcripts"
GENERIC = {"committee counsel", "sergeant-at-arms", "speaker", "chair", "moderator", "clerk"}
SKIP_DIRS = ("legistar", "media")
SKIP_FILES = ("words.json", "lexicon.txt")  # lexicon.txt records what Deepgram was told
TEXT_SUFFIXES = (".md", ".json", ".csv", ".html", ".vtt", ".txt")


def git(repo: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def is_person(name: str, role: str) -> bool:
    n = name.strip().lower()
    return bool(n) and not n.startswith("unidentified") and n not in GENERIC and name != role


# ---- compare ------------------------------------------------------------------------------
def published_names(speakers_csv: str, turns_csv: str) -> list[str]:
    """Every person named in the published speakers.csv and turns.csv, in first-seen order."""
    out: list[str] = []
    for text in (speakers_csv, turns_csv):
        for row in csv.DictReader(io.StringIO(text)):
            name, role = row.get("speaker_name") or "", row.get("speaker_role") or ""
            if is_person(name, role) and name not in out:
                out.append(name)
    return out


def compare(names: list[str], official: hl.OfficialTranscript) -> dict:
    """{"agree": [...], "fix": [(published, official)], "not_found": [...]}."""
    hay = re.sub(r"\s+", " ", hl.fold(official.text))
    spelled = [n.name for n in official.names if n.name]
    # A label that is a title and a surname ("COUNCIL MEMBER RILEY") agrees with any published
    # name ending in that surname: only a name with no such label can be a misspelling.
    surnames = {hl.fold(n.label.split()[-1]) for n in official.names if n.kind != "witness"}
    out = {"agree": [], "fix": [], "not_found": []}
    for name in names:
        f = hl.fold(hl.drop_initials(name))
        if re.search(rf"(?<![a-z]){re.escape(f)}(?![a-z])", hay) or (f.split() or [""])[-1] in surnames:
            out["agree"].append(name)
            continue
        m = hl.match_name(name, spelled)
        if m and hl.fold(m) != hl.fold(name):
            out["fix"].append((name, m))
        else:
            out["not_found"].append(name)
    return out


# ---- apply --------------------------------------------------------------------------------
def word_re(old: str) -> re.Pattern:
    return re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])")


def replace_words(text: str, pairs: list[tuple[str, str]]) -> str:
    for old, new in pairs:
        text = word_re(old).sub(new, text)
    return text


def fix_label(name: str, pairs: dict[str, str]) -> str:
    return pairs.get(name, name)


def fix_transcript(text: str, turns: list[dict], pairs: dict[str, str], words_too: bool) -> str:
    """Rewrite each turn's `[HH:MM:SS] Display:` prefix for a renamed speaker; with `words_too`,
    the renamed names in the turn's words as well. Header and spacing are kept as they are."""
    blocks = re.split(r"(\n\s*\n)", text)
    k = 0
    for b, block in enumerate(blocks):
        m = bh.TURN_LINE.match(block)
        if not m:
            continue
        if k >= len(turns):
            raise ValueError("transcript has more turns than turns.json")
        t = turns[k]
        k += 1
        mixed = t.get(bh.MIXED_FIELD) is True  # the published transcripts mark mixed turns
        old = bh.display_name(t["speaker_name"], t["speaker_role"], t["confidence"], mixed) + ": "
        new = bh.display_name(fix_label(t["speaker_name"], pairs),
                              replace_words(t["speaker_role"], list(pairs.items())), t["confidence"], mixed) + ": "
        if old == new:
            body = block[m.end():]
        else:  # the name, or a role naming someone ("counsel to ..."), changed
            if not block[m.end():].startswith(old):
                raise ValueError(f"turn {t['turn_id']}: expected {old!r}")
            body = new + block[m.end() + len(old):]
        if words_too:
            head, sep, rest = body.partition(": ")
            body = head + sep + replace_words(rest, list(pairs.items()))
        blocks[b] = block[:m.end()] + body
    return "".join(blocks)


def apply(work: Path, slug: str, fixes: list[tuple[str, str]]) -> list[str]:
    """Apply the name fixes inside the worktree `work`. Returns the files changed."""
    pairs = dict(fixes)
    plist = list(fixes)
    out = hearing_dir(work, slug)
    tdir = out / "transcript"
    turns = json.loads((tdir / "turns.json").read_text(encoding="utf-8"))
    changed = []

    def write(p: Path, text: str) -> None:
        if p.read_text(encoding="utf-8") != text:
            p.write_text(text, encoding="utf-8")
            changed.append(str(p.relative_to(work)))

    # Transcripts first: they need the old labels.
    write(tdir / "transcript.txt", fix_transcript((tdir / "transcript.txt").read_text(encoding="utf-8"),
                                                  turns, pairs, words_too=False))
    write(tdir / "transcript-clean.txt", fix_transcript((tdir / "transcript-clean.txt").read_text(encoding="utf-8"),
                                                        turns, pairs, words_too=True))
    for t in turns:
        t["speaker_name"] = fix_label(t["speaker_name"], pairs)
        t["speaker_role"] = replace_words(t["speaker_role"], plist)
        t["text_clean"] = replace_words(t["text_clean"], plist)
    write(tdir / "turns.json", json.dumps(turns, ensure_ascii=False, indent=1) + "\n")
    with open(tdir / "turns.csv", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    for r in rows:
        r["speaker_name"] = fix_label(r["speaker_name"], pairs)
        r["speaker_role"] = replace_words(r["speaker_role"], plist)
        r["text_clean"] = replace_words(r["text_clean"], plist)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    write(tdir / "turns.csv", buf.getvalue())

    done = {tdir / n for n in ("transcript.txt", "transcript-clean.txt", "turns.json", "turns.csv")}
    others = [p for p in sorted(out.rglob("*")) if p.is_file() and p not in done
              and p.suffix in TEXT_SUFFIXES and p.name not in SKIP_FILES
              and p.relative_to(out).parts[0] not in SKIP_DIRS]
    # The site index, the hearing's configs, and the tests that pin its published names.
    others += [work / "index.html"] + sorted((work / "scripts" / "meta").glob(f"{slug}*.json"))
    others += [p for p in sorted((work / "scripts").glob("test_*.py")) if slug in p.read_text(encoding="utf-8")]
    for p in others:
        if p.is_file():
            write(p, replace_words(p.read_text(encoding="utf-8"), plist))
    rebuild(work, slug)
    return sorted(set(changed) | set(git_changed(work)))


def git_changed(work: Path) -> list[str]:
    r = subprocess.run(["git", "-C", str(work), "status", "--porcelain"], capture_output=True, text=True)
    return [line[3:] for line in r.stdout.splitlines()] if r.returncode == 0 else []


def rebuild(work: Path, slug: str) -> None:
    """Rebuild the pages made from the published data alone (no audio, no Deepgram): panels, word
    clouds, the City Q&A page and the site index, with the worktree's own scripts."""
    sc = work / "scripts"
    cmds = []
    if (hearing_dir(work, slug) / "panels.json").is_file():
        cmds.append(["build_panels.py", "--slug", slug])
    if (sc / "meta" / f"{slug}-wordclouds.json").is_file():
        cmds.append(["build_wordclouds.py", "--slug", slug])
    if (sc / "meta" / f"{slug}-city-qa.json").is_file():
        cmds.append(["build_qa.py", "--config", f"scripts/meta/{slug}-city-qa.json"])
    cmds.append(["build_hearing.py", "--index-only"])
    for c in cmds:
        r = subprocess.run([sys.executable, str(sc / c[0]), *c[1:]], cwd=work, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"{c[0]} failed: {(r.stderr or r.stdout).strip()[-300:]}")


def run_tests(work: Path) -> list[str]:
    """The repository's own tests, in the worktree: [] when they pass."""
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py"],
                       cwd=work, capture_output=True, text=True, timeout=900)
    if r.returncode == 0:
        return []
    fails = [ln for ln in r.stderr.splitlines() if ln.startswith(("FAIL:", "ERROR:"))]
    return fails[:10] or [r.stderr.strip()[-300:]]


def validate(work: Path, slug: str) -> list[str]:
    """The build's turn checks, on the published files: [] when they pass."""
    tdir = hearing_dir(work, slug) / "transcript"
    turns = json.loads((tdir / "turns.json").read_text(encoding="utf-8"))
    errors = []
    for which, key in (("transcript.txt", "text_unedited"), ("transcript-clean.txt", "text_clean")):
        try:
            parsed = bh.parse_transcript_text((tdir / which).read_text(encoding="utf-8"))
        except ValueError as e:
            errors.append(f"{which}: {e}")
            continue
        if len(parsed) != len(turns):
            errors.append(f"{which}: {len(parsed)} turns, turns.json has {len(turns)}")
            continue
        for (hms, rest), t in zip(parsed, turns):
            prefix = bh.display_name(t["speaker_name"], t["speaker_role"], t["confidence"],
                                     t.get(bh.MIXED_FIELD) is True) + ": "
            if hms != t["start_hms"]:
                errors.append(f"{which} turn {t['turn_id']}: prefix {hms} != {t['start_hms']}")
            elif not rest.startswith(prefix):
                errors.append(f"{which} turn {t['turn_id']}: expected speaker {prefix!r}")
            elif " ".join(rest[len(prefix):].split()) != " ".join(t[key].split()):
                errors.append(f"{which} turn {t['turn_id']}: text differs from turns.json {key}")
            if len(errors) > 10:
                return errors
    with open(tdir / "turns.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if [r["speaker_name"] for r in rows] != [t["speaker_name"] for t in turns]:
        errors.append("turns.csv and turns.json disagree on speaker names")
    return errors


# ---- WHAT'S CHANGED -----------------------------------------------------------------------
def human_date(iso: str) -> str:
    d = Date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def whats_changed_entry(today: str, slug: str, hearing_date: str, fixes: list[tuple[str, str]],
                        official_url: str) -> str:
    n = len(fixes)
    pairs = "; ".join(f'"{old}" is now "{new}"' for old, new in fixes)
    src = f"[the Council's official transcript]({official_url})" if official_url else "the Council's official transcript"
    return (f"## {today}: Speaker name{'s' if n > 1 else ''} corrected in the {human_date(hearing_date)} hearing\n\n"
            f"- **Tags:** Data, Correction\n"
            f"- **What changed:** {n} speaker name{'s were' if n > 1 else ' was'} misspelled. We checked every "
            f"name against {src}, posted after the hearing, and corrected the spelling: {pairs}. Only the names "
            f"changed. The words, the timestamps, the turn counts and the talk times did not.\n"
            f"- **If you used the old numbers:** No number changed. If you copied a name from this hearing, use "
            f"the corrected spelling.\n"
            f"- **More detail:** [The hearing]({SITE}/#h-{slug})\n")


def add_whats_changed(work: Path, entry: str) -> None:
    p = work / "WHATS-CHANGED.md"
    text = p.read_text(encoding="utf-8")
    i = text.find("\n## ")
    if i < 0:
        raise ValueError("WHATS-CHANGED.md has no entries to add above")
    p.write_text(text[:i + 1] + entry + "\n" + text[i + 1:], encoding="utf-8")
    wc = [sys.executable, str(work / "scripts" / "whats_changed.py")]
    for cmd in (wc + ["render", "WHATS-CHANGED.md", "--format", "fragment", "--into", "whats-changed.html",
                      "--repo-url", REPO_URL],
                wc + ["check", "WHATS-CHANGED.md"]):
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"whats_changed.py {cmd[2]} failed: {(r.stdout + r.stderr).strip()[:400]}")


# ---- the whole check ---------------------------------------------------------------------
def official_url(hdir: Path, file: str) -> str:
    """The Legistar URL of the official transcript file, from the manifest beside it."""
    p = hdir / file
    m = p.parent / "manifest.csv"
    if m.is_file():
        with open(m, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("filename") == p.name:
                    return r.get("legistar_url") or ""
    return ""


def hearing_dir(repo: Path, slug: str) -> Path:
    """The hearing's folder in `repo`. This script checks Council hearings only, so a slug with no folder
    and no scripts/meta/<slug>.json (one published only on origin/main) is placed in the Council's."""
    try:
        return bodies.find_or_plan(repo, slug)
    except bodies.RegistryError:
        return Path(repo) / bodies.by_kind(repo, bodies.COUNCIL_KIND)["slug"] / slug


def published_base(repo: Path, slug: str) -> str | None:
    """The hearing's folder on origin/main as a `git show` prefix, or None if it is not published. Its
    folder comes from the body registry (council/<slug>/); before 2026-12-18 it was hearings/<slug>/,
    which is tried too, so a check against an older origin/main still works."""
    rels = [hearing_dir(repo, slug).relative_to(repo).as_posix(), f"hearings/{slug}"]
    for rel in rels:
        base = f"origin/main:{rel}"
        if subprocess.run(["git", "-C", str(repo), "cat-file", "-e", f"{base}/speakers.csv"],
                          capture_output=True).returncode == 0:
            return base
    return None


def check(hdir: Path, st: dict, repo: Path = REPO, fetch: bool = True) -> dict:
    """Compare the published hearing on origin/main with the official transcript."""
    off = hl.official_transcript(hdir, st["date"])
    if not off:
        return {"status": "no-official-transcript"}
    if fetch:
        git(repo, "fetch", "--quiet", "origin", "main")
    slug = st["slug"]
    base = published_base(repo, slug)
    if base is None:
        return {"status": "not-published", "official": off.file}
    names = published_names(git(repo, "show", f"{base}/speakers.csv"),
                            git(repo, "show", f"{base}/transcript/turns.csv"))
    res = compare(names, off)
    return {"status": "fix" if res["fix"] else "agree", "official": off.file, **res}


def correct(hdir: Path, st: dict, today: str, repo: Path = REPO, gh: str = "gh", open_pr: bool = True,
            fetch: bool = True) -> dict:
    """check(), then for any fixes: branch, apply, validate, WHAT'S CHANGED, commit, push, PR."""
    res = check(hdir, st, repo, fetch)
    if res["status"] != "fix":
        return res
    slug = st["slug"]
    branch = f"correction/{slug}-names-{today}"
    if git(repo, "ls-remote", "--heads", "origin", branch).strip():
        return res | {"status": "branch-exists", "branch": branch}
    work = repo.parent / f"{repo.name}-{branch.replace('/', '-')}"
    if work.exists():
        return res | {"status": "branch-exists", "branch": branch, "worktree": str(work)}
    git(repo, "worktree", "add", "--quiet", "-b", branch, str(work), "origin/main")
    fixes = [tuple(x) for x in res["fix"]]
    changed = apply(work, slug, fixes)
    errors = validate(work, slug)
    if errors:
        return res | {"status": "failed", "branch": branch, "worktree": str(work), "errors": errors}
    add_whats_changed(work, whats_changed_entry(today, slug, st["date"], fixes, official_url(hdir, res["official"])))
    failing = run_tests(work)
    if failing:
        return res | {"status": "failed", "branch": branch, "worktree": str(work), "errors": failing}
    git(work, "add", "-A")
    pairs = "\n".join(f"- {old} → {new}" for old, new in fixes)
    msg = (f"Correct {len(fixes)} speaker name{'s' if len(fixes) > 1 else ''} in the {st['date']} hearing\n\n"
           f"Checked against the Council's official transcript ({Path(res['official']).name}).\n\n{pairs}\n\n"
           f"Only the names change: no transcription, same turns and timestamps.\n")
    git(work, "commit", "--quiet", "-m", msg)
    out = res | {"status": "committed", "branch": branch, "worktree": str(work), "changed": changed}
    if not open_pr:
        return out
    git(work, "push", "--quiet", "-u", "origin", branch)
    body = (f"The Council posted its official transcript of the {human_date(st['date'])} hearing. "
            f"`hearing_names.py` compared every published speaker name with it and found "
            f"{len(fixes)} misspelled:\n\n{pairs}\n\n"
            + (f"Not in the official transcript, left as published (for a person to check): "
               f"{', '.join(res['not_found'])}\n\n" if res["not_found"] else "")
            + f"Only the names change. Nothing was transcribed again; the turn, timestamp and label "
              f"checks the build makes pass on the changed files. A Correction entry is added to "
              f"WHATS-CHANGED.md.\n\nThe raw inputs in the hearing's folder (speaker labels, transcripts, "
              f"panels) still hold the old spelling; fix them before any rebuild.\n\n"
              f"Opened by `hearing_pipeline.py`. A person reviews and merges.\n")
    r = subprocess.run([gh, "pr", "create", "--repo", "BetaNYC/hearings-transcripts", "--base", "main",
                        "--head", branch, "--title", msg.splitlines()[0], "--body", body],
                       cwd=work, capture_output=True, text=True)
    if r.returncode != 0:
        return out | {"status": "failed", "errors": [f"gh pr create: {r.stderr.strip()[:300]}"]}
    return out | {"status": "pr-opened", "pr": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["check", "correct"])
    ap.add_argument("hearing_dir", type=Path)
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--gh", default="gh")
    ap.add_argument("--no-pr", action="store_true", help="commit on the branch, but do not push or open a PR")
    a = ap.parse_args(argv)
    st = json.loads((a.hearing_dir / "pipeline.json").read_text(encoding="utf-8"))
    if a.cmd == "check":
        res = check(a.hearing_dir, st, a.repo)
    else:
        res = correct(a.hearing_dir, st, Date.today().isoformat(), a.repo, a.gh, not a.no_pr)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 1 if res["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
