"""The RABRC's own sections on its body page (rabrc/index.html): what the Report and Advisory Board
Review Commission is under NYC Charter section 1113, the reports it reviewed, and the known limits of its
transcripts. bodies.json names this module as the RABRC's page_extras; scripts/build_bodies.py builds
the page and its one list of meetings, and calls the functions below.

Python 3.11 to 3.14, standard library only. No network access.

Reads, besides what build_bodies.py reads:
  scripts/meta/rabrc-page.json   (the RABRC's page_config) source, source_copied, charter_url, and
                                 the meetings with no transcript
  rabrc/reports-reviewed.csv     the reports the commission reviewed, one row per report per meeting

The page says plainly that the speaker names on the transcripts and the reports table were made by
AI assistants and have not been reviewed by BetaNYC staff.
"""

from __future__ import annotations

import csv
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_hearing as bh  # noqa: E402
import names  # noqa: E402
from site_menu import to_top  # noqa: E402

REPORT_FIELDS = ["meeting_date", "report", "legal_citation", "agency", "proposal", "outcome", "source_pdf",
                 "source_page", "video_timestamp"]
PROPOSALS = ("waive", "keep", "modify", "other")
esc = bh.esc
long_date = bh.long_date

TITLE = "Report and Advisory Board Review Commission (RABRC)"


def years(meetings: list[dict]) -> tuple[str, str]:
    ys = sorted(m["date"][:4] for m in meetings)
    return ys[0], ys[-1]


def description(ctx: dict) -> str:
    first, last = years(ctx["meetings"])
    return (f"Public meetings of NYC's Report and Advisory Board Review Commission (Charter § 1113), from {first} to "
            f"{last}: recordings, transcripts, documents and the reports it reviewed.")


STYLE = """
table.reports { min-width:860px; }
table.reports thead th { background:var(--bg-blue); }
.latest { max-width:750px; margin:16px 0; }
.latest h2 { margin-top:0; }
"""


def reports_path() -> Path:
    return bh.REPO / "rabrc" / "reports-reviewed.csv"


