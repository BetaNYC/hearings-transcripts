"""Tests for council_http.py: the pacing rule for the Council's websites.

Standard library only, no network. A fake clock stands in for time; a fake urlopen for the sites.
"""

from __future__ import annotations

import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import council_http as ch  # noqa: E402
import fetch_legistar as fl  # noqa: E402
import fetch_media as fm  # noqa: E402


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.slept: list[float] = []

    def clock(self):
        return self.now

    def sleep(self, s):
        self.slept.append(round(s, 3))
        self.now += s


class Body(io.BytesIO):
    status = 200
    headers: dict = {}

    def geturl(self):
        return "https://nyc.legistar1.com/x.pdf"


def http_error(url, code, body=b""):
    return urllib.error.HTTPError(url, code, "x", {}, io.BytesIO(body))


class PacingTest(unittest.TestCase):
    def setUp(self):
        self.fc = FakeClock()
        self.pacer = ch._Pacer(clock=self.fc.clock, sleep=self.fc.sleep)

    def test_first_request_does_not_wait_and_the_next_waits_two_seconds(self):
        with mock.patch.object(ch.urllib.request, "urlopen", lambda req, timeout: Body(b"a")):
            with ch.paced_urlopen("https://webapi.legistar.com/v1/nyc/events/1", pacer=self.pacer) as r:
                r.read()
            self.fc.now += 0.5
            with ch.paced_urlopen("https://webapi.legistar.com/v1/nyc/events/2", pacer=self.pacer):
                pass
        self.assertEqual(self.fc.slept, [1.5])

    def test_gap_counts_from_the_end_of_a_long_download(self):
        def slow(req, timeout):
            return Body(b"a")
        with mock.patch.object(ch.urllib.request, "urlopen", slow):
            with ch.paced_urlopen("https://vbfast-vod.viebit.com/a.mp4", pacer=self.pacer):
                self.fc.now += 600  # ten minutes streaming
            with ch.paced_urlopen("https://vbfast-vod.viebit.com/a.vtt", pacer=self.pacer):
                pass
        self.assertEqual(self.fc.slept, [2.0])

    def test_no_wait_when_the_gap_has_already_passed(self):
        with mock.patch.object(ch.urllib.request, "urlopen", lambda req, timeout: Body(b"")):
            with ch.paced_urlopen("https://councilnyc.viebit.com/vod/", pacer=self.pacer):
                pass
            self.fc.now += 5
            with ch.paced_urlopen("https://councilnyc.viebit.com/vod/", pacer=self.pacer):
                pass
        self.assertEqual(self.fc.slept, [])

    def test_two_open_requests_at_once_are_refused(self):
        with mock.patch.object(ch.urllib.request, "urlopen", lambda req, timeout: Body(b"")):
            with ch.paced_urlopen("https://councilnyc.viebit.com/vod/", pacer=self.pacer):
                with self.assertRaises(RuntimeError):
                    ch.paced_urlopen("https://councilnyc.viebit.com/vod/", pacer=self.pacer)

    def test_403_and_429_raise_blocked_and_are_not_os_errors(self):
        for code in (403, 429):
            url = "https://webapi.legistar.com/v1/nyc/events/1?token=SECRET"

            def boom(req, timeout, code=code):
                raise http_error(url, code)
            with mock.patch.object(ch.urllib.request, "urlopen", boom):
                with self.assertRaises(ch.CouncilBlocked) as cm:
                    ch.paced_urlopen(url, pacer=self.pacer)
            self.assertEqual(cm.exception.code, code)
            self.assertNotIsInstance(cm.exception, OSError)  # retry loops catch OSError only
            self.assertNotIn("SECRET", str(cm.exception))
            self.assertFalse(self.pacer.busy)

    def test_other_http_errors_pass_through_and_still_pace(self):
        def boom(req, timeout):
            raise http_error("https://webapi.legistar.com/x", 500)
        with mock.patch.object(ch.urllib.request, "urlopen", boom):
            with self.assertRaises(urllib.error.HTTPError):
                ch.paced_urlopen("https://webapi.legistar.com/x", pacer=self.pacer)
        self.assertEqual(self.pacer.last_end, self.fc.now)

    def test_redact_hides_the_token(self):
        self.assertEqual(ch.redact("https://webapi.legistar.com/v1/nyc/events/1?EventItems=1&token=abc"),
                         "https://webapi.legistar.com/v1/nyc/events/1?EventItems=1&token=REDACTED")


