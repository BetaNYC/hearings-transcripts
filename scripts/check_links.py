#!/usr/bin/env python3
"""Check every relative link on the built site: each href and src in every HTML page must name a file
in the repository (a folder link must hold an index.html), and a #anchor on a page of this site must
be an id on that page.

Python 3.11 to 3.14, standard library only. No network access: https:, mailto: and other absolute
links are not followed.

    python3 scripts/check_links.py          # prints each broken link; exit 1 if there is one

scripts/test_bodies.py runs the same check.
"""

from __future__ import annotations

import os
import sys
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "scripts", "tests", "node_modules", "assets"}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        for key in ("href", "src"):
            if a.get(key) is not None:
                self.links.append(a[key])


def html_pages(repo: Path) -> list[Path]:
    return sorted(p for p in repo.rglob("*.html") if not SKIP_DIRS & set(p.relative_to(repo).parts[:-1]))


def parse(path: Path) -> Page:
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def broken_links(repo: Path = REPO) -> list[str]:
    """'page: link (why)' for every relative link that does not resolve. 404.html is skipped: GitHub Pages
    serves it at any depth, so it links only to absolute URLs."""
    repo = Path(os.path.abspath(repo))
    parsed: dict[Path, Page] = {}

    def page(path: Path) -> Page:
        if path not in parsed:
            parsed[path] = parse(path)
        return parsed[path]

    out = []
    for src in html_pages(repo):
        if src.name == "404.html" and src.parent == repo:
            continue
        rel_src = src.relative_to(repo).as_posix()
        for link in page(src).links:
            if not link or link.startswith(("https:", "http:", "mailto:", "data:", "javascript:", "//")):
                continue
            if link.startswith("/"):
                out.append(f"{rel_src}: {link} (site-absolute: breaks on the project path)")
                continue
            path, _, anchor = urllib.parse.unquote(link.split("?", 1)[0]).partition("#")
            # normpath, not resolve(): a linked file stays inside the site even when it is a symlink.
            target = src if not path else Path(os.path.normpath(src.parent / path))
            if path.endswith("/") or (target.is_dir()):
                target = target / "index.html"
            if not target.is_relative_to(repo):
                out.append(f"{rel_src}: {link} (outside the site)")
                continue
            if not target.is_file():
                out.append(f"{rel_src}: {link} (no such file)")
                continue
            if anchor and target.suffix == ".html" and anchor not in page(target).ids:
                out.append(f"{rel_src}: {link} (no id {anchor!r} on that page)")
    return out


def main() -> int:
    bad = broken_links()
    for b in bad:
        print(b)
    print(f"{len(html_pages(REPO))} pages checked, {len(bad)} broken links", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
