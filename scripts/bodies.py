"""The body registry (bodies.json at the repository root) and where each meeting's folder lives.

Python 3.11 to 3.14, standard library only. No network access.

Every body whose meetings the site publishes (the NYC Council, the RABRC, any later City body) is one
row of bodies.json. A body's meetings live under a folder at the site root named by the body's slug,
one folder per meeting: `<body slug>/<meeting folder>/`. The meeting folder is the meeting's slug
(scripts/meta/<slug>.json, hearing.json "slug") with the body's `meeting_suffix` removed, so the
RABRC meeting `2021-01-27-rabrc` lives in `rabrc/2021-01-27/` and the Council hearing
`2026-09-30-technology-311` in `council/2026-09-30-technology-311/`. A meeting's body is its
metadata's `body_kind` (absent means Council).

Adding a body is a new row here, its meetings' folders and their metadata: no code change. The
builders (build_hearing.py, build_bodies.py, build_panels.py, build_wordclouds.py, build_qa.py) find
meetings through this module.

moved.json at the root lists meeting folders that moved (old path -> new path). write_forwards()
writes a small forwarding page at each old address and 404.html, which forwards any other old link.

Every function takes the site root (`repo`), so the tests can build a site in a temporary folder.
A temporary site without its own bodies.json uses this repository's.
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from pathlib import Path

from feedback import SITE_NAME

REAL_REPO = Path(__file__).resolve().parent.parent
REGISTRY = "bodies.json"
MOVED = "moved.json"
SITE = "https://betanyc.github.io/hearings-transcripts/"
COUNCIL_KIND = "Council"  # a meeting whose metadata has no body_kind

REQUIRED = ("slug", "kind", "name", "short_name", "meeting_noun", "source", "source_name", "description",
            "order", "all_link")
OPTIONAL = ("meeting_suffix", "readme_link", "page_config", "page_extras", "documents")
SLUG_RE = re.compile(r"^[a-z][a-z0-9-]*$")
# Folders at the site root that are not bodies, and "hearings", which only holds forwarding pages.
RESERVED = {"assets", "docs", "lexicon", "scripts", "tests", "hearings", "media", "transcript", "documents"}


class RegistryError(ValueError):
    """bodies.json or moved.json is wrong, or a meeting folder does not match the registry."""


def registry_path(repo: Path) -> Path:
    own = Path(repo) / REGISTRY
    return own if own.is_file() else REAL_REPO / REGISTRY


def check(rows: object) -> list[dict]:
    """The registry's rows, validated, in page order. Raises RegistryError on the first problem."""
    if not isinstance(rows, list) or not rows:
        raise RegistryError(f"{REGISTRY}: bodies must be a non-empty list")
    seen: dict[str, set] = {"slug": set(), "kind": set(), "order": set()}
    for n, b in enumerate(rows):
        where = f"{REGISTRY} row {n + 1}"
        if not isinstance(b, dict):
            raise RegistryError(f"{where}: must be an object")
        missing = [k for k in REQUIRED if k not in b]
        if missing:
            raise RegistryError(f"{where}: missing {', '.join(missing)}")
        unknown = sorted(set(b) - set(REQUIRED) - set(OPTIONAL))
        if unknown:
            raise RegistryError(f"{where}: unknown field {', '.join(unknown)}")
        for k in REQUIRED:
            if k != "order" and not (isinstance(b[k], str) and b[k].strip()):
                raise RegistryError(f"{where}: {k} must be a non-empty string")
        if not isinstance(b["order"], int) or isinstance(b["order"], bool):
            raise RegistryError(f"{where}: order must be a whole number")
        if not SLUG_RE.match(b["slug"]) or b["slug"] in RESERVED:
            raise RegistryError(f"{where}: slug {b['slug']!r} must be lower case letters, digits and hyphens, "
                                f"and not one of {', '.join(sorted(RESERVED))}")
        if not b["source"].startswith("https://"):
            raise RegistryError(f"{where}: source must be an https URL")
        suffix = b.get("meeting_suffix", "")
        if not isinstance(suffix, str) or (suffix and not SLUG_RE.match("x" + suffix)) or (suffix and not suffix.startswith("-")):
            raise RegistryError(f"{where}: meeting_suffix must be empty or start with '-'")
        for k in ("slug", "kind", "order"):
            if b[k] in seen[k]:
                raise RegistryError(f"{where}: {k} {b[k]!r} is used by another body")
            seen[k].add(b[k])
    if COUNCIL_KIND not in seen["kind"]:
        raise RegistryError(f"{REGISTRY}: needs the {COUNCIL_KIND} body (meetings with no body_kind belong to it)")
    return sorted(rows, key=lambda b: b["order"])


