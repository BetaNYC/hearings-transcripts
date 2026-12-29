#!/usr/bin/env python3
"""NYC civic dictionary: correct spellings of NYC agencies, acronyms, titles,
Council members and bodies, community boards and neighborhoods.

Two steps:

  pull   Fetch each source and write lexicon/civic-dictionary/sources/<name>.csv
         (columns: term, kind, expansion). Records what was read in SOURCES.json.
  build  Merge the source files into terms.csv, words.txt and hotwords.txt.

Sources and how each is reached (see the folder README):
  NYC Open Data (Socrata API, one request at a time, 2 s apart, SOCRATA_APP_TOKEN):
    mdcw-n682  The Green Book (DCAS): acronyms, office titles, division names.
               Staff names, phones and addresses are never requested.
    t3jq-9nkf  NYC Governance Organizations (MODA): agency names, acronyms,
               former names, principal officer titles.
    9nt8-h7nd  2020 Neighborhood Tabulation Areas (DCP): neighborhood names.
  NYC Council, from nyc-council-mcp's local index (--legistar-db) and its
    council-member-terms.json snapshot of uvw5-9znb (--council-terms):
    member names, committees and other Council bodies, Council titles.
  Checkbook NYC (Comptroller), from search_budget pages pulled through
    nyc-checkbook-mcp and saved as JSON (--checkbook-dir): agency names and
    the 59 community boards. Checkbook is never called from this script; its
    limits only allow access through the MCP's own pacer.
  New York State legislators, from nys-openlegislation-mcp's local corpus
    (--nys-corpus): Senate and Assembly member names since the 2009 session.
  New York State Legislature names (sources/nys-legislature.csv): committees, laws,
    agencies, acronyms and floor words, compiled once from the State's own transcripts
    and pages, one citation per row. pull never touches it.
  Word lists copied in by hand (lowercase words, words.txt only):
    sources/charter-code-rules.txt, sources/pdd-1993-reviewed.txt

Usage:
  python3 scripts/civic_dictionary.py pull --legistar-db ~/legistar/legistar.db \
      --council-terms ~/Code/nyc-council-mcp/data/council-member-terms.json \
      --checkbook-dir /path/to/budget-pages
  python3 scripts/civic_dictionary.py build
"""
import argparse
import csv
import datetime
import glob
import json
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "lexicon" / "civic-dictionary"
SRC = DIR / "sources"
SODA = "https://data.cityofnewyork.us/resource/{}.json"
UA = "BetaNYC civic-dictionary (github.com/BetaNYC/hearings-transcripts)"
GAP = 2.0  # seconds between NYC Open Data requests (BetaNYC access rule)
WORD = re.compile(r"[A-Za-z][A-Za-z'’.-]*[A-Za-z]|[A-Za-z]")
_last = [0.0]


def soda(dataset, select, limit=5000):
    rows, offset = [], 0
    while True:
        wait = _last[0] + GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        q = urllib.parse.urlencode({"$select": select, "$limit": limit, "$offset": offset, "$order": ":id"})
        headers = {"User-Agent": UA}
        if os.environ.get("SOCRATA_APP_TOKEN"):
            headers["X-App-Token"] = os.environ["SOCRATA_APP_TOKEN"]
        with urllib.request.urlopen(urllib.request.Request(f"{SODA.format(dataset)}?{q}", headers=headers), timeout=120) as r:
            page = json.loads(r.read())  # any 4xx/5xx raises: stop, don't retry
        _last[0] = time.time()
        rows += page
        if len(page) < limit:
            return rows
        offset += limit


def clean(s):
    s = re.sub(r"\s+", " ", (s or "").replace("&amp;", "&")).strip(" ,;")
    return s


def write(name, rows, meta, sources):
    seen, out = set(), []
    for term, kind, exp in rows:
        term, exp = clean(term), clean(exp)
        if kind not in ("acronym", "acronym-former") and term == term.upper() and len(term) > 6:
            continue  # ponytail: ALL-CAPS copies of names that also appear in proper case
        if term and (term, kind) not in seen:
            seen.add((term, kind))
            out.append((term, kind, exp))
    out.sort(key=lambda r: (r[1], r[0].lower()))
    with open(SRC / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["term", "kind", "expansion"])
        w.writerows(out)
    sources[name] = {**meta, "rows": len(out), "pulled": datetime.date.today().isoformat()}
    print(f"{name}: {len(out)} terms")


