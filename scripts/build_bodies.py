#!/usr/bin/env python3
"""Build each body's own page (<body slug>/index.html) from the body registry (bodies.json): one list
of all of the body's meetings, newest first, then its documents.

Python 3.11 to 3.14, standard library only. No network access.

    python3 scripts/build_bodies.py              # every body in bodies.json
    python3 scripts/build_bodies.py --body rabrc

build_hearing.py --index-only runs this too, last, so the pages see every meeting, panel and word-cloud
page that exists. Re-running produces identical bytes.

Reads, for each body in bodies.json:
  <body>/*/hearing.json (+ documents/manifest.csv, legistar/manifest.csv)   the transcribed meetings
  page_config (optional, JSON)       "meetings": the body's meetings with no transcript, each with the
                                     documents it lists (filenames in <body>/documents/manifest.csv)
  <body>/documents/manifest.csv      those meetings' documents, checked like a meeting's
                                     (build_hearing.DOCUMENT_FIELDS); optional
  page_extras (optional, a module in scripts/)   body-specific sections. Each of these functions is
                                     optional and gets the page's context (a dict): lede(ctx),
                                     intro(ctx), meetings_note(ctx), documents(ctx), after(ctx),
                                     description(ctx) (the page's meta description); and
                                     TITLE, DESCRIPTION, STYLE strings. The RABRC's is body_rabrc.py.

A body with only a registry row and its meetings' folders gets a complete page with no extras.
Fails, writing nothing, when a manifest row is wrong, a file in <body>/documents/ is not in the
manifest, a meeting names a document the manifest does not have, or a hosted document is listed under
no meeting.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import names  # noqa: E402
import build_hearing as bh  # noqa: E402
from feedback import repo_blob  # noqa: E402

ROOT = "../"  # a body's page is <body>/index.html
esc = bh.esc



def from_page(body: dict, rel: str) -> str:
    """An href from <body>/index.html to a path relative to the site root."""
    own = body["slug"] + "/"
    return rel.removeprefix(own) if rel.startswith(own) else ROOT + rel


def page_links(d: Path, base: str) -> list[tuple[str, str]]:
    return [(base + rel, label) for rel, label in (("panels.html", "Who spoke, panel by panel"),
                                                    ("wordclouds/index.html", "What each group talked about"),
                                                    ("city-qa.html", "What the City said")) if (d / rel).is_file()]


def transcribed(body: dict) -> list[dict]:
    """Every built meeting of the body, as a row for its page."""
    rows = []
    for b, slug, d in bodies.meetings(bh.REPO):
        if b["slug"] != body["slug"]:
            continue
        h = bh.read_json(d / "hearing.json")
        rel = d.relative_to(bh.REPO).as_posix() + "/"
        base = from_page(body, rel)
        docs = bh.check_documents(d)
        legistar = {m["filename"] for m in bh.read_manifest(d)} if h.get("legistar") else set()
        rows.append({"date": h["date"], "title": h["title"], "name": names.meeting_name_of(h), "slug": slug,
                     "anchor": f"m-{d.name}", "time": h["start_time_local"], "end": h.get("end_time_local", ""),
                     "place": h["location"],
                     "committee": h["body"] if h["body"] != body["name"] else "",
                     "when": names.when(bh.long_date(h["date"]), h["start_time_local"], h.get("end_time_local", ""),
                                        h["location"]),
                     "duration": h["video"]["duration_hms"], "recording_url": bh.video_source_url(h),
                     "council_video": bool(h["video"].get("council_source_url")),
                     "base": base, "page": base + "index.html", "readme": repo_blob(rel + "README.md"),
                     "documents": [(base + "documents/" + x["filename"] if bh.is_hosted(x) else x["source_url"], x)
                                   for x in docs],
                     "legistar_documents": len(legistar), "pages": page_links(d, base),
                     "disclosure": h.get("disclosure", ""), "stats": h["stats"]})
    return rows


def read_config(body: dict) -> dict:
    path = body.get("page_config")
    return json.loads((bh.REPO / path).read_text(encoding="utf-8")) if path else {}


def body_documents(body: dict) -> list[dict]:
    """The rows of <body>/documents/manifest.csv, checked; [] when the body has none."""
    out = bh.REPO / body["slug"]
    try:
        docs = bh.read_documents(out)
    except ValueError as e:
        bh.die(str(e))
    errors = bh.document_errors(out, docs)
    if errors:
        bh.die(f"{body['slug']}/" + f"; {body['slug']}/".join(errors[:10]))
    return docs


def other_meetings(body: dict, config: dict, docs: list[dict]) -> list[dict]:
    """The meetings with no transcript, from the body's page_config, with their manifest rows. Dies when
    a meeting names a document the manifest lacks, or a hosted document belongs to no meeting."""
    where = f"{body['slug']}/documents/manifest.csv"
    name = Path(body.get("page_config", "page_config")).name
    by_file = {d["filename"]: d for d in docs if d["filename"]}
    used, rows = set(), []
    for m in config.get("meetings", []):
        listed = []
        for fname in m["documents"]:
            if fname not in by_file:
                bh.die(f"{name}: {m['date']} lists {fname}, which {where} does not")
            used.add(fname)
            d = by_file[fname]
            listed.append(("documents/" + fname if bh.is_hosted(d) else d["source_url"], d))
        label = m.get("date_label") or names.long_date(m["date"])
        when = names.when(label, m.get("time", ""), m.get("end", ""), m.get("place", ""))
        rows.append({**m, "anchor": f"m-{m['date']}", "documents": listed,
                     "name": names.meeting_name(m["title"], m["date"], council=body["kind"] == names.COUNCIL_BODY_KIND,
                                                date_label=m.get("date_label", "")),
                     "when": when + (f" ({m['when_note']})" if m.get("when_note") else "")})
    unused = sorted(set(by_file) - used)
    if unused:
        bh.die(f"{where} lists {', '.join(unused)} under no meeting in {name}")
    return rows


def all_meetings(body: dict, config: dict | None = None, docs: list[dict] | None = None) -> list[dict]:
    """Every meeting on the body's page, with or without a transcript, newest first."""
    config = read_config(body) if config is None else config
    docs = body_documents(body) if docs is None else docs
    return sorted(transcribed(body) + other_meetings(body, config, docs), key=lambda m: m["date"], reverse=True)