_cache: dict[tuple[str, int], list[dict]] = {}


def load(repo: Path) -> list[dict]:
    """Every body, in page order."""
    path = registry_path(repo)
    key = (str(path), path.stat().st_mtime_ns)
    if key not in _cache:
        _cache[key] = check(json.loads(path.read_text(encoding="utf-8")).get("bodies"))
    return [dict(b) for b in _cache[key]]


def kind_of(meta: dict) -> str:
    return meta.get("body_kind") or COUNCIL_KIND


def by_kind(repo: Path, kind: str) -> dict:
    for b in load(repo):
        if b["kind"] == kind:
            return b
    raise RegistryError(f"body_kind {kind!r} is not in {REGISTRY}: add a row for the body first")


def by_slug(repo: Path, slug: str) -> dict:
    for b in load(repo):
        if b["slug"] == slug:
            return b
    raise RegistryError(f"no body {slug!r} in {REGISTRY}")


def body_of(repo: Path, meta: dict) -> dict:
    return by_kind(repo, kind_of(meta))


def folder_name(body: dict, slug: str) -> str:
    """The meeting's folder under its body's folder: the slug without the body's meeting_suffix."""
    suffix = body.get("meeting_suffix", "")
    return slug[:-len(suffix)] if suffix and slug.endswith(suffix) and len(slug) > len(suffix) else slug


def meeting_rel(repo: Path, meta: dict) -> str:
    """The meeting's folder relative to the site root, with a trailing slash: "council/<slug>/"."""
    body = body_of(repo, meta)
    return f"{body['slug']}/{folder_name(body, meta['slug'])}/"


def meeting_dir(repo: Path, meta: dict) -> Path:
    return Path(repo) / meeting_rel(repo, meta)


def meetings(repo: Path) -> list[tuple[dict, str, Path]]:
    """(body, slug, folder) for every built meeting (a folder with hearing.json), body by body. Raises
    RegistryError when a meeting sits in another body's folder or in a folder its slug does not name."""
    out = []
    for body in load(repo):
        for hj in sorted((Path(repo) / body["slug"]).glob("*/hearing.json")):
            meta = json.loads(hj.read_text(encoding="utf-8"))
            slug = meta.get("slug", "")
            if kind_of(meta) != body["kind"]:
                raise RegistryError(f"{hj.parent.relative_to(repo).as_posix()}: body_kind {kind_of(meta)!r} "
                                    f"is not {body['kind']!r}, the body of {body['slug']}/")
            if folder_name(body, slug) != hj.parent.name:
                raise RegistryError(f"{hj.parent.relative_to(repo).as_posix()}: slug {slug!r} belongs in "
                                    f"{body['slug']}/{folder_name(body, slug)}/")
            out.append((body, slug, hj.parent))
    return out


def find(repo: Path, slug: str) -> Path | None:
    """The folder of the built meeting with this slug, or None."""
    for body in load(repo):
        d = Path(repo) / body["slug"] / folder_name(body, slug)
        hj = d / "hearing.json"
        if hj.is_file() and json.loads(hj.read_text(encoding="utf-8")).get("slug") == slug:
            return d
    return None


def find_or_plan(repo: Path, slug: str) -> Path:
    """The meeting's folder: the built one, else where its scripts/meta/<slug>.json puts it."""
    d = find(repo, slug)
    if d is not None:
        return d
    meta_file = Path(repo) / "scripts" / "meta" / f"{slug}.json"
    if not meta_file.is_file():
        meta_file = REAL_REPO / "scripts" / "meta" / f"{slug}.json"
    if not meta_file.is_file():
        raise RegistryError(f"no meeting {slug!r}: no folder under any body in {REGISTRY} and no scripts/meta/{slug}.json")
    return meeting_dir(repo, json.loads(meta_file.read_text(encoding="utf-8")))


def meeting_rel_of(repo: Path, slug: str) -> str:
    """A meeting's folder relative to the site root, with a trailing slash, from its slug."""
    return find_or_plan(repo, slug).relative_to(repo).as_posix() + "/"


def meeting_page(repo: Path, slug: str) -> str:
    """A meeting's own page (its speakers, downloads and documents), as an href from the site root:
    <body>/<meeting>/index.html."""
    return meeting_rel_of(repo, slug) + "index.html"


