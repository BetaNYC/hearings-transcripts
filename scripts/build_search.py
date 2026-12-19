#!/usr/bin/env python3
"""Build the site search: the search page (search.html) and its index (pagefind/). Issue #73.

Python 3.11 to 3.14, standard library only, plus Node.js and the Pagefind version pinned in
scripts/package.json for the index. No network access.

    npm ci --prefix scripts                    # once: installs Pagefind into scripts/node_modules
    python3 scripts/build_search.py            # writes search.html and pagefind/<body>/
    python3 scripts/build_search.py --check    # fails when the committed ones are stale or missing
    python3 scripts/build_search.py --page-only   # search.html only (no Node needed)

Every page's top bar has one search box (scripts/site_menu.py, site_header). It sends ?q= to
search.html, which reads the index in the browser with Pagefind and shows the results grouped by
body, in bodies.json order. Each body has its own index, pagefind/<body slug>/, so a search runs once
per body and a new body in bodies.json gets its own group with no code change. (Not one index with a
Pagefind "body" filter: Pagefind 1.3.0 writes its filter files in a different order on each run, so
the committed index could never be checked for staleness.) Each index is made of records (one per searchable thing), written here
from the same data the pages are built from, then handed to Pagefind's Node API
(scripts/pagefind_index.mjs), so the transcripts (.csv, not HTML) are searched turn by turn:

  meeting      every meeting on a body's page, transcribed or not: its name, date, time, place,
               committee and the names of its documents. Links to the meeting's page (or, for a
               meeting with no transcript, to its card on the body's page).
  document     every document listed for a meeting (documents/manifest.csv and legistar/manifest.csv):
               its title. Links to our copy, or to the City's when we do not host it.
  turn         every speaker turn of every transcript (transcript/turns.csv, text_clean): the words,
               the speaker and the time. Links to the meeting's page: the pages have no anchor for a
               single turn, so the result gives the time to look for in the recording or transcript.
  (extras)     a body's page_extras module may add records with search_records(ctx); the RABRC's adds
               one per row of "Reports the commission reviewed" (rabrc/reports-reviewed.csv).

Without JavaScript, search.html lists every body and meeting, so a reader can use the browser's find.
Re-running produces identical bytes; --check builds into a temporary folder and compares.
"""

from __future__ import annotations

import argparse
import csv
import filecmp
import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import build_bodies  # noqa: E402
import build_hearing as bh  # noqa: E402
import names  # noqa: E402
from site_menu import SEARCH_PAGE, SEARCH_PARAM  # noqa: E402

esc = bh.esc
INDEX_DIR = "pagefind"
SCRIPTS = Path(__file__).resolve().parent
NODE_SCRIPT = SCRIPTS / "pagefind_index.mjs"
# Pagefind writes its own ready-made UI too; the search page uses only its JavaScript API.
KEEP = ("pagefind.js", "pagefind-entry.json")
KEEP_SUFFIXES = (".pagefind", ".pf_meta")
KEEP_DIRS = ("fragment", "index", "filter")
TYPE_LABELS = {"meeting": "Meeting", "document": "Document", "turn": "Transcript"}


# ---- records ------------------------------------------------------------------------------------
def from_root(body: dict, href: str) -> str:
    """An href written for <body>/index.html (build_bodies), as a path from the site root. Absolute
    URLs are kept."""
    if "://" in href:
        return href
    if href.startswith("../"):
        return href[3:]
    return f"{body['slug']}/{href}"


def record(kind: str, body: dict, *, url: str, title: str, content: str, href: str = "", **meta: str) -> dict:
    """One record for Pagefind. `url` is unique per record; `href` is where the result links (the url,
    unless several records share one page). Every meta value is a string."""
    m = {"title": title, "type": kind, "body": body["slug"], "href": href or url}
    m.update({k: str(v) for k, v in meta.items() if v})
    return {"url": url, "content": content, "language": "en", "meta": m}