# ---- the page -----------------------------------------------------------------------------------
def doc_item(href: str, d: dict) -> str:
    if bh.is_hosted(d):
        ext = Path(d["filename"]).suffix.lstrip(".").upper()  # as the meeting pages do
        return (f'<li><a href="{esc(href)}" download>{esc(d["title"])}</a> <span class="meta">{bh.kind_label(d, ", ")}{esc(ext)}, '
                f'{bh.human_bytes(int(d["bytes"]))}. <a href="{esc(d["source_url"])}">The City&rsquo;s copy</a></span></li>')
    return (f'<li><a href="{esc(d["source_url"])}">{esc(d["title"])}</a> <span class="meta">{bh.kind_label(d, ". ")}On '
            f'{esc(bh.host(d["source_url"]))} (not copied here: {esc(d["note"])})</span></li>')


def meeting_html(m: dict, noun: str = "meeting") -> str:
    """One meeting in the body's list: what and when, the links to its transcript, recording and own
    page, and its documents."""
    anchor = m["anchor"]
    noun_cap = noun[:1].upper() + noun[1:]
    if m.get("slug"):
        # No link with an empty href when a meeting has no source video.
        what = "the Council&rsquo;s video" if m.get("council_video") else "the City&rsquo;s recording"
        watch = (f'<a href="{esc(m["recording_url"])}">Watch {what}</a> ({esc(m["duration"])}) · '
                 if m["recording_url"] else "")
        links = (f'<a class="button" href="{esc(m["base"])}transcript/transcript-clean.txt">Read the transcript</a>\n'
                 f'  {watch}'
                 f'<a href="{esc(m["page"])}">Speakers and downloads</a> · '
                 f'<a href="{esc(m["readme"])}">{noun_cap} README</a>')
        recording = f'<p class="actions">\n  {links}\n</p>'
        if m.get("pages"):
            recording += ('\n  <p class="pages">' + " · ".join(f'<a href="{esc(h)}">{esc(t)}</a>' for h, t in m["pages"])
                          + "</p>")
    else:
        recording = f'<p class="meta">{esc(m["recording"])}</p>'
    if m["documents"]:
        docs = "<ul class=\"files\">" + "".join(doc_item(h, d) for h, d in m["documents"]) + "</ul>"
    elif "documents" in m.get("recording", ""):
        docs = ""  # the note above already says the City posted no documents
    elif m.get("legistar_documents"):
        docs = (f'<p>{m["legistar_documents"]} documents from Legistar, listed on '
                f'<a href="{esc(m["page"])}#downloads">the {noun}&rsquo;s page</a>.</p>')
    else:
        docs = f'<p class="meta">No documents are posted for this {noun}.</p>'
    disclosure = f'<p>{esc(m["disclosure"])}</p>' if m.get("disclosure") else ""
    committee = f'\n  <p class="meta">{esc(m["committee"])}</p>' if m.get("committee") else ""
    return f"""<article class="card" aria-labelledby="{anchor}">
  <h3 id="{anchor}">{esc(m.get('name') or m['title'])}</h3>{committee}
  <p class="facts"><strong>{esc(m['when'])}</strong></p>
  {recording}
  {disclosure}
  {("<h4>Documents</h4>" + chr(10) + "  " + docs) if docs else ""}
</article>"""


