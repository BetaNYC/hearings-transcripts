"""The page frame every generated page carries: head links, top bar with the site menu, footer.

Python 3.11 to 3.14, standard library only. No network access.

The frame is BetaNYC's Pages template (BetaNYC/betanyc-pages-template): its `site.css`, `nav.js`
and logos are copied unchanged into `assets/template/` (see the README there), and the markup
below follows the template's `docs/index.html`. One helper for every builder (build_hearing.py,
build_panels.py, build_wordclouds.py, build_qa.py, build_bodies.py), so the frame is the same everywhere. `root` is
the relative path from the page to the site root: "" for index.html, "../../" for a hearing page,
"../../../" for a word-cloud page.

Every page is built on the New York State Design System (issue #76): site_head() loads NYSDS's
stylesheet and components from assets/nysds/ and BetaNYC's theme for it (assets/nysds-betanyc.css);
the skip link is NYSDS's <nys-skipnav> and tables sit in <nys-table>. The top bar stays plain HTML,
restyled with NYSDS tokens: NYSDS's header component is the State's agency header.

Below 782px wide the template's nav.js shows a Menu button and folds the links behind it. Without
JavaScript the button stays hidden and the links wrap under the site name.

The bar also holds the site's one search box (issue #73): a GET form to search.html (?q=), which
scripts/build_search.py builds with its index. It stays visible at every width, on its own row on a
phone. Its styles, and the search page's script, are in assets/search.css and assets/search.js.
"""

from __future__ import annotations

import html

import bodies
from feedback import (
    ABOUT_URL,
    CORRECTIONS_PAGE,
    GITHUB_REPO,
    SITE_NAME,
    WHATS_CHANGED_PAGE,
    feedback_html,
    whats_changed_link,
)

ABOUT_PAGE = "about.html"
# The menu has one link per body (bodies.json), to its page (scripts/build_bodies.py). Tests that build a
# site in a temporary folder can point this at it.
MENU_REPO = bodies.REAL_REPO
TEMPLATE = "assets/template/"
# The New York State Design System (issue #76), served from the repository (assets/nysds/README.md),
# and BetaNYC's theme for it. scripts/check_nysds.py fails when a page does not load all three.
NYSDS_CSS = "assets/nysds/nysds-full.min.css"
NYSDS_JS = "assets/nysds/nysds.js"
NYSDS_THEME = "assets/nysds-betanyc.css"
SEARCH_PAGE = "search.html"
SEARCH_PARAM = "q"
SEARCH_CSS = "assets/search.css"
# Whose the video, audio and documents are, on every page (footer).
PUBLIC_RECORDS = ("The video, audio and documents are public records, made or posted by the City body that held the "
                  "hearing or meeting (testimony belongs to its authors). Our license does not cover them.")
# SITE_NAME (feedback.py) is the site's one name. The short citation, in every page's footer (issue #78):
SHORT_CITATION = f"BetaNYC (2026). <em>{SITE_NAME}</em>. {GITHUB_REPO}"


def nysds_head(root: str) -> str:
    """The NYSDS stylesheet and components script. `root` may also be the site's path from the domain
    root ("/hearings-transcripts/"), for 404.html. The script is a module, so it runs after parsing,
    like a deferred script."""
    return (f'<link rel="stylesheet" href="{root}{NYSDS_CSS}">\n'
            f'<script type="module" src="{root}{NYSDS_JS}"></script>')


def site_head(root: str) -> str:
    """Favicon; NYSDS's stylesheet, then the template's, the search box's and BetaNYC's NYSDS theme
    (in that order, so the theme's tokens win); NYSDS's components and the template's menu script.
    Goes before the page's own <style>, so page-specific rules win."""
    return (f'<link rel="icon" href="{root}{TEMPLATE}favicon.svg" type="image/svg+xml">\n'
            f'<link rel="stylesheet" href="{root}{NYSDS_CSS}">\n'
            f'<link rel="stylesheet" href="{root}{TEMPLATE}site.css">\n'
            f'<link rel="stylesheet" href="{root}{SEARCH_CSS}">\n'
            f'<link rel="stylesheet" href="{root}{NYSDS_THEME}">\n'
            f'<script type="module" src="{root}{NYSDS_JS}"></script>\n'
            f'<script src="{root}{TEMPLATE}nav.js" defer></script>')


def skip_link() -> str:
    """NYSDS's skip link. The plain link inside is what a reader without JavaScript gets; once the
    component is defined it draws its own link and the inner one is not shown."""
    return '<nys-skipnav href="#main"><a class="skip" href="#main">Skip to content</a></nys-skipnav>'