def shown_name(body: dict, m: dict) -> str:
    """A meeting's name in search results. A Council hearing's title has no date, so the date follows
    it; another body's name already starts with its date."""
    if body.get("kind") == names.COUNCIL_BODY_KIND and m.get("date"):
        return f"{m['name']}, {names.long_date(m['date'])}"
    return m["name"]


def hms(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def turn_records(body: dict, m: dict, folder: Path) -> list[dict]:
    """Every speaker turn of a transcribed meeting."""
    path = folder / "transcript" / "turns.csv"
    if not path.is_file():
        return []
    page = from_root(body, m["page"])
    out = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            text = row["text_clean"].strip()
            if not text:
                continue
            speaker = row["speaker_name"].strip()
            role = row["speaker_role"].strip()
            time = hms(float(row["start_sec"]))
            out.append(record("turn", body, url=f"{page}#turn-{row['turn_id']}", href=page, title=shown_name(body, m),
                              content=f"{speaker}. {text}", speaker=speaker,
                              role=role if role and role != speaker else "",
                              uncertain="yes" if row["confidence"] == "low" else "", time=time,
                              date=m["date"]))
    return out


def legistar_documents(body: dict, m: dict, folder: Path) -> list[tuple[str, str]]:
    """(href from the root, title) for each Legistar attachment of a Council hearing."""
    out = []
    for r in bh.read_manifest(folder):
        href = (from_root(body, m["base"]) + "legistar/" + r["filename"]) if r.get("hosted") == "yes" else r["legistar_url"]
        out.append((href, f"{r['attachment_name']}: {r['matter_file']}, {r['matter_title']}"))
    return out


def body_records(body: dict) -> list[dict]:
    """Every record for one body: its meetings, their documents and transcripts, and its extras."""
    extras, ctx = build_bodies.page_context(body)
    folders = {slug: d for b, slug, d in bodies.meetings(bh.REPO) if b["slug"] == body["slug"]}
    page = f"{body['slug']}/index.html"
    out = []
    for m in ctx["meetings"]:
        if m.get("slug"):
            href = from_root(body, m["page"])
            folder = folders[m["slug"]]
        else:
            href = f"{page}#{m['anchor']}"
            folder = None
        docs = [(from_root(body, h), d["title"]) for h, d in m["documents"]]
        if folder is not None and m.get("legistar_documents"):
            docs += legistar_documents(body, m, folder)
        facts = ". ".join(dict.fromkeys(x for x in (m["name"], m.get("title", ""), m["when"], m["date"],
                                                   m.get("committee", ""), body["name"], body["short_name"]) if x))
        out.append(record("meeting", body, url=href, title=shown_name(body, m),
                          content=facts + ". Documents: " + "; ".join(t for _, t in docs) if docs else facts,
                          when=m["when"], date=m["date"]))
        for n, (dhref, title) in enumerate(docs):
            out.append(record("document", body, url=f"{href.split('#')[0]}#document-{m['anchor']}-{n}", href=dhref, title=title, content=f"{title}. {m['name']}", meeting=shown_name(body, m),
                              mhref=href, date=m["date"]))
        if folder is not None:
            out += turn_records(body, m, folder)
    fn = getattr(extras, "search_records", None)
    if fn:
        for r in fn(ctx):
            out.append(record(r.pop("type"), body, **r))
    return out


def records(repo: Path | None = None) -> list[dict]:
    """Every record on the site, in registry order. Fails when two records share a url."""
    out = []
    for body in bodies.load(repo or bh.REPO):
        out += body_records(body)
    seen: dict[str, int] = {}
    for r in out:
        seen[r["url"]] = seen.get(r["url"], 0) + 1
    twice = sorted(u for u, n in seen.items() if n > 1)
    if twice:
        bh.die(f"search records share a url: {', '.join(twice[:5])}")
    return out


# ---- the search page ----------------------------------------------------------------------------
PAGE_CSS = """
.search-hint { max-width:62ch; }
#search-status { font-weight:700; min-height:1.65em; }
.search-group h2 { margin-top:40px; }
.search-group h2 .count { font-weight:400; font-size:.7em; color:var(--ink); }
ol.results { list-style:none; margin:0; padding:0; }
ol.results li { border-top:1px solid var(--line-soft); padding:14px 0; }
ol.results li:first-child { border-top:0; }
ol.results .rt { font-family:var(--font-head); font-weight:700; font-size:18px; overflow-wrap:anywhere; }
ol.results .rmeta { font-size:15px; margin:2px 0 4px; }
ol.results .kind { display:inline-block; font-size:12px; font-weight:700; letter-spacing:.06em; text-transform:uppercase;
  color:var(--blue); border:1px solid var(--blue); padding:0 6px; margin-right:6px; }
ol.results .excerpt { margin:0; font-size:15px; overflow-wrap:anywhere; }
ol.results mark { background:#fff1a8; color:inherit; }
.search-group .more { margin-top:8px; }
.search-group .more[hidden] { display:none; }
.browse ul { padding-left:1.2em; }
"""


def browse_html() -> str:
    """Every body and meeting, for readers without JavaScript."""
    parts = []
    for body in bodies.load(bh.REPO):
        _, ctx = build_bodies.page_context(body)
        items = []
        for m in ctx["meetings"]:
            href = from_root(body, m["page"]) if m.get("slug") else f"{body['slug']}/index.html#{m['anchor']}"
            items.append(f'<li><a href="{esc(href)}">{esc(m["name"])}</a></li>')
        parts.append(f'<h3><a href="{body["slug"]}/index.html">{esc(body["name"])}</a></h3>\n<ul>{"".join(items)}</ul>')
    return "\n".join(parts)


def page_html() -> str:
    groups = [{"slug": b["slug"], "name": b["name"], "short": b["short_name"]} for b in bodies.load(bh.REPO)]
    # A body with nothing to search yet has no index folder: leave it out, so the page never asks for one.
    groups = [g for g in groups if g["slug"] in indexed_bodies()]
    data = json.dumps({"bodies": groups, "types": TYPE_LABELS}, ensure_ascii=False).replace("</", "<\\/")
    body = f"""<h1>Search</h1>
<p class="lede search-hint">Search every meeting, document and transcript on this site with the box in the top bar. Results are grouped by body. A transcript result names the speaker and the time in the recording, and opens the meeting&rsquo;s page; look for that time in the recording or the transcript.</p>
<p id="search-status" role="status" aria-live="polite"></p>
<div id="search-results"></div>
<noscript>
<div class="browse">
<p class="note">Search needs JavaScript. Here is every meeting on the site instead, by body: use your browser&rsquo;s Find (Ctrl+F, or Command+F on a Mac) to look through it. Each body&rsquo;s page also lists its documents.</p>
{browse_html()}
</div>
</noscript>
<script type="application/json" id="search-data">{data}</script>
<script src="assets/search.js" defer></script>
{bh.to_top()}"""
    return bh.site_page(file=SEARCH_PAGE, title=f"Search · {bh.SITE_NAME} · BetaNYC",
                        description="Search the transcripts, meetings and documents on this site.",
                        body=body, current=SEARCH_PAGE, extra_style=PAGE_CSS)


def indexed_bodies() -> set[str]:
    """The bodies that have at least one search record (each gets pagefind/<slug>/)."""
    out = set()
    for body in bodies.load(bh.REPO):
        _, ctx = build_bodies.page_context(body)
        if ctx["meetings"]:
            out.add(body["slug"])
    return out


def write_page(repo: Path | None = None) -> Path:
    out = (repo or bh.REPO) / SEARCH_PAGE
    bh.write_text(out, page_html())
    bh.log("search_page_written", out=SEARCH_PAGE)
    return out


# ---- the index ----------------------------------------------------------------------------------
def node() -> str:
    for cand in (shutil.which("node"), "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        if cand and Path(cand).is_file():
            return cand
    bh.die("Node.js is needed to build the search index (https://nodejs.org/); then: npm ci --prefix scripts")
    return ""


def write_index(recs: list[dict], out: Path) -> None:
    """One Pagefind index per body, in out/<body slug>/ (`out` is replaced: it holds only generated
    files), keeping only the files the search page reads. A body with no records gets no index."""
    if not (SCRIPTS / "node_modules" / "pagefind").is_dir():
        bh.die("Pagefind is not installed: run  npm ci --prefix scripts")
    by_body: dict[str, list[dict]] = {}
    for r in recs:
        by_body.setdefault(r["meta"]["body"], []).append(r)
    with tempfile.TemporaryDirectory() as tmp:
        built = Path(tmp) / "built"
        for slug, mine in by_body.items():
            src = Path(tmp) / f"{slug}.json"
            src.write_text(json.dumps(mine, ensure_ascii=False), encoding="utf-8")
            raw = Path(tmp) / "raw" / slug
            run = subprocess.run([node(), str(NODE_SCRIPT), str(src), str(raw)], capture_output=True, text=True,
                                 check=False)
            if run.returncode != 0:
                bh.die(f"Pagefind failed: {run.stderr.strip() or run.stdout.strip()}")
            dst = built / slug
            dst.mkdir(parents=True)
            for p in sorted(raw.iterdir()):
                if p.is_dir() and p.name in KEEP_DIRS:
                    shutil.copytree(p, dst / p.name)
                elif p.is_file() and (p.name in KEEP or p.suffix in KEEP_SUFFIXES):
                    shutil.copy2(p, dst / p.name)
        if out.exists():
            shutil.rmtree(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        if built.exists():
            shutil.copytree(built, out)
        else:
            out.mkdir()


def tree_diff(a: Path, b: Path) -> list[str]:
    """Paths that differ between two folders (missing on either side, or different bytes)."""
    def files(root: Path) -> set[str]:
        return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} if root.is_dir() else set()
    fa, fb = files(a), files(b)
    out = [f"missing: {x}" for x in sorted(fb - fa)] + [f"extra: {x}" for x in sorted(fa - fb)]
    out += [f"changed: {x}" for x in sorted(fa & fb) if not same_file(a / x, b / x)]
    return out


def same_file(a: Path, b: Path) -> bool:
    """Same bytes, except for Pagefind's engine files (wasm.*.pagefind). Those are the search engine
    itself, not our data: each platform's Pagefind binary (Mac, Linux) ships its own build of the same
    version's engine, and even unzipped the bytes differ. The pinned version in scripts/package.json
    decides the engine, so for those files it is enough that both sides have them."""
    if filecmp.cmp(a, b, shallow=False):
        return True
    return a.suffix == ".pagefind" and a.name.startswith("wasm.")


def index_size(d: Path) -> tuple[int, int]:
    files = [p for p in d.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def check() -> int:
    """0 when search.html and pagefind/ match a fresh build, else 1 with the differences."""
    problems = []
    page = bh.REPO / SEARCH_PAGE
    if not page.is_file() or page.read_text(encoding="utf-8") != page_html():
        problems.append(f"{SEARCH_PAGE} is stale or missing")
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / INDEX_DIR
        write_index(records(), fresh)
        diff = tree_diff(bh.REPO / INDEX_DIR, fresh)
    if diff:
        problems.append(f"{INDEX_DIR}/ is stale or missing ({len(diff)} files): " + "; ".join(diff[:5]))
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        print("Rebuild with: npm ci --prefix scripts && python3 scripts/build_search.py", file=sys.stderr)
        return 1
    print(f"{SEARCH_PAGE} and {INDEX_DIR}/ are up to date")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="fail when search.html or pagefind/ is stale or missing")
    g.add_argument("--page-only", action="store_true", help="write search.html only (no Node needed)")
    g.add_argument("--records", action="store_true", help="print the records as JSON and stop")
    a = ap.parse_args(argv)
    if a.check:
        return check()
    if a.records:
        print(json.dumps(records(), ensure_ascii=False, indent=1))
        return 0
    write_page()
    if a.page_only:
        return 0
    recs = records()
    write_index(recs, bh.REPO / INDEX_DIR)
    n, size = index_size(bh.REPO / INDEX_DIR)
    bh.log("search_index_written", records=len(recs), files=n, bytes=size, out=INDEX_DIR + "/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
