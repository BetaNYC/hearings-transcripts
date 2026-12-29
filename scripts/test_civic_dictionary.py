"""Tests for scripts/civic_dictionary.py: how source files merge into the outputs,
and that the committed outputs match their sources. No network.

Run: python3 -m unittest scripts/test_civic_dictionary.py
"""
import contextlib
import csv
import importlib.util
import io
import json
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


class RabrcSourceTest(unittest.TestCase):
    """sources/rabrc.csv is curated by hand from the commission's PDFs (issue #52)."""

    D = ROOT / "lexicon" / "civic-dictionary"
    PDFS = "https://www.nyc.gov/assets/operations/downloads/pdf/rabrc/"
    KINDS = {"agency", "acronym", "legal-citation", "title", "term", "program", "organization",
             "advisory-board", "report"}

    def rows(self):
        return list(csv.DictReader(io.StringIO((self.D / "sources" / "rabrc.csv").read_text())))

    def test_every_row_links_its_pdf(self):
        rows = self.rows()
        self.assertTrue(rows)
        for r in rows:
            urls = [u.strip() for u in r["source_url"].split(";")]
            self.assertTrue(urls and all(u.startswith(self.PDFS) and u.endswith(".pdf") for u in urls), r)

    def test_no_people(self):
        # No City staff names; elected officials come from the Council source.
        for r in self.rows():
            self.assertIn(r["kind"], self.KINDS, r)

    def test_sources_json_row_count(self):
        meta = json.loads((self.D / "SOURCES.json").read_text())["rabrc"]
        self.assertEqual(meta["rows"], len(self.rows()))

    def test_extra_column_is_ignored_by_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "sources").mkdir()
            (d / "sources" / "x.csv").write_text(
                "term,kind,expansion,source_url\nRABRC,acronym,Report and Advisory Board Review Commission,https://x/a.pdf\n")
            with mock.patch.object(cd, "DIR", d), mock.patch.object(cd, "SRC", d / "sources"), \
                    contextlib.redirect_stdout(io.StringIO()):
                terms, _, hot = cd.build()
            self.assertEqual(terms["RABRC"]["expansions"], {"Report and Advisory Board Review Commission"})
            self.assertIn("RABRC", hot)

    def test_counts_in_prose_match_the_files(self):
        """The README and What's changed say how many names; keep them true (QA 2026-12-18)."""
        rows = self.rows()
        kinds = [r["kind"] for r in rows]
        # The entry's "lists N words" counts the RABRC rows it added. Other feeds add rows to the same file
        # (the nightly Senate audio pipeline, #84), and a dated entry is never edited afterward
        # (AGENTS.md), so count only the rows that entry is about.
        unchecked = [r for r in csv.DictReader(io.StringIO((self.D / "misheard-unchecked.csv").read_text()))
                     if r["note"].startswith("RABRC meeting")]
        entry = (ROOT / "WHATS-CHANGED.md").read_text().split("names in the civic dictionary", 1)[1].split("\n## ", 1)[0]
        self.assertIn(f"spells {len(rows)} names from the records", entry)
        self.assertIn(f"{kinds.count('report')} report names and {kinds.count('advisory-board')} advisory-board names",
                      entry)
        self.assertIn(f"lists {len(unchecked)} words", entry)
        readme = (self.D / "README.md").read_text()
        self.assertIn(f"{kinds.count('report')} report names and {kinds.count('advisory-board')} advisory-board names",
                      readme)

    def test_acronyms_from_the_pdfs(self):
        """Added after the 2026-12-18 QA, each spelled and expanded as its PDF prints it."""
        got = {r["term"]: (r["kind"], r["expansion"]) for r in self.rows()}
        want = {"ULURP": ("acronym", "Uniform Land Use Review Procedure"),
                "OCA": ("acronym", "Office of Court Administration"),
                "COPIC": ("acronym", "Commission on Public Information and Communication"),
                "MMR": ("acronym", "Mayor's Management Report"),
                "PASSPort Public": ("program", "MOCS data transparency portal"),
                "Notify NYC": ("program", "")}
        for term, kind_exp in want.items():
            self.assertEqual(got.get(term), kind_exp, term)


