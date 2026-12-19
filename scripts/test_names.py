"""One naming convention for RABRC meetings, and Public Meeting #16 as the latest meeting (issue #70).
scripts/names.py.

Standard library only. Reads the published files and writes nothing.

Run from the repository root:  python3 -m unittest scripts/test_names.py -v
"""

from __future__ import annotations

import html
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bodies  # noqa: E402
import build_bodies as bb  # noqa: E402
import names  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RABRC = bodies.by_slug(REPO, "rabrc")
# date first, a colon, then the City's own name
PATTERN = re.compile(r"^(?:[A-Z][a-z]+ \d{1,2}, \d{4}|[A-Z][a-z]+ \d{4}|\d{4}): \S.*$")
# The City's name for each meeting (its page, copied 2026-12-17) -> the name on our pages.
EXPECTED = {
    "Public Meeting #16": "December 18, 2026: Public Meeting #16",
    "Public Meeting #15": "December 13, 2024: Public Meeting #15",
    "Public Meeting #14": "June 15, 2023: Public Meeting #14",
    "Public Meeting #13": "January 11, 2023: Public Meeting #13",
    "Public Meeting #12": "September 28, 2022: Public Meeting #12",
    "Public Meeting #11": "July 13, 2022: Public Meeting #11",
    "Public Meeting #10": "March 31, 2022: Public Meeting #10",
    "2021 Public Hearing": "December 10, 2021: Public Hearing",
    "Public Meeting #9": "July 28, 2021: Public Meeting #9",
    "Public Meeting #8": "May 19, 2021: Public Meeting #8",
    "2020 Public Hearing": "January 27, 2021: 2020 Public Hearing",
    "2019 Public Hearing": "December 18, 2019: Public Hearing",
    "2018 Public Hearing": "2018: Public Hearing",
    "Public Meeting #4": "November 15, 2018: Public Meeting #4",
    "Public Meeting #3": "September 26, 2018: Public Meeting #3",
    "Public Meeting #2": "August 10, 2018: Public Meeting #2",
    "Public Kick-Off Meeting": "June 6, 2018: Public Kick-Off Meeting",
    "November 19, 2012, Meeting": "November 19, 2012: Meeting",
}


def text(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


class Formatter(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(names.meeting_name("2021 Public Hearing", "2021-12-10"), "December 10, 2021: Public Hearing")
        # A different year is the City's, not the date's: kept.
        self.assertEqual(names.meeting_name("2020 Public Hearing", "2021-01-27"), "January 27, 2021: 2020 Public Hearing")
        self.assertEqual(names.meeting_name("November 19, 2012, Meeting", "2012-11-19"), "November 19, 2012: Meeting")
        self.assertEqual(names.meeting_name("2018 Public Hearing", "2018-12", date_label="2018"), "2018: Public Hearing")
        self.assertEqual(names.meeting_name("Oversight - X", "2026-09-30", council=True), "Oversight - X")

    def test_times(self):
        self.assertEqual(names.clock("10:00"), "10:00 am")
        self.assertEqual(names.clock("12:30"), "12:30 pm")
        self.assertEqual(names.when("June 6, 2018", "13:00", "14:00", "253 Broadway"), "June 6, 2018, 1:00 pm to 2:00 pm, 253 Broadway")
        self.assertEqual(names.when("November 19, 2012"), "November 19, 2012")


class EveryRabrcMeeting(unittest.TestCase):
    def test_every_name_follows_the_convention(self):
        rows = bb.all_meetings(RABRC)
        self.assertEqual(len(rows), 18)
        self.assertEqual({m["title"]: m["name"] for m in rows}, EXPECTED)
        for m in rows:
            self.assertRegex(m["name"], PATTERN)

    def test_body_page_and_meeting_pages_use_the_name(self):
        page = html.unescape(text("rabrc/index.html"))
        for name in EXPECTED.values():
            self.assertIn(f">{name}</h3>", page)
        for _, slug, d in bodies.meetings(REPO):
            h = json.loads((d / "hearing.json").read_text(encoding="utf-8"))
            if h.get("body_kind") != "RABRC":
                continue
            p = html.unescape((d / "index.html").read_text(encoding="utf-8"))
            name = EXPECTED[h["title"]]
            self.assertIn(f"<title>{name} · RABRC · BetaNYC</title>", p, slug)
            self.assertIn(f">{name}</h1>", p, slug)
            self.assertTrue((d / "README.md").read_text(encoding="utf-8").startswith(
                f"# Report and Advisory Board Review Commission, {name}\n"), slug)
            self.assertIn(f"| {name} | [`{d.relative_to(REPO).as_posix()}/`]", text("README.md"), slug)

    def test_council_names_unchanged(self):
        for _, slug, d in bodies.meetings(REPO):
            h = json.loads((d / "hearing.json").read_text(encoding="utf-8"))
            if "body_kind" not in h:
                self.assertEqual(names.meeting_name_of(h), h["title"])
                self.assertIn(f">{html.escape(h['title'], quote=False)}</h1>", (d / "index.html").read_text(encoding="utf-8"))


class LatestMeeting(unittest.TestCase):
    def test_first_everywhere(self):
        page = text("rabrc/index.html")
        ids = re.findall(r'<h3 id="(m-[^"]+)"', page)
        self.assertEqual(ids[0], "m-2026-12-18")
        front = text("index.html").split('id="b-rabrc"', 1)[1].split("</ul>", 1)[0]
        first = re.search(r"<li><a href=\"([^\"]+)\">([^<]+)</a>", front)
        self.assertEqual(first.groups(), ("rabrc/index.html#m-2026-12-18", "December 18, 2026: Public Meeting #16"))

    def test_box_near_the_top(self):
        page = text("rabrc/index.html")
        box = page.split('<section class="card latest"', 1)[1].split("</section>", 1)[0]
        self.assertLess(page.index('class="card latest"'), page.index('id="what"'))
        self.assertIn('<h2 id="latest-h">Latest meeting</h2>', box)
        self.assertIn("<p>Friday, December 18, 2026, 10:00 am<br>Tweed Courthouse, 3rd Floor Conference Room<br>"
                      "52 Chambers Street, New York, NY</p>", box)
        self.assertIn("The City has not posted a recording or documents for this meeting yet.", box)
        self.assertIn("BetaNYC, which built these pages, testified at this meeting.", box)
        self.assertNotIn("pcoming", page)

    def test_one_time_style(self):
        """Every time on the RABRC page reads "2:00 pm" (no "AM", no "2:00 to 3:00 pm")."""
        page = text("rabrc/index.html")
        self.assertNotRegex(page, r"\d:\d\d ?[AP]M")
        self.assertNotRegex(page, r"\d:\d\d to \d")


if __name__ == "__main__":
    unittest.main()
