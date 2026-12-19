#!/usr/bin/env python3
"""Every page uses the New York State Design System (NYSDS, issue #76).

Python 3.11 to 3.14, standard library only. No network access.

    python3 scripts/check_nysds.py           # exit 1, with one line per problem, if a page lacks NYSDS
    python3 scripts/check_nysds.py --list [root]   # the pages the accessibility check visits, one per line

The site serves NYSDS from the repository, not a CDN: `assets/nysds/` holds the stylesheet and the
components script, copied unchanged from the npm packages `@nysds/styles` and `@nysds/components`
at the exact version in `assets/nysds/nysds.json`, with their sha256. This check fails when:

- a vendored file is missing or differs from its recorded sha256 (an edit by mistake, or a half-done
  version update);
- a generated page does not load the NYSDS stylesheet, the BetaNYC theme for it
  (`assets/nysds-betanyc.css`) and the NYSDS script, each by a path that reaches the vendored file.

Forwarding pages (a meta refresh to a page's new address, from moved.json) are not checked: a reader
never sees one. They are also left out of `--list`, which scripts/a11y_check.mjs reads for the
accessibility check. 404.html is served by GitHub Pages at any depth, so it names the files by their
path from the domain root (`/assets/...`; the site is at https://transcripts.beta.nyc/).
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import sys
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NYSDS_DIR = "assets/nysds/"
MANIFEST = NYSDS_DIR + "nysds.json"
NYSDS_CSS = NYSDS_DIR + "nysds-full.min.css"
NYSDS_JS = NYSDS_DIR + "nysds.js"
THEME_CSS = "assets/nysds-betanyc.css"
# GitHub Pages serves the site under this path; 404.html links by it.
SITE_PATH = "/"
# Folders that hold no generated pages.
SKIP_DIRS = {".git", "scripts", "tests", "node_modules", "assets", "docs", "lexicon", "pagefind"}


class _Head(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.styles: list[str] = []
        self.modules: list[str] = []
        self.refresh = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "link" and "stylesheet" in a.get("rel", "").split():
            self.styles.append(a.get("href", ""))
        elif tag == "script" and a.get("type") == "module" and a.get("src"):
            self.modules.append(a["src"])
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            self.refresh = True


def parse(path: Path) -> _Head:
    p = _Head()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def html_pages(repo: Path = REPO) -> list[Path]:
    """Every HTML page of the site, forwarding pages included."""
    repo = Path(repo)
    return sorted(p for p in repo.rglob("*.html") if not SKIP_DIRS & set(p.relative_to(repo).parts[:-1]))


def is_forward(path: Path) -> bool:
    return parse(path).refresh


def checked_pages(repo: Path = REPO) -> list[Path]:
    """The pages a reader sees: every page except forwarding pages."""
    return [p for p in html_pages(repo) if not is_forward(p)]


def resolve(repo: Path, page: Path, ref: str) -> str | None:
    """The file a link on `page` names, relative to the repository root; None for an outside URL."""
    if "://" in ref or ref.startswith("//"):
        return None
    ref = ref.split("#", 1)[0].split("?", 1)[0]
    if ref.startswith(SITE_PATH):
        return ref[len(SITE_PATH):]
    if ref.startswith("/"):
        return None
    base = page.relative_to(repo).parent.as_posix()
    return posixpath.normpath(posixpath.join(base, ref)) if base != "." else posixpath.normpath(ref)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vendored_problems(repo: Path = REPO) -> list[str]:
    repo = Path(repo)
    man = repo / MANIFEST
    if not man.is_file():
        return [f"{MANIFEST}: missing"]
    files = json.loads(man.read_text(encoding="utf-8")).get("files", {})
    out = []
    for need in (Path(NYSDS_CSS).name, Path(NYSDS_JS).name):
        if need not in files:
            out.append(f"{MANIFEST}: no sha256 for {need}")
    for name, digest in sorted(files.items()):
        f = repo / NYSDS_DIR / name
        if not f.is_file():
            out.append(f"{NYSDS_DIR}{name}: missing")
        elif sha256(f) != digest:
            out.append(f"{NYSDS_DIR}{name}: sha256 differs from {MANIFEST} (vendored files are copied unchanged)")
    if not (repo / THEME_CSS).is_file():
        out.append(f"{THEME_CSS}: missing")
    return out


def page_problems(repo: Path, page: Path) -> list[str]:
    head = parse(page)
    rel = page.relative_to(repo).as_posix()
    styles = [resolve(repo, page, h) for h in head.styles]
    modules = [resolve(repo, page, s) for s in head.modules]
    out = []
    for want, have, kind in ((NYSDS_CSS, styles, "stylesheet"), (THEME_CSS, styles, "stylesheet"),
                             (NYSDS_JS, modules, "module script")):
        if want not in have:
            out.append(f"{rel}: does not load the {kind} {want}")
    if NYSDS_CSS in styles and THEME_CSS in styles and styles.index(THEME_CSS) < styles.index(NYSDS_CSS):
        out.append(f"{rel}: {THEME_CSS} must come after {NYSDS_CSS}, so its tokens win")
    return out


def problems(repo: Path = REPO) -> list[str]:
    repo = Path(os.path.abspath(repo))
    out = vendored_problems(repo)
    for page in checked_pages(repo):
        out += page_problems(repo, page)
    return out


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--list"] and len(argv) <= 3:
        root = Path(os.path.abspath(argv[2])) if len(argv) == 3 else REPO
        for p in checked_pages(root):
            print(p.relative_to(root).as_posix())
        return 0
    if argv[1:]:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    found = problems(REPO)
    for line in found:
        print(line)
    n = len(checked_pages(REPO))
    print(f"check_nysds: {n} pages, {len(found)} problem(s)", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