def read_reports() -> list[dict]:
    with open(reports_path(), encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REPORT_FIELDS:
            bh.die(f"{reports_path().name}: columns must be {','.join(REPORT_FIELDS)}")
        rows = list(reader)
    for n, r in enumerate(rows, 2):
        if r["proposal"] not in PROPOSALS:
            bh.die(f"{reports_path().name} line {n}: proposal {r['proposal']!r} is not one of {', '.join(PROPOSALS)}")
        date.fromisoformat(r["meeting_date"])
    return rows


def pdf_links(meetings: list[dict]) -> dict[str, str]:
    """Each hosted document's filename -> its href from the RABRC page."""
    return {d["filename"]: href for m in meetings for href, d in m["documents"] if bh.is_hosted(d)}


def reports_html(reports: list[dict], titles: dict[str, str], links: dict[str, str]) -> str:
    groups: dict[str, list[dict]] = {}
    for r in reports:
        groups.setdefault(r["meeting_date"], []).append(r)
    parts = []
    for day in sorted(groups, reverse=True):
        rows = groups[day]
        body = []
        for r in rows:
            sources = []
            for fname in (s.strip() for s in r["source_pdf"].split(";")):
                href = links.get(fname)
                sources.append(f'<a href="{esc(href)}">{esc(fname)}</a>' if href else esc(fname))
            body.append(f"<tr><td>{esc(r['report'])}</td><td>{esc(r['legal_citation'])}</td><td>{esc(r['agency'])}</td>"
                        f"<td>{esc(r['proposal'])}</td><td>{esc(r['outcome'])}</td>"
                        f"<td>{'; '.join(sources)} <span class=\"meta\">(p. {esc(r['source_page'])})</span></td>"
                        f"<td class=\"nowrap\">{esc(r['video_timestamp'])}</td></tr>")
        label = titles.get(day) or long_date(day)
        parts.append(f"""<details>
  <summary>{esc(label)} ({len(rows)} report{'' if len(rows) == 1 else 's'})</summary>
  <div class="tablewrap"><nys-table bordered><table class="reports"><caption class="vh">Reports reviewed: {esc(label)}</caption>
  <thead><tr><th scope="col">Report</th><th scope="col">Legal citation</th><th scope="col">Agency</th><th scope="col">Proposal</th><th scope="col">Outcome</th><th scope="col">Source (PDF page)</th><th scope="col">In the recording</th></tr></thead>
  <tbody>{''.join(body)}</tbody></table></nys-table></div>
</details>""")
    return "\n".join(parts)


def charter_html(config: dict) -> str:
    url = esc(config["charter_url"])
    return f"""<h2 id="what">What the commission does</h2>
<p class="lede">The Report and Advisory Board Review Commission (RABRC) was created by section 1113 of the <a href="{url}">New York City Charter</a>. It reviews two kinds of City law: laws that make City agencies or officials issue reports again and again, and laws that set up commissions, committees, boards, task forces or similar bodies that only give advice.</p>
<ul class="lede links">
<li><strong>It can waive them.</strong> A waived report is no longer required, and a waived advisory body ceases to exist once the waiver is approved. The commission can also waive part of a report and keep the rest.</li>
<li><strong>The City Council can disapprove a waiver.</strong> Each waiver is filed with the Council and the Mayor, published in the City Record and posted on the City&rsquo;s website. Within 120 days, the Council can approve or disapprove it by a majority of all Council Members. If the Council does nothing, the waiver takes effect. The Mayor can veto a disapproval within 10 days, and the Council can override that veto by a two-thirds vote of all Council Members within 15 days.</li>
<li><strong>What it weighs.</strong> For a report: whether it gives useful information about how programs work and how City resources are managed, whether it repeats another required report, whether it is still relevant, and whether it is worth what it costs to produce. For an advisory body: whether it furthers the mission of the agencies it works with, repeats another body&rsquo;s work, only produces reports that have been waived, is still relevant, and is worth what it costs. The Charter lets the commission add its own criteria.</li>
<li><strong>What it cannot waive.</strong> The Mayor&rsquo;s Management Report, anything required by state or federal law, some Charter requirements in effect on July 1, 2010, and any requirement within three years of the most recent local law that imposed it.</li>
<li><strong>Who sits on it.</strong> The Speaker of the City Council, two Council Members the Speaker chooses, the Corporation Counsel, the director of the Mayor&rsquo;s Office of Operations (who chairs it), the director of the Office of Management and Budget and the commissioner of information technology and telecommunications. Each can send someone from their agency instead; the Council can send its employees.</li>
<li><strong>It meets regularly.</strong> It must hold at least one public hearing a year. Before it waives a requirement, it must, where it can, ask for the views of the groups the requirement affects.</li>
</ul>
<p class="lede meta">Source: NYC Charter § 1113, subdivisions (a) to (e). The commission can also recommend changes to reporting requirements (§ 1113(f)). This summary is BetaNYC&rsquo;s; read the Charter for the exact wording.</p>"""


# The in-person meeting the known-limits note describes by its numbers.
ONE_CAMERA_MEETING = "2021-07-28"


def caveats_html(meetings: list[dict]) -> str:
    s = next((m["stats"] for m in meetings if m.get("slug") and m["date"] == ONE_CAMERA_MEETING), None)
    if s is None:
        bh.die(f"no transcribed RABRC meeting on {ONE_CAMERA_MEETING}: update ONE_CAMERA_MEETING and its note in body_rabrc.py")
    low, turns, unid = s["confidence_counts"]["low"], s["turns"], s["unidentified_turns"]
    return f"""<h2 id="limits">Known limits of the transcripts</h2>
<div class="note">
<ul>
<li><strong>Speaker names on every RABRC transcript were assigned by AI assistants and have not been reviewed by BetaNYC staff.</strong> They come from roll calls, people calling on each other, on-screen name labels and the meetings&rsquo; documents. <code>[?]</code> after a name marks a label we are unsure of. Check the City&rsquo;s recording before quoting anyone.</li>
<li><code>[more than one voice]</code> after a name marks a turn that holds more than one person&rsquo;s words under one label, often a roll call or a round of introductions. The members&rsquo; answers in such a turn are not the named speaker&rsquo;s. Check the recording before quoting one.</li>
<li>These are machine transcripts. The City&rsquo;s page posts no transcripts of these meetings, so we have no official transcript to check them against.</li>
<li>July 28, 2021 was an in-person meeting filmed by one wide camera, with no names on screen. Most names rest on the roll call and the seating order: {low} of its {turns} turns are low confidence and {unid} are Unidentified.</li>
<li>At the May 19, 2021 meeting, nobody stated which agency they were from, so John Russell&rsquo;s and Brad Reid&rsquo;s roles carry no agency. Pauline Toole is labeled an advisory member from DORIS, as other meetings&rsquo; documents list her; the agenda slide shown in this recording names a DORIS proposal, which she presented.</li>
</ul>
</div>"""


REPORT_CAVEATS = [
    "Each row is one report named in a meeting&rsquo;s documents, so a report taken up at more than one meeting has more than one row.",
    "<strong>Proposal</strong> is what the documents propose for the report: <code>waive</code>, <code>keep</code>, <code>modify</code> (change it, for example to report less often), or <code>other</code> (named for discussion or as an example). <strong>Outcome</strong> says whether the commission voted on it at that meeting, and the vote when the documents give one.",
    "Page numbers are pages of the PDF. <strong>In the recording</strong> is the first time the meeting&rsquo;s recording takes up the report. AI assistants found these times in the transcript, and no one has checked them.",
    "The June 6 and November 15, 2018 meetings, the 2018 and 2019 public hearings, the January 27, 2021 hearing, the May 19, 2021 and June 15, 2023 meetings, and Public Meeting #16 (December 18, 2026) have no rows: their documents name no report, or none were posted.",
    "In August and September 2018 the commission listed reports &ldquo;for discussion&rdquo;. Only the Department of Education class-size item proposes a change, so it is <code>modify</code>; the rest are <code>other</code>. Two August 2018 rows are examples of a score card, not reports under review.",
    "The August 2018 deck contradicts itself on the local law behind three Sports Commission reports. The table follows the deck&rsquo;s table.",
    "March 2022 rows: every agency submission is <code>waive</code>, because the agency asked for a waiver. The deck lists 56 candidates and says 9 more were not recommended without naming them; the July 2022 deck says 62 candidates.",
    "The 2021 waivers: the March 2022 deck says a Council resolution, then pending, would approve 4 of the 6 and disapprove 2 (the Department of Youth and Community Development&rsquo;s Annual Youth Services Report and the NYPD&rsquo;s 911 Operational Time Analysis Report). Later decks say the Council approved 4 of the 6 in an April 2022 vote. No document gives the Council&rsquo;s final vote report by report, so the table does not record it. The documents record no Council action on the 2023 or 2024 waivers.",
    "The 2012 determination lists 15 waived items, which read to us as 8 reports and 7 advisory boards; a June 2023 deck says 7 reports and 8 boards. The 2012 retained reports give no agency. Two reports waived in 2012 appear again as 2022 candidates; the documents do not say why.",
    "January 2023: six rows are reports Reinvent Albany&rsquo;s testimony names that were not among the eight voted on; they say &ldquo;no decision recorded&rdquo;.",
    "Citations are copied as the documents wrote them, even where they look wrong or the documents disagree with each other.",
    "December 2024: one report was waived in part (yearly to every other year), recorded as <code>modify</code>. The vote tallies on the December 2021 and December 2024 determinations are scanned or handwritten; they were read from the page images.",
    "HPD&rsquo;s Local Law 40 item (September 2022) is a notice requirement, not a periodic report. For the NYCEM and HPD Local Law 4 testimony, which head items by local law rather than report title, the report names are ours.",
]


def lede(ctx: dict) -> str:
    config, meetings = ctx["config"], ctx["meetings"]
    n_transcribed = sum(bool(m.get("slug")) for m in meetings)
    first, last = years(meetings)
    # Recordings are counted once, above; "documents" are the rest (agendas, decks, minutes...).
    n_docs = sum(d["kind"] != "recording" for m in meetings for _, d in m["documents"])
    source = esc(config["source"])
    return f"""<p class="lede">Every public meeting of the City&rsquo;s Report and Advisory Board Review Commission (RABRC) listed on <a href="{source}">its page on nyc.gov</a> (copied on {long_date(config['source_copied'])}): {len(meetings)} meetings from {first} to {last}, with the City&rsquo;s recordings, our transcripts of the {n_transcribed} whose recordings the City posted, and {n_docs} documents. The recordings and documents are public records posted by the NYC Mayor&rsquo;s Office of Operations; the testimony was written by the agencies and organizations named on it.</p>
<p class="lede">The commission is a City body chaired by the director of the Mayor&rsquo;s Office of Operations. It is not a Council committee, though the Council has seats on it.</p>"""


def latest_box(m: dict) -> str:
    """The newest meeting, near the top of the page: its name, then its date and time and its place on
    lines of their own. "Latest", not "upcoming": a static page would go stale the day after."""
    day = time.strptime(m["date"], "%Y-%m-%d") if len(m["date"]) == 10 else None
    date_line = (time.strftime("%A", day) + ", " if day else "") + names.when(
        m.get("date_label") or names.long_date(m["date"]), m.get("time", ""), m.get("end", ""))
    place = m.get("place_lines") or [p for p in (m.get("place"),) if p]
    lines = "<br>".join(esc(x) for x in [date_line, *place])
    status = (f'<p><a href="{esc(m["page"])}">Transcript, speakers and documents</a></p>' if m.get("slug")
              else f'<p class="meta">{esc(m["recording"])}</p>')
    disclosure = f'<p>{esc(m["disclosure"])}</p>' if m.get("disclosure") else ""
    return f"""<section class="card latest" aria-labelledby="latest-h">
<h2 id="latest-h">Latest meeting</h2>
<p><strong><a href="#{esc(m['anchor'])}">{esc(m['name'])}</a></strong></p>
<p>{lines}</p>
{status}
{disclosure}
{to_top()}
</section>"""


def intro(ctx: dict) -> str:
    return f"""{latest_box(ctx["meetings"][0])}
<ul class="lede links">
<li><a href="#what">What the commission does</a></li>
<li><a href="#meetings">Every meeting on this site, newest first</a></li>
<li><a href="#reports">Reports the commission reviewed</a></li>
<li><a href="#limits">Known limits of the transcripts</a></li>
</ul>

{charter_html(ctx["config"])}
{to_top()}"""


def meetings_note(ctx: dict) -> str:
    return ("<p class=\"lede\">Each document links to our copy and to the City&rsquo;s. Meetings with a recording link "
            "to our transcript; its speakers, captions and data are under &ldquo;Speakers and downloads&rdquo;.</p>")


def documents(ctx: dict) -> str:
    meetings = ctx["meetings"]
    reports = read_reports()
    titles = {m["date"]: m["name"] for m in meetings}
    missing = sorted({r["meeting_date"] for r in reports} - set(titles))
    if missing:
        bh.die(f"{reports_path().name} has rows for {', '.join(missing)}, which is no meeting on the page")
    caveats = "".join(f"<li>{c}</li>" for c in REPORT_CAVEATS)
    return f"""
<h2 id="reports">Reports the commission reviewed</h2>
<div class="note">
<p><strong>AI assistants compiled this table from the meetings&rsquo; documents and transcripts. BetaNYC staff have not reviewed it.</strong> Check the source PDF before relying on a row.</p>
</div>
<p class="lede">{len(reports)} rows from {len(titles.keys() & {r['meeting_date'] for r in reports})} meetings. Download them: <a href="reports-reviewed.csv" download><code>reports-reviewed.csv</code></a>.</p>
{reports_html(reports, titles, pdf_links(meetings))}
<h3 id="reports-limits">What to know about this table</h3>
<ul class="lede">{caveats}</ul>
{to_top()}"""


def search_records(ctx: dict) -> list[dict]:
    """One site-search record per row of the reports table (scripts/build_search.py). Each links to the
    table on this page; the result says which meeting's group the row is under."""
    slug = ctx["body"]["slug"]
    titles = {m["date"]: m["name"] for m in ctx["meetings"]}
    out = []
    for n, r in enumerate(read_reports()):
        label = titles.get(r["meeting_date"]) or long_date(r["meeting_date"])
        detail = f"Report the commission reviewed, under {label}: {r['proposal']}" + (f"; {r['outcome']}" if r["outcome"] else "")
        words = " ".join(x for x in (r["report"], r["legal_citation"], r["agency"], r["proposal"], r["outcome"],
                                      label, r["meeting_date"]) if x)
        out.append({"type": "report", "url": f"{slug}/index.html#reports-{n}", "href": f"{slug}/index.html#reports",
                    "title": r["report"], "content": words, "detail": detail, "label": "Report reviewed",
                    "date": r["meeting_date"]})
    return out


def after(ctx: dict) -> str:
    return f"""
{caveats_html(ctx["meetings"])}
{to_top()}"""
