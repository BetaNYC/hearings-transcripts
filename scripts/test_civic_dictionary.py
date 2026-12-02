"""Tests for scripts/civic_dictionary.py: how source files merge into the outputs,
and that the committed outputs match their sources. No network.

Run: python3 -m unittest scripts/test_civic_dictionary.py
"""
import contextlib
import csv
import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("civic_dictionary", ROOT / "scripts" / "civic_dictionary.py")
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)


class BuildTest(unittest.TestCase):
    def test_merge_words_and_hotwords(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "sources").mkdir()
            with mock.patch.object(cd, "DIR", d), mock.patch.object(cd, "SRC", d / "sources"), \
                    contextlib.redirect_stdout(io.StringIO()):
                meta = {}
                cd.write("a", [("DCAS", "acronym", "Department of Citywide Administrative Services"),
                               ("Deputy Commissioner", "title", ""),
                               ("DEPARTMENT OF FINANCE", "agency", ""),  # ALL-CAPS copy: dropped
                               ("Bedford-Stuyvesant (West)", "neighborhood", ""),
                               ("Andrea Stewart-Cousins", "state-senator", "")], {}, meta)
                cd.write("b", [("DCAS", "acronym", ""), ("  Fire   Department ", "agency", "")], {}, meta)
                (d / "sources" / "extra.txt").write_text("ulurp\n")
                terms, words, hot = cd.build()
            self.assertEqual(terms["DCAS"]["sources"], {"a", "b"})
            self.assertEqual(terms["DCAS"]["expansions"], {"Department of Citywide Administrative Services"})
            self.assertIn("Fire Department", terms)  # whitespace cleaned
            self.assertNotIn("DEPARTMENT OF FINANCE", terms)
            self.assertTrue({"bedford", "stuyvesant", "west", "dcas", "ulurp"} <= words)
            self.assertIn("Bedford-Stuyvesant (West)", hot)
            self.assertIn("Andrea Stewart-Cousins", hot)
            self.assertNotIn("Deputy Commissioner", hot)  # titles are ordinary words
            self.assertEqual(meta["a"]["rows"], 4)


class CommittedOutputsTest(unittest.TestCase):
    """terms.csv must be what `build` makes from the committed sources."""

    def test_terms_match_sources(self):
        d = ROOT / "lexicon" / "civic-dictionary"
        want = set()
        for f in (d / "sources").glob("*.csv"):
            want |= {r["term"] for r in csv.DictReader(open(f))}
        have = {r["term"] for r in csv.DictReader(open(d / "terms.csv"))}
        self.assertEqual(want, have, "run: python3 scripts/civic_dictionary.py build")

    def test_no_staff_columns_requested(self):
        line = next(l for l in (ROOT / "scripts" / "civic_dictionary.py").read_text().splitlines()
                    if 'soda("mdcw-n682"' in l)
        for col in ("first_name", "last_name", "m_i", "phone", "fax", "address"):
            self.assertNotIn(col, line)


if __name__ == "__main__":
    unittest.main()