# The search box above the list of meetings: it hides the meetings that do not match as you type, and
# <body>/index.html?q=... applies a search on load. Without JavaScript the box submits ?q= and every
# meeting shows. Plain substring match on each meeting's text, no ranking.
SEARCH_FORM = """<form class="search" role="search" action="index.html" method="get">
<label for="site-q">Search these {nouns}</label>
<input type="search" id="site-q" name="q" autocomplete="off" aria-describedby="site-q-hint">
<button type="submit" class="button">Search</button>
<p id="site-q-hint" class="meta">By title, date, place or document.</p>
<p id="site-q-status" role="status" aria-live="polite"></p>
</form>"""
SEARCH_JS = """<script>
document.addEventListener('DOMContentLoaded',()=>{const q=document.getElementById('site-q'),st=document.getElementById('site-q-status');
const items=[...document.querySelectorAll('#meeting-list > article')].map(c=>({c,text:c.textContent.toLowerCase()}));
function apply(){const terms=q.value.toLowerCase().split(/\\s+/).filter(Boolean);let n=0;
 items.forEach(it=>{const ok=terms.every(t=>it.text.includes(t));it.c.hidden=!ok;if(ok)n++});
 st.textContent=terms.length?`Showing ${n} of ${items.length} NOUNS.`:'';
 history.replaceState(null,'',(q.value?'?q='+encodeURIComponent(q.value):location.pathname)+location.hash)}
q.addEventListener('input',apply);q.form.addEventListener('submit',e=>{e.preventDefault();apply()});
const v=new URLSearchParams(location.search).get('q');if(v){q.value=v;apply()}});
</script>"""
SEARCH_CSS = """
form.search { display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; margin:16px 0 0; max-width:750px; }
form.search label { flex-basis:100%; font-family:Roboto, sans-serif; font-weight:700; color:#000; }
form.search input { font:inherit; min-height:44px; padding:0 10px; border:1px solid var(--border); flex:1 1 14em; min-width:0; }
form.search .button { margin:0; min-height:44px; }
form.search .meta { flex-basis:100%; margin:0; }
form.search [role=status] { flex-basis:100%; margin:0; font-weight:700; }
form.search [role=status]:empty { display:none; }
"""
STYLE = """
.card .actions { margin:8px 0; }
.card .actions .button { margin-bottom:6px; }
.card .pages { margin:4px 0; }
ul.links li { margin:4px 0; }
@media (max-width: 620px) { .card { padding:16px; } }
"""


def build_page(body: dict) -> str:
    """The body's page, as text."""
    extras = importlib.import_module(body["page_extras"]) if body.get("page_extras") else None

    def extra(name: str, ctx: dict) -> str:
        fn = getattr(extras, name, None)
        return fn(ctx) if fn else ""

    config = read_config(body)
    docs = body_documents(body)
    meetings = all_meetings(body, config, docs)
    noun, nouns = body["meeting_noun"], body["meeting_noun"] + "s"
    ctx = {"body": body, "config": config, "meetings": meetings, "documents": docs, "root": ROOT}
    lede = extra("lede", ctx) or (f'<p class="lede">{esc(body["description"])} Source: '
                                  f'<a href="{esc(body["source"])}">{esc(body["source_name"])}</a>.</p>')
    note = extra("meetings_note", ctx) or (
        f'<p class="lede">Each {noun} links to its transcript and to its own page, with its speakers, '
        f'downloads and documents.</p>')
    listing = "\n".join(meeting_html(m, noun) for m in meetings) or f'<p class="meta">No {nouns} yet.</p>'
    search = SEARCH_FORM.format(nouns=nouns) + "\n" + SEARCH_JS.replace("NOUNS", nouns) if meetings else ""
    intro = extra("intro", ctx)
    page_body = f"""<h1>{esc(body['name'])}</h1>
{lede}
{intro}

<h2 id="meetings">Every {noun} on this site, newest first</h2>
{note}
{search}
<div id="meeting-list">
{listing}
</div>
{bh.to_top()}
{extra("documents", ctx)}
{extra("after", ctx)}"""
    page = f"{body['slug']}/index.html"
    title = getattr(extras, "TITLE", "") or f"{esc(body['name'])}"
    desc = extra("description", ctx) or getattr(extras, "DESCRIPTION", "") or esc(body["description"])
    return bh.site_page(file=page, title=f"{title} · {bh.SITE_NAME} · BetaNYC", description=desc,
                        body=page_body, current=page,
                        extra_style=SEARCH_CSS + STYLE + getattr(extras, "STYLE", ""))


def build(body: dict) -> Path:
    text = build_page(body)  # everything that can refuse does so before the write
    out = bh.REPO / body["slug"] / "index.html"
    bh.write_text(out, text)
    bh.log("body_page_written", body=body["slug"], out=out.relative_to(bh.REPO).as_posix())
    return out


def build_all() -> None:
    for body in bodies.load(bh.REPO):
        build(body)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--body", action="append", help="a body's slug in bodies.json (repeatable); default: every body")
    a = ap.parse_args(argv)
    try:
        chosen = [bodies.by_slug(bh.REPO, s) for s in a.body] if a.body else bodies.load(bh.REPO)
    except bodies.RegistryError as e:
        bh.die(str(e))
    for body in chosen:
        build(body)


if __name__ == "__main__":
    main()