class CivicTermsSourceTest(unittest.TestCase):
    """sources/civic-terms.csv is picked by hand; every row says where it is printed (issue #86)."""

    D = ROOT / "lexicon" / "civic-dictionary"
    KINDS = {"agency", "acronym", "legal-citation", "title", "term", "program", "dataset"}

    def rows(self):
        return list(csv.DictReader(io.StringIO((self.D / "sources" / "civic-terms.csv").read_text())))

    def test_every_row_has_a_public_source_and_citation(self):
        rows = self.rows()
        self.assertTrue(rows)
        for r in rows:
            self.assertTrue(r["source_url"].startswith("https://"), r)
            self.assertTrue(r["citation"].strip(), r)

    def test_no_people(self):
        for r in self.rows():
            self.assertIn(r["kind"], self.KINDS, r)

    def test_counts_match(self):
        n = len(self.rows())
        self.assertEqual(json.loads((self.D / "SOURCES.json").read_text())["civic-terms"]["rows"], n)
        self.assertIn(f"| {n} terms that", (self.D / "README.md").read_text())

    def test_terms_reach_terms_csv(self):
        built = {r["term"]: r for r in csv.DictReader(io.StringIO((self.D / "terms.csv").read_text()))}
        for r in self.rows():
            self.assertIn("civic-terms", built[r["term"]]["sources"].split(";"), r["term"])


class StateLegislatureSourceTest(unittest.TestCase):
    """sources/nys-legislature.csv: every row names the State record that prints it (issue #97)."""

    D = ROOT / "lexicon" / "civic-dictionary"
    KINDS = {"acronym", "organization", "program", "region", "state-agency", "state-assembly-committee",
             "state-assembly-member", "state-authority", "state-law", "state-senate-committee", "term", "title"}

    def rows(self):
        return list(csv.DictReader(io.StringIO((self.D / "sources" / "nys-legislature.csv").read_text())))

    def test_every_row_has_a_source_and_says_where(self):
        rows = self.rows()
        self.assertTrue(rows)
        for r in rows:
            self.assertIn(r["kind"], self.KINDS, r)
            self.assertTrue(r["source_url"].startswith("https://"), r)
            self.assertRegex(r["citation"], r"page \d+|\(read \d{4}-\d\d-\d\d\)|ny-gov-web-registry, entity ", r)
            self.assertTrue(r["expansion"] or r["kind"] != "acronym", r)

    def test_no_duplicates(self):
        keys = [(r["term"], r["kind"]) for r in self.rows()]
        self.assertEqual(len(keys), len(set(keys)))

    def test_counts_match(self):
        n = len(self.rows())
        self.assertEqual(json.loads((self.D / "SOURCES.json").read_text())["nys-legislature"]["rows"], n)
        self.assertIn(f"| {n} terms from BetaNYC's work", (self.D / "README.md").read_text())

    def test_terms_reach_terms_csv(self):
        built = {r["term"]: r for r in csv.DictReader(io.StringIO((self.D / "terms.csv").read_text()))}
        for r in self.rows():
            self.assertIn("nys-legislature", built[r["term"]]["sources"].split(";"), r["term"])


class MisheardFilesTest(unittest.TestCase):
    """misheard.csv holds only rows a person checked against the recording. Rows an AI
    assistant checked against documents only go in misheard-unchecked.csv, and say so."""

    D = ROOT / "lexicon" / "civic-dictionary"

    def test_same_columns(self):
        head = lambda f: next(csv.reader(io.StringIO((self.D / f).read_text())))
        self.assertEqual(head("misheard.csv"), head("misheard-unchecked.csv"))

    def test_unchecked_rows_say_so(self):
        rows = list(csv.DictReader(io.StringIO((self.D / "misheard-unchecked.csv").read_text())))
        self.assertTrue(rows)
        for r in rows:
            self.assertIn("not against the recording", r["added_by"], r)
            self.assertTrue(r["heard"] and r["correct"] and r["heard"] != r["correct"], r)

    def test_no_vulgar_strings(self):
        """A public file people will quote: the "DICK" mishearing of BIC was dropped (QA 2026-12-18)."""
        text = (self.D / "misheard-unchecked.csv").read_text().lower()
        self.assertNotIn("dick,", text)

    def test_checked_file_has_no_ai_rows(self):
        for r in csv.DictReader(io.StringIO((self.D / "misheard.csv").read_text())):
            self.assertNotIn("AI assistant", r["added_by"], r)


if __name__ == "__main__":
    unittest.main()
