"""The "report a mistake" links that every generated page carries in its footer: an email to
lab@beta.nyc (no account needed) and a prefilled GitHub issue (needs a GitHub account).

Python 3.11 to 3.14, standard library only. No network access.

The link opens a new GitHub issue with the correction form (.github/ISSUE_TEMPLATE/correction.yml)
and fills in what the page already knows. URL query parameters, as documented by GitHub:

- `template`, `title`: "Creating an issue from a URL query",
  https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/creating-an-issue#creating-an-issue-from-a-url-query
- issue-form fields by their `id` ("the `id` is the canonical identifier for the field in URL
  query parameter prefills"), https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema#keys

No `labels` parameter: it needs permission to label, which most readers do not have, and the
repository has no correction label (checked with `gh label list` on 2026-10-19).
"""

from __future__ import annotations

import html
import urllib.parse

import names

GITHUB_REPO = "https://github.com/BetaNYC/hearings-transcripts"
# The site's one name: header, page titles, footer, forwarding and not-found pages, and the short
# citation (site_menu.py). README.md's heading and CITATION.cff's title must match it
# (scripts/test_bodies.py checks).
SITE_NAME = "NYC hearing and meeting transcripts"
ISSUES_NEW = GITHUB_REPO + "/issues/new"
SITE = "https://betanyc.github.io/hearings-transcripts/"
TEMPLATE = "correction.yml"  # .github/ISSUE_TEMPLATE/correction.yml; field ids below must match it
FIELD_HEARING, FIELD_PAGE = "hearing", "page"
TEXT = "See a mistake, a wrong name or a missing document?"


def repo_blob(path: str, anchor: str = "") -> str:
    """GitHub page for a file in the repository (main branch). Pages link Markdown here, not to
    the site copy: GitHub Pages serves a .md file as raw text/markdown, which shows unformatted
    source (or downloads) and cannot follow a #heading anchor. GitHub renders it, anchors included."""
    return f"{GITHUB_REPO}/blob/main/{path}" + (f"#{anchor}" if anchor else "")


ABOUT_URL = repo_blob("README.md")
# The "Report a correction" section of about.html: both ways to report, email and GitHub.
CORRECTIONS_PAGE = "about.html#corrections"
CORRECTIONS_EMAIL = "lab@beta.nyc"
CORRECTIONS_URL = repo_blob("README.md", "corrections")

# The What's changed page (BetaNYC's What's changed standard): hand-written at the site root,
# its list generated from WHATS-CHANGED.md by scripts/whats_changed.py. Every page's footer
# links to it.
WHATS_CHANGED_PAGE = "whats-changed.html"


def whats_changed_link(root: str) -> str:
    """Footer link to the What's changed page; `root` is the relative path to the site root
    ("" for index.html, "../../" for a hearing page)."""
    return f'<a href="{root}{WHATS_CHANGED_PAGE}">What&rsquo;s changed</a>'


def hearing_label(hearing: dict | None) -> str:
    if not hearing:
        return ""
    if (hearing.get("body_kind") or names.COUNCIL_BODY_KIND) == names.COUNCIL_BODY_KIND:
        return f"{hearing['date']}, {hearing['body']}: {hearing['title']}"
    return f"{hearing['body']}, {names.meeting_name_of(hearing)}"  # the name starts with the date


def issue_url(page_rel: str, hearing: dict | None) -> str:
    """New-issue URL for a page (path relative to the site root) of a hearing (None for pages
    that cover every hearing, such as index.html)."""
    page = SITE + page_rel
    what = f"{hearing['date']} {hearing['body'].removeprefix('NYC Council ')}" if hearing else "the site"
    params = {"template": TEMPLATE, "title": f"Correction: {what}, {page_rel}",
              FIELD_PAGE: page}
    if hearing:
        params[FIELD_HEARING] = hearing_label(hearing)
    return ISSUES_NEW + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def email_url(page_rel: str, hearing: dict | None) -> str:
    """mailto: link to lab@beta.nyc (RFC 6068: subject and body as percent-encoded query
    parameters). The subject names the hearing when there is one; the body asks for the
    timestamp and what is wrong."""
    if not hearing:
        subject = "Correction: hearing and meeting transcripts"
    elif (hearing.get("body_kind") or names.COUNCIL_BODY_KIND) == names.COUNCIL_BODY_KIND:
        subject = f"Correction: {hearing['title']} ({hearing['date']})"
    else:
        subject = f"Correction: {names.meeting_name_of(hearing)} ({hearing['body_kind']})"
    body = (f"Page: {SITE + page_rel}\n"
            + (f"Hearing or meeting: {hearing_label(hearing)}\n" if hearing else "Hearing or meeting: \n")
            + "Time in the video (for example 01:23:45): \nWhat is wrong, and what it should say: \n")
    return (f"mailto:{CORRECTIONS_EMAIL}?"
            + urllib.parse.urlencode({"subject": subject, "body": body}, quote_via=urllib.parse.quote))


def feedback_html(page_rel: str, hearing: dict | None) -> str:
    url = html.escape(issue_url(page_rel, hearing), quote=True)
    mail = html.escape(email_url(page_rel, hearing), quote=True)
    return (f'<p class="feedback">{html.escape(TEXT)} '
            f'<a href="{mail}">Email {CORRECTIONS_EMAIL}</a> (no account needed), or '
            f'<a href="{url}">open an issue on GitHub</a> (needs a GitHub account).</p>')