class RefusalTextTest(unittest.TestCase):
    """A refusal says why, so a person can tell a bad token from a blocked client (issue #43)."""

    def refused(self, body, token="s3cr+t/x"):
        url = "https://webapi.legistar.com/v1/nyc/events/1?" + ch.urllib.parse.urlencode({"token": token})
        with mock.patch.object(ch.urllib.request, "urlopen",
                               mock.Mock(side_effect=http_error(url, 403, body))), \
                self.assertRaises(ch.CouncilBlocked) as c:
            ch.paced_urlopen(url, pacer=ch._Pacer())
        return str(c.exception)

    def test_the_page_is_quoted_as_one_line(self):
        said = self.refused(b"<H1>Access Denied</H1>\n<p>Reference&#32;#18.abc</p>")
        self.assertIn("The site said: Access Denied Reference #18.abc", said)

    def test_the_token_never_survives(self):
        for body in (b"no s3cr+t/x here", b"GET /v1?token=s3cr%2Bt%2Fx&a=1", b"token=s3cr%2bt%2fx",
                     b"token&#61;s3cr&#43;t&#47;x",
                     # Found in review: half-encoded, encoded twice, and a cut at an encoded "&".
                     b"bad key s3cr%2Bt/x", b"ref=https%3A%2F%2Fx%2F%3Ftoken%253Ds3cr%252Bt%252Fx",
                     b"GET /v1?token=s3cr%26part2/x"):
            with self.subTest(body):
                said = self.refused(body)
                self.assertNotIn("s3cr", said)
                self.assertNotIn("part2", said)

    def test_a_page_encoded_too_many_times_is_not_quoted(self):
        body = "s3cr+t/x"
        for _ in range(9):
            body = ch.urllib.parse.quote(body, safe="")
        self.assertNotIn("s3cr", self.refused(body.encode()))

    def test_a_long_page_is_cut_and_an_empty_one_adds_nothing(self):
        self.assertLess(len(self.refused(b"x" * 9000)), 700)
        self.assertNotIn("The site said", self.refused(b""))


class FetchScriptsStopOnBlockTest(unittest.TestCase):
    """A 403 or 429 ends fetch_legistar.py and fetch_media.py with exit 4 after ONE request."""

    def setUp(self):
        self.fc = FakeClock()
        self.patch = mock.patch.object(ch, "PACER", ch._Pacer(clock=self.fc.clock, sleep=self.fc.sleep))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_fetch_legistar_does_not_retry_a_429(self):
        calls = []

        def boom(req, timeout):
            calls.append(req.full_url)
            raise http_error(req.full_url, 429)
        with mock.patch.object(ch.urllib.request, "urlopen", boom), \
                mock.patch.dict("os.environ", {"LEGISTAR_TOKEN": "t"}), \
                mock.patch.object(fl.time, "sleep", lambda s: None):
            rc = fl.run(["22696", "--out", "/nonexistent-never-written"])
        self.assertEqual(rc, ch.EXIT_BLOCKED)
        self.assertEqual(len(calls), 1)

    def test_fetch_media_download_does_not_retry_a_403(self):
        calls = []

        def boom(req, timeout):
            calls.append(req.full_url)
            raise http_error(req.full_url, 403)
        import tempfile
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ch.urllib.request, "urlopen", boom), \
                mock.patch.object(fm.time, "sleep", lambda s: None):
            with self.assertRaises(ch.CouncilBlocked):
                fm.download("https://vbfast-vod.viebit.com/counciln/x/a.mp4", Path(d) / "a.mp4", total=10)
        self.assertEqual(len(calls), 1)


class UserAgentTest(unittest.TestCase):
    """Legistar refused the User-Agents that had a web address in them (issue #43)."""

    def sent_by(self, call):
        """The User-Agent header on the one request `call` makes."""
        reqs = []

        def fake(req, timeout):
            reqs.append(req)
            raise http_error(req.full_url, 403)
        with mock.patch.object(ch, "PACER", ch._Pacer()), \
                mock.patch.object(ch.urllib.request, "urlopen", fake), \
                self.assertRaises(ch.CouncilBlocked):
            call()
        self.assertEqual(len(reqs), 1)
        return reqs[0].get_header("User-agent")

    def test_no_request_sends_a_web_address(self):
        never = Path("/nonexistent-never-written")
        calls = {
            "fetch_legistar.api_get": lambda: fl.api_get("/events/1", "t"),
            "fetch_legistar.download": lambda: fl.download("https://nyc.legistar1.com/a.pdf", never),
            "fetch_media.http": lambda: fm.http("https://councilnyc.viebit.com/vod/"),
        }
        for name, call in calls.items():
            with self.subTest(name):
                ua = self.sent_by(call)
                self.assertIn("BetaNYC-hearings-transcripts/", ua)
                for bad in ("http", "github", "://", "www."):
                    self.assertNotIn(bad, ua.lower())


if __name__ == "__main__":
    unittest.main()