def search_form(root: str) -> str:
    """The search box in the top bar. A real (visually hidden) label, a search landmark, and a plain GET
    form, so it leads to search.html?q=... with or without JavaScript."""
    return (f'<form class="site-search" role="search" action="{root}{SEARCH_PAGE}" method="get">'
            f'<label class="vh" for="site-search-q">Search this site</label>'
            f'<input type="search" id="site-search-q" name="{SEARCH_PARAM}" autocomplete="off" enterkeyhint="search" '
            f'placeholder="Search transcripts">'
            f'<button type="submit">Search</button></form>')


def home_href(root: str) -> str:
    """The link to the site's home page. It names index.html rather than the folder, so it also works
    in a downloaded copy of the site opened from disk, where a folder link shows a file listing."""
    return root + "index.html"


def site_header(root: str, current: str = "") -> str:
    """Skip link and the template's top bar. `current` is the menu href (relative to the root) of
    this page, marked aria-current."""
    items = ([("index.html", "Home")]
             + [(f"{b['slug']}/index.html", html.escape(b["short_name"])) for b in bodies.load(MENU_REPO)]
             + [(ABOUT_PAGE, "About"), (ABOUT_PAGE + "#dictionary", "Dictionary"),
                (WHATS_CHANGED_PAGE, "What&rsquo;s changed"), (CORRECTIONS_PAGE, "Report a correction")])
    here = ' aria-current="page"'
    links = "".join(f'<li><a href="{home_href(root) if href == "index.html" else root + href}"'
                    f'{here if href == current else ""}>{label}</a></li>' for href, label in items)
    return f"""{skip_link()}
<header class="site-bar" id="top" tabindex="-1">
  <div class="wrap">
    <a class="home" href="{home_href(root)}"><img src="{root}{TEMPLATE}betanyc-wordmark-white.svg" alt="BetaNYC" width="78" height="26"><span>{SITE_NAME}</span></a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-menu" hidden><svg aria-hidden="true" focusable="false" viewBox="0 0 20 20"><path d="M2 4h16M2 10h16M2 16h16" stroke="currentColor" stroke-width="2" fill="none"/></svg>Menu</button>
    <nav id="site-menu" aria-label="Site">
      <ul>{links}</ul>
    </nav>
    {search_form(root)}
  </div>
</header>"""


def site_footer(root: str, page_rel: str, hearing: dict | None = None) -> str:
    """The template's footer, with the report-a-mistake link for this page (scripts/feedback.py)
    and the license and citation line (the one place they appear, issue #78)."""
    hearings = "" if page_rel == "index.html" else f'<a href="{root}index.html">All transcripts</a> · '
    return (f'<footer><div class="wrap"><img class="wordmark" src="{root}{TEMPLATE}betanyc-wordmark-blue.svg" '
            f'alt="BetaNYC" width="90" height="30">{feedback_html(page_rel, hearing)}'
            f'<p>This site, <strong>{SITE_NAME}</strong>, is built by <a href="https://beta.nyc/">BetaNYC</a>, a project of the '
            f'Fund for the City of New York. <a href="{GITHUB_REPO}">Source code on GitHub</a>.</p>'
            f'<p>{hearings}<a href="{ABOUT_URL}">About this repository</a> · '
            f'<a href="{root}{CORRECTIONS_PAGE}">How to report a correction</a> · {whats_changed_link(root)}</p>'
            f'<p class="small">BetaNYC&rsquo;s transcripts, speaker labels, exports and the text of this site are licensed '
            f'<a href="{root}LICENSE-DATA">CC BY 4.0</a>; the code is <a href="{root}LICENSE">MIT</a>. {PUBLIC_RECORDS} '
            f'To cite, see <a href="{root}CITATION.cff">CITATION.cff</a>, or: {SHORT_CITATION}'
            f'</p></div></footer>')


# "Back to top" at the end of each section. The target is the top bar (id="top", tabindex="-1"),
# so following the link moves keyboard focus there too. Plain link: no JavaScript.
TO_TOP_CSS = """
.to-top-wrap { text-align:right; font-size:14px; line-height:20px; margin:12px 0 0; }
#top:focus { outline:none; }
"""


def to_top() -> str:
    return '<p class="to-top-wrap"><a href="#top" class="to-top"><span aria-hidden="true">&uarr;</span> Back to top</a></p>'