# ---- forwarding pages for moved folders ---------------------------------------------------------
def moved(repo: Path) -> dict[str, str]:
    """old folder -> new folder, both relative to the site root with a trailing slash."""
    path = Path(repo) / MOVED
    if not path.is_file():
        return {}
    rows = json.loads(path.read_text(encoding="utf-8")).get("moved", {})
    for old, new in rows.items():
        if not (old.endswith("/") and new.endswith("/")) or old.startswith(("/", ".")) or ".." in old + new:
            raise RegistryError(f"{MOVED}: {old!r} -> {new!r}: both must be relative folders ending in /")
    return dict(sorted(rows.items()))


def forward_html(page_rel: str, target_rel: str) -> str:
    """A forwarding page at page_rel (relative to the site root) to target_rel. It goes at once (meta
    refresh, plus a script that keeps any #anchor), says where it went for anyone it does not move, and
    tells search engines the new address (canonical, noindex)."""
    depth = page_rel.count("/")
    href = "../" * depth + target_rel
    e = html.escape
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Moved · {e(SITE_NAME)} · BetaNYC</title>
<link rel="canonical" href="{e(SITE + target_rel)}">
<meta http-equiv="refresh" content="0; url={e(href)}">
<script>location.replace({json.dumps(href)} + location.hash);</script>
</head>
<body>
<p>This page has moved to <a href="{e(href)}">{e(SITE + target_rel)}</a>.</p>
</body>
</html>
"""


def forwards(repo: Path, folder_page) -> dict[str, str]:
    """Every forwarding page: old page (relative to the root) -> where it goes. For each moved folder,
    its old index.html goes to folder_page(new folder) (the meeting's page) and every HTML page now in
    the new folder gets a forward at its old address."""
    out = {}
    for old, new in moved(repo).items():
        new_dir = Path(repo) / new
        if not new_dir.is_dir():
            raise RegistryError(f"{MOVED}: {new} does not exist")
        out[old + "index.html"] = folder_page(new)
        for p in sorted(new_dir.rglob("*.html")):
            rel = p.relative_to(new_dir).as_posix()
            if rel != "index.html":
                out[old + rel] = new + rel
    return out


NOT_FOUND = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Page not found · {site_name} · BetaNYC</title>
{nysds}
<style>body {{ font-family:Poppins, sans-serif; color:#414141; max-width:750px; margin:40px auto; padding:0 20px; line-height:1.6; }} a {{ color:#2359a8; }}</style>
<script>
// Folders that moved (moved.json): send an old link, a file inside a moved folder included, to its new address.
const MOVED = {moved};
(() => {{
  const p = location.pathname;
  for (const [o, n] of Object.entries(MOVED)) {{
    const key = '/' + o, bare = key.slice(0, -1);
    let i = p.indexOf(key), rest = '';
    if (i >= 0) rest = p.slice(i + key.length);
    else if (p.endsWith(bare)) i = p.length - bare.length;
    else continue;
    location.replace(p.slice(0, i + 1) + n + rest + location.search + location.hash);
    return;
  }}
}})();
</script>
</head>
<body>
<h1>Page not found</h1>
<p>There is no page at this address. The hearing and meeting folders moved on December 18, 2026: Council hearings are now under <code>council/</code> and RABRC meetings under <code>rabrc/</code>.</p>
<p><a href="{site}">Go to the front page</a> to find a hearing or meeting.</p>
</body>
</html>
"""


def not_found_html(repo: Path) -> str:
    # NYSDS (issue #76) by its path from the domain root: GitHub Pages serves this page at any depth.
    from site_menu import NYSDS_THEME, nysds_head  # noqa: PLC0415 (site_menu imports this module)
    root = urllib.parse.urlsplit(SITE).path
    nysds = nysds_head(root) + f'\n<link rel="stylesheet" href="{html.escape(root + NYSDS_THEME)}">'
    return NOT_FOUND.format(nysds=nysds, moved=json.dumps(moved(repo), ensure_ascii=False, sort_keys=True), site=html.escape(SITE), site_name=html.escape(SITE_NAME))


def write_forwards(repo: Path, folder_page, write) -> int:
    """Write every forwarding page and 404.html with write(path, text). Returns how many forwards."""
    pages = forwards(repo, folder_page)
    for old, target in pages.items():
        write(Path(repo) / old, forward_html(old, target))
    write(Path(repo) / "404.html", not_found_html(repo))
    return len(pages)
