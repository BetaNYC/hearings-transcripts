#!/usr/bin/env python3
"""Paced HTTP for the NYC Council's websites. Every script that calls them goes through here.

Python 3.11 to 3.15, standard library only.

The rule (Noel Hidalgo, BetaNYC, 2026-12-02), for webapi.legistar.com, the Council's Legistar
file hosts, councilnyc.viebit.com and vbfast-vod.viebit.com:

- one request at a time;
- at least MIN_GAP_SEC (2 seconds) from the end of one request to the start of the next;
- a 403 or a 429 stops the run at once. No retry, not even later in the same run. The caller
  reports the URL and the code, and a person decides what happens next.

None of these sites publishes a rate limit, so this is BetaNYC's own rule, not theirs.

`paced_urlopen()` is a drop-in for `urllib.request.urlopen(req, timeout=...)`. The pacing clock
is per process and starts when a response is closed, so a long download counts as one request
and the 2 seconds start after it ends. Use each response in a `with` block: opening a second
request while one is still open raises, which is how "one at a time" is enforced.
"""

from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request

MIN_GAP_SEC = 2.0
STOP_CODES = (403, 429)
COUNCIL_HOSTS = {
    "webapi.legistar.com", "legistar.council.nyc.gov", "nyc.legistar.com", "nyc.legistar1.com",
    "councilnyc.viebit.com", "vbfast-vod.viebit.com",
}
EXIT_BLOCKED = 4  # exit code a fetch script uses after CouncilBlocked


class CouncilBlocked(RuntimeError):
    """A Council site answered 403 or 429. Not an OSError, so no retry loop catches it."""

    def __init__(self, url: str, code: int, said: str = ""):
        self.url, self.code, self.said = redact(url), code, said
        super().__init__(f"{urllib.parse.urlparse(url).hostname} answered {code} for {self.url}; "
                         f"stopping without a retry (BetaNYC pacing rule). Wait, then ask a person."
                         + (f" The site said: {said}" if said else ""))


def refusal_text(err: urllib.error.HTTPError, url: str, limit: int = 300) -> str:
    """The first words of a refusal page as one line, so a person can tell a bad token from a
    blocked client. The token never survives, in any spelling. Empty if the page can't be read."""
    try:
        body = err.read(4096).decode("utf-8", "replace")
    except Exception:  # the refusal itself matters more than its page
        return ""
    text = html.unescape(re.sub(r"<[^>]*>", " ", body))
    tokens = {v for k, v in urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)
              if k.lower() == "token" and v}

    def clean(t: str) -> str:
        t = re.sub(r"(?i)(token(?:=|%(?:25)*3D))[^\s&\"'<>]+", r"\1REDACTED", t)
        for v in tokens:
            for form in (v, urllib.parse.quote(v, safe=""), urllib.parse.quote(v), urllib.parse.quote_plus(v)):
                t = re.sub(re.escape(form), "REDACTED", t, flags=re.I)
        return t

    # The page may quote our URL encoded once, twice or more: clean every layer, then drop the page
    # if there are still layers left to open.
    text = clean(text)
    for _ in range(5):
        opened = clean(html.unescape(urllib.parse.unquote(text)))
        if opened == text:
            break
        text = opened
    else:
        return ""
    return " ".join(text.split())[:limit]


def redact(url: str) -> str:
    """Drop a `token` query parameter so a Legistar token never reaches a log or a message."""
    p = urllib.parse.urlparse(url)
    q = [(k, "REDACTED" if k.lower() == "token" else v) for k, v in urllib.parse.parse_qsl(p.query)]
    return urllib.parse.urlunparse(p._replace(query=urllib.parse.urlencode(q)))


class _Pacer:
    def __init__(self, clock=time.monotonic, sleep=time.sleep, gap: float = MIN_GAP_SEC):
        self.clock, self.sleep, self.gap = clock, sleep, gap
        self.last_end: float | None = None
        self.busy = False

    def wait_turn(self) -> float:
        """Sleep until the gap since the last request has passed. Returns seconds slept."""
        if self.busy:
            raise RuntimeError("a Council request is still open; requests must be one at a time")
        if self.last_end is None:
            return 0.0
        wait = self.gap - (self.clock() - self.last_end)
        if wait > 0:
            self.sleep(wait)
            return wait
        return 0.0

    def done(self) -> None:
        self.busy = False
        self.last_end = self.clock()


PACER = _Pacer()


class _Response:
    """Wraps a urllib response so closing it stamps the pacing clock."""

    def __init__(self, resp, pacer: _Pacer):
        self._r, self._p, self._closed = resp, pacer, False

    def __getattr__(self, name):
        return getattr(self._r, name)

    def read(self, *a):
        return self._r.read(*a)

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._r.close()
            finally:
                self._p.done()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def paced_urlopen(req, timeout: float = 60, pacer: _Pacer | None = None):
    """Open `req` (a Request or a URL) after the pacing gap. Raises CouncilBlocked on 403/429."""
    pacer = pacer or PACER
    url = req.full_url if isinstance(req, urllib.request.Request) else str(req)
    pacer.wait_turn()
    pacer.busy = True
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        pacer.done()
        if e.code in STOP_CODES:
            raise CouncilBlocked(url, e.code, refusal_text(e, url)) from None
        raise
    except BaseException:
        pacer.done()
        raise
    pacer.last_end = pacer.clock()  # counts from the start until the response is closed
    return _Response(resp, pacer)