def split_list(s):
    return [p for p in re.split(r"\s*[;|]\s*", s or "") if p.strip()]


def pull_greenbook(sources):
    rows = soda("mdcw-n682", "agency_acronym,office_title,division_name,parent_division,grand_parent_division")
    out = []
    for r in rows:
        out.append((r.get("agency_acronym", ""), "acronym", ""))
        out.append((r.get("office_title", ""), "title", ""))
        for k in ("division_name", "parent_division", "grand_parent_division"):
            out.append((r.get(k, ""), "division", ""))
    write("greenbook", [o for o in out if o[0] and o[0] != "Vacant"], {
        "dataset": "mdcw-n682", "name": "The Green Book", "publisher": "Department of Citywide Administrative Services (DCAS)",
        "url": "https://data.cityofnewyork.us/d/mdcw-n682",
        "columns": "agency_acronym, office_title, division_name, parent_division, grand_parent_division (no staff names)"}, sources)


def pull_agencies(sources):
    rows = soda("t3jq-9nkf", "name,acronym,alternate_or_former_names,alternate_or_former_acronyms,principal_officer_title")
    out = []
    for r in rows:
        name = r.get("name", "")
        out.append((name, "agency", ""))
        if r.get("acronym"):
            out.append((r["acronym"], "acronym", name))
        for n in split_list(r.get("alternate_or_former_names")):
            out.append((n, "agency-former", name))
        for a in split_list(r.get("alternate_or_former_acronyms")):
            out.append((a, "acronym-former", name))
        out.append((r.get("principal_officer_title", ""), "title", ""))
    write("agencies", out, {
        "dataset": "t3jq-9nkf", "name": "NYC Governance Organizations", "publisher": "Mayor's Office of Data Analytics (MODA)",
        "url": "https://data.cityofnewyork.us/d/t3jq-9nkf"}, sources)


def pull_neighborhoods(sources):
    rows = soda("9nt8-h7nd", "ntaname,boroname")
    out = [(r["ntaname"], "neighborhood", "") for r in rows] + [(r["boroname"], "borough", "") for r in rows]
    write("neighborhoods", out, {
        "dataset": "9nt8-h7nd", "name": "2020 Neighborhood Tabulation Areas (NTAs)", "publisher": "Department of City Planning (DCP)",
        "url": "https://data.cityofnewyork.us/d/9nt8-h7nd"}, sources)


def pull_council(db, terms_file, sources):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    state = dict(con.execute("select key, value from index_state"))
    sha = os.popen(f"git -C '{state.get('archive_root', '.')}' log -1 --format=%h").read().strip()
    out = [(n, "council-member", "") for (n,) in con.execute("select full_name from people")]
    terms = json.load(open(terms_file))
    out += [(r["name"], "council-member", "") for r in terms["rows"]]
    for name, kind in con.execute("select distinct body_name, body_kind from office_records where body_kind != 'other'"):
        out.append((name, f"council-{kind.replace('_', '-')}", ""))
    for (t,) in con.execute("select distinct title from office_records where title is not null"):
        out.append((t, "title", ""))
    write("council", out, {
        "name": "NYC Council members, committees and other bodies",
        "publisher": "New York City Council (Legistar), via jehiah/nyc_legislation and NYC Open Data uvw5-9znb",
        "url": "https://legistar.council.nyc.gov/", "terms_dataset": "https://data.cityofnewyork.us/d/uvw5-9znb",
        "via": "nyc-council-mcp local index", "index_source": f"jehiah/nyc_legislation@{sha}",
        "terms_fetched_at": terms.get("fetched_at"), "terms_rows_updated_at": terms.get("rows_updated_at")}, sources)


def pull_nys(db, sources):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    synced = dict(con.execute("select key, value from sync_state")).get("last_synced_at")
    kind = {"SENATE": "state-senator", "ASSEMBLY": "state-assembly-member"}
    out = [(n, kind[ch], "") for n, ch in con.execute("select distinct full_name, chamber from members where full_name is not null")]
    years = con.execute("select min(session_year), max(session_year) from members").fetchone()
    write("nys", out, {
        "name": "New York State Senate and Assembly members", "publisher": "New York State Senate (Open Legislation)",
        "url": "https://legislation.nysenate.gov/", "via": "nys-openlegislation-mcp local corpus",
        "sessions": f"{years[0]}-{years[1]}", "corpus_synced_at": synced}, sources)


