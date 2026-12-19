"""How the pages name a meeting, and how they write its date and time. One place for every builder.

Python 3.11 to 3.14, standard library only. No network access.

A Council hearing is named by its Legistar title, unchanged. Every other body's meeting is named date
first, then the City's own name for it: "December 18, 2026: Public Meeting #16". The City's name is
kept word for word, except that a leading year equal to the meeting's year ("2021 Public Hearing" on
December 10, 2021) or a leading copy of the date ("November 19, 2012, Meeting") is dropped, because
the date now says it. A year that differs is kept: the City's "2020 Public Hearing" was held on
January 27, 2021, so it stays "January 27, 2021: 2020 Public Hearing".
"""

from __future__ import annotations

import re
import time

COUNCIL_BODY_KIND = "Council"  # body_kind when a meeting's metadata has none


def long_date(iso: str) -> str:
    """'2024-12-13' -> 'December 13, 2024'; '2018-12' -> 'December 2018'; '2018' -> '2018'."""
    if re.fullmatch(r"\d{4}", iso):
        return iso
    if re.fullmatch(r"\d{4}-\d{2}", iso):
        d = time.strptime(iso, "%Y-%m")
        return f"{time.strftime('%B', d)} {d.tm_year}"
    d = time.strptime(iso, "%Y-%m-%d")
    return f"{time.strftime('%B', d)} {d.tm_mday}, {d.tm_year}"


def clock(hhmm: str) -> str:
    """'14:00' -> '2:00 pm' (BetaNYC's style on the pages: lower case, no periods)."""
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def when(date_label: str, start: str = "", end: str = "", place: str = "") -> str:
    """A meeting's date, time and place in one line: 'September 28, 2022, 2:00 pm to 3:00 pm, 100 Gold
    Street'. Every part after the date is optional."""
    times = clock(start) + (f" to {clock(end)}" if end else "") if start else ""
    return ", ".join(x for x in (date_label, times, place) if x)


def meeting_name(title: str, date: str, *, council: bool = False, date_label: str = "") -> str:
    """The name the pages give a meeting (see the module docstring). `date_label` replaces the written
    date when the City gives no exact one (the 2018 public hearing)."""
    if council:
        return title
    label = date_label or long_date(date)
    name = title
    if name.startswith(label):
        name = name[len(label):].lstrip(" ,:")
    m = re.match(r"(\d{4}) ", name)
    if m and m.group(1) == date[:4]:
        name = name[m.end():]
    return f"{label}: {name}"


def meeting_name_of(meta: dict) -> str:
    """meeting_name() for a built meeting's metadata (hearing.json): no body_kind means the Council."""
    council = (meta.get("body_kind") or COUNCIL_BODY_KIND) == COUNCIL_BODY_KIND
    return meeting_name(meta["title"], meta["date"], council=council, date_label=meta.get("date_label", ""))
