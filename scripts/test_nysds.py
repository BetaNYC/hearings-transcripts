"""Every page on the New York State Design System, with an accessibility check (issue #76):
scripts/check_nysds.py, the NYSDS pieces of the page frame (scripts/site_menu.py), and
scripts/a11y_check.mjs.

Standard library only. The two tests that run the accessibility check need Node.js, the packages in
scripts/package.json (npm ci --prefix scripts) and a Chrome; they are skipped where those are missing.
CI runs the full check in its own job.

Run from the repository root:  python3 -m unittest scripts/test_nysds.py -v
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import check_nysds as cn  # noqa: E402
import site_menu  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
NODE = shutil.which("node")
CHROMES = [os.environ.get("CHROME_PATH", ""), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser"]
HAS_A11Y = bool(NODE) and (SCRIPTS / "node_modules" / "axe-core").is_dir() and \
    (SCRIPTS / "node_modules" / "puppeteer-core").is_dir() and any(c and Path(c).is_file() for c in CHROMES)


def mini_site(root: Path, head: str, body: str = "<main id=\"main\"><h1>Hi</h1></main>") -> None:
    """A one-page site with the vendored NYSDS files and the theme, for the checker."""
    shutil.copytree(REPO / cn.NYSDS_DIR, root / cn.NYSDS_DIR)
    shutil.copy(REPO / cn.THEME_CSS, root / cn.THEME_CSS)
    (root / "index.html").write_text(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>T</title>{head}'
                                     f"</head><body>{body}</body></html>", encoding="utf-8")


class PublishedSite(unittest.TestCase):
    def test_every_page_loads_nysds_and_the_vendored_files_are_unchanged(self):
        self.assertEqual(cn.problems(REPO), [])

    def test_forwarding_pages_are_left_out_and_everything_else_is_checked(self):
        pages = cn.html_pages(REPO)
        checked = cn.checked_pages(REPO)
        forwards = set(bodies.forwards(REPO, lambda new: new + "index.html"))
        self.assertEqual({p.relative_to(REPO).as_posix() for p in pages} - {p.relative_to(REPO).as_posix() for p in checked},
                         forwards)
        for must in ("index.html", "about.html", "search.html", "whats-changed.html", "404.html", "rabrc/index.html"):
            self.assertIn(REPO / must, checked)

    def test_manifest_names_the_pinned_version_and_the_readme_agrees(self):
        man = json.loads((REPO / cn.MANIFEST).read_text(encoding="utf-8"))
        self.assertRegex(man["version"], r"^\d+\.\d+\.\d+$")  # exact, no range
        readme = (REPO / cn.NYSDS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"version **{man['version']}**", readme)
        for doc in ("README.md", "scripts/README.md"):
            self.assertIn(f"NYSDS {man['version']}", (REPO / doc).read_text(encoding="utf-8"), doc)
        for name, digest in man["files"].items():
            self.assertIn(f"`{digest}`", readme, name)
        self.assertTrue((REPO / cn.NYSDS_DIR / "LICENSE.md").is_file())

    def test_no_state_identity_on_any_page(self):
        """BetaNYC is not a State agency: no universal or agency header/footer, no State logo."""
        for page in cn.html_pages(REPO):
            text = page.read_text(encoding="utf-8")
            for tag in ("nys-unavheader", "nys-unavfooter", "nys-globalheader", "nys-globalfooter"):
                self.assertNotIn(f"<{tag}", text, f"{page}: {tag}")
            self.assertNotIn("nysLogo", text, page)

    def test_every_table_sits_in_nys_table(self):
        for page in cn.checked_pages(REPO):
            text = page.read_text(encoding="utf-8")
            self.assertEqual(len(re.findall(r"<table[\s>]", text)), text.count("<nys-table bordered><table"), page)

    def test_every_framed_page_uses_nysds_skip_link_with_a_plain_fallback(self):
        for page in cn.checked_pages(REPO):
            text = page.read_text(encoding="utf-8")
            if 'class="site-bar"' not in text:
                continue
            self.assertIn(site_menu.skip_link(), text, page)
            self.assertIn('id="main"', text, page)

    def test_theme_sets_nysds_theme_tokens_to_betanyc_blue(self):
        css = (REPO / cn.THEME_CSS).read_text(encoding="utf-8")
        self.assertRegex(css, r"--nys-color-theme:\s*#2359a8;")
        self.assertRegex(css, r"--nys-color-link:\s*#2359a8;")
        # The components the site uses work without JavaScript, so NYSDS's "hide until defined" is undone.
        self.assertIn("nys-skipnav:not(:defined), nys-table:not(:defined) { visibility: visible; }", css)
        self.assertNotIn("data-theme", re.sub(r"/\*.*?\*/", "", css, flags=re.S))  # no State agency theme


class Frame(unittest.TestCase):
    def test_head_order_nysds_then_template_then_theme(self):
        head = site_menu.site_head("../")
        order = [head.index(x) for x in ("../assets/nysds/nysds-full.min.css", "../assets/template/site.css",
                                         "../assets/search.css", "../assets/nysds-betanyc.css")]
        self.assertEqual(order, sorted(order))
        self.assertIn('<script type="module" src="../assets/nysds/nysds.js"></script>', head)

    def test_404_names_nysds_from_the_domain_root(self):
        text = bodies.not_found_html(REPO)
        self.assertIn('href="/assets/nysds/nysds-full.min.css"', text)
        self.assertIn('src="/assets/nysds/nysds.js"', text)
        self.assertIn('href="/assets/nysds-betanyc.css"', text)


class Checker(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def head(self, *, css=True, theme=True, js=True, theme_first=False) -> str:
        parts = []
        if css:
            parts.append('<link rel="stylesheet" href="assets/nysds/nysds-full.min.css">')
        if theme:
            parts.insert(0 if theme_first else len(parts), '<link rel="stylesheet" href="assets/nysds-betanyc.css">')
        if js:
            parts.append('<script type="module" src="assets/nysds/nysds.js"></script>')
        return "".join(parts)

    def test_a_complete_page_passes(self):
        mini_site(self.tmp, self.head())
        self.assertEqual(cn.problems(self.tmp), [])

    def test_each_missing_piece_is_named(self):
        for kw, missing in (({"css": False}, "nysds-full.min.css"), ({"theme": False}, "nysds-betanyc.css"),
                            ({"js": False}, "nysds.js")):
            with self.subTest(missing=missing):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                mini_site(self.tmp, self.head(**kw))
                found = cn.problems(self.tmp)
                self.assertEqual(len(found), 1, found)
                self.assertIn(missing, found[0])

    def test_theme_before_nysds_fails(self):
        mini_site(self.tmp, self.head(theme_first=True))
        self.assertEqual(len(cn.problems(self.tmp)), 1)

    def test_a_path_that_misses_the_file_fails(self):
        mini_site(self.tmp, self.head().replace('href="assets/nysds/', 'href="../assets/nysds/'))
        self.assertIn("nysds-full.min.css", cn.problems(self.tmp)[0])

    def test_a_cdn_copy_does_not_count(self):
        mini_site(self.tmp, self.head().replace('src="assets/nysds/nysds.js"',
                                                'src="https://cdn.jsdelivr.net/npm/@nysds/components/dist/nysds.js"'))
        self.assertIn("nysds.js", cn.problems(self.tmp)[0])

    def test_an_edited_vendored_file_fails(self):
        mini_site(self.tmp, self.head())
        with open(self.tmp / cn.NYSDS_CSS, "a", encoding="utf-8") as f:
            f.write("/* edit */")
        self.assertEqual(cn.problems(self.tmp), [f"{cn.NYSDS_CSS}: sha256 differs from {cn.MANIFEST} "
                                                 "(vendored files are copied unchanged)"])

    def test_forwarding_page_is_not_checked(self):
        mini_site(self.tmp, self.head())
        (self.tmp / "old").mkdir()
        (self.tmp / "old" / "index.html").write_text(bodies.forward_html("old/index.html", "index.html"), encoding="utf-8")
        self.assertEqual(cn.problems(self.tmp), [])
        self.assertEqual([p.name for p in cn.checked_pages(self.tmp)], ["index.html"])

    def test_resolve(self):
        page = self.tmp / "a" / "b.html"
        self.assertEqual(cn.resolve(self.tmp, page, "../assets/x.css?v=1#y"), "assets/x.css")
        self.assertEqual(cn.resolve(self.tmp, page, "/assets/x.css"), "assets/x.css")
        self.assertIsNone(cn.resolve(self.tmp, page, "https://example.org/x.css"))
        self.assertEqual(cn.resolve(self.tmp, page, "/elsewhere/x.css"), "elsewhere/x.css")


@unittest.skipUnless(HAS_A11Y, "needs Node.js, npm ci --prefix scripts, and Chrome")
class AccessibilityCheck(unittest.TestCase):
    def run_check(self, body: str) -> subprocess.CompletedProcess:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        mini_site(tmp, "", body)
        return subprocess.run([NODE, str(SCRIPTS / "a11y_check.mjs"), "--root", str(tmp), "--widths", "360"],
                              capture_output=True, text=True, timeout=180)

    def test_a_violation_fails_and_is_named_by_rule(self):
        r = self.run_check('<main id="main"><h1>Hi</h1><img src="x.png"><a href="x.html"></a></main>')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("image-alt", r.stdout)
        self.assertIn("link-name", r.stdout)

    def test_a_clean_page_passes(self):
        r = self.run_check('<main id="main"><h1>Hi</h1><p><a href="index.html">Home</a></p></main>')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("a11y_check: 0 violation(s)", r.stdout)

    @staticmethod
    def chart(shapes: str, text: str) -> str:
        return ('<main id="main"><h1>Hi</h1><p>A chart.</p>'
                f'<svg class="bars" width="300" height="60" viewBox="0 0 300 60">{shapes}{text}</svg></main>')

    def test_chart_text_too_faint_on_its_bar_fails(self):
        """Issue #98: axe leaves SVG text undecided; the script measures it against the shape under it."""
        r = self.run_check(self.chart('<rect x="0" y="0" width="300" height="60" fill="#999999"/>',
                                      '<text x="20" y="35" font-size="14" fill="#777777">faint words</text>'))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("color-contrast-measured", r.stdout)
        self.assertIn("FAIL 1: chart text in svg.bars", r.stdout)

    def test_readable_chart_text_passes_and_is_reported(self):
        # The thin line has a default black fill that is never painted: it must not count.
        r = self.run_check(self.chart('<line x1="0" y1="30" x2="300" y2="30" stroke="#e6e6e6"/>',
                                      '<text x="20" y="35" font-size="14" fill="#414141">clear words</text>'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pass: chart text in svg.bars: 1 element(s) on 1 page(s); lowest", r.stdout)
        self.assertIn("needs review (not failed): none", r.stdout)

    def test_chart_text_on_a_gradient_stays_undecided(self):
        r = self.run_check(self.chart('<defs><linearGradient id="g"><stop offset="0" stop-color="#000"/><stop offset="1" '
                                      'stop-color="#fff"/></linearGradient></defs><rect width="300" height="60" fill="url(#g)"/>',
                                      '<text x="20" y="35" font-size="14" fill="#414141">some words</text>'))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 UNDECIDED", r.stdout)
        self.assertIn("needs review (not failed): color-contrast 1", r.stdout)


if __name__ == "__main__":
    unittest.main()