BOROUGH_CB = re.compile(r"^(Manhattan|Bronx|Brooklyn|Queens|Staten Island) Community Board #(\d+)$")


def pull_checkbook(folder, sources):
    names = set()
    for f in glob.glob(str(Path(folder) / "*.json")):
        names |= {r["agency"] for r in json.load(open(f))}
    out = []
    for n in names:
        m = BOROUGH_CB.match(n)
        if m:
            out.append((f"{m[1]} Community Board {m[2]}", "community-board", ""))
        elif n != n.upper():  # ponytail: ALL-CAPS rows are budget accounts or a truncated form of a name
            out.append((n, "agency", ""))
    write("checkbook", out, {
        "name": "Checkbook NYC budget, agency names", "publisher": "Office of the New York City Comptroller",
        "url": "https://www.checkbooknyc.com/data-feeds/api", "via": "nyc-checkbook-mcp search_budget, fiscal_year 2026, all pages",
        "budget_rows_read": sum(len(json.load(open(f))) for f in glob.glob(str(Path(folder) / "*.json")))}, sources)


def pull(args):
    SRC.mkdir(parents=True, exist_ok=True)
    meta_file = DIR / "SOURCES.json"
    sources = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    if not args.no_open_data:
        pull_greenbook(sources)
        pull_agencies(sources)
        pull_neighborhoods(sources)
    if args.legistar_db and args.council_terms:
        pull_council(args.legistar_db, args.council_terms, sources)
    if args.nys_corpus:
        pull_nys(args.nys_corpus, sources)
    if args.checkbook_dir:
        pull_checkbook(args.checkbook_dir, sources)
    meta_file.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")


def words_of(term):
    parts = (p.strip(".'’").lower() for w in WORD.findall(term) for p in w.split("-"))
    return {p for p in parts if len(p) >= 2}


def build(_args=None):
    terms = defaultdict(lambda: {"kinds": set(), "expansions": set(), "sources": set()})
    for f in sorted(SRC.glob("*.csv")):
        for r in csv.DictReader(open(f)):
            t = terms[r["term"]]
            t["kinds"].add(r["kind"])
            if r["expansion"]:
                t["expansions"].add(r["expansion"])
            t["sources"].add(f.stem)
    with open(DIR / "terms.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["term", "kind", "expansion", "sources"])
        for term in sorted(terms, key=str.lower):
            t = terms[term]
            w.writerow([term, ";".join(sorted(t["kinds"])), ";".join(sorted(t["expansions"])), ";".join(sorted(t["sources"]))])
    words = set()
    for term in terms:
        words |= words_of(term)
    for f in SRC.glob("*.txt"):
        words |= {w.strip() for w in f.read_text().split() if w.strip()}
    (DIR / "words.txt").write_text("\n".join(sorted(words)) + "\n")
    # Hotwords: the names a speech-to-text model is likely to get wrong. Job titles
    # are ordinary words and stay out.
    proper = {"council-member", "state-senator", "state-assembly-member", "neighborhood", "borough", "community-board", "acronym", "acronym-former", "agency", "agency-former",
              "state-agency", "state-authority", "region"}
    hot = sorted((t for t, v in terms.items() if v["kinds"] & proper), key=str.lower)
    (DIR / "hotwords.txt").write_text("\n".join(hot) + "\n")
    print(f"terms.csv: {len(terms)} · words.txt: {len(words)} · hotwords.txt: {len(hot)}")
    return terms, words, hot


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("pull")
    pp.add_argument("--legistar-db")
    pp.add_argument("--council-terms")
    pp.add_argument("--checkbook-dir")
    pp.add_argument("--nys-corpus", help="nys-openlegislation-mcp data/corpus.db")
    pp.add_argument("--no-open-data", action="store_true", help="keep the current NYC Open Data files")
    sub.add_parser("build")
    a = p.parse_args()
    pull(a) if a.cmd == "pull" else build(a)
