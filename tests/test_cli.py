import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preconform.cli import main  # noqa: E402


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CorpusCommand(unittest.TestCase):
    def test_offline_corpora_pass(self):
        code, out, _ = run(["corpus"])
        self.assertEqual(0, code)
        self.assertIn("total: 92 cases, 0 failed", out)

    def test_reports_each_set(self):
        _, out, _ = run(["corpus"])
        for name in ("etag", "dates", "preconditions"):
            self.assertIn(name, out)


class EntityTagCommand(unittest.TestCase):
    def test_single_tag(self):
        code, out, _ = run(["etag", "--value", '"v1"'])
        self.assertEqual(0, code)
        self.assertIn('"v1" weak=false opaque=\'v1\'', out)

    def test_two_tags(self):
        _, out, _ = run(["etag", "--value", '"a", W/"b"'])
        self.assertEqual(2, len(out.strip().splitlines()))

    def test_wildcard(self):
        _, out, _ = run(["etag", "--value", "*"])
        self.assertEqual("wildcard\n", out)

    def test_invalid(self):
        code, out, _ = run(["etag", "--value", "v1"])
        self.assertEqual(0, code)
        self.assertEqual("invalid\n", out)

    def test_empty_list(self):
        _, out, _ = run(["etag", "--value", ""])
        self.assertEqual("empty list\n", out)


class DateCommand(unittest.TestCase):
    def test_imf_fixdate(self):
        code, out, _ = run(["date", "--value", "Sun, 06 Nov 1994 08:49:37 GMT"])
        self.assertEqual(0, code)
        self.assertEqual("1994-11-06T08:49:37Z\n", out)

    def test_two_digit_year_needs_a_reference(self):
        _, out, _ = run(
            [
                "date",
                "--value",
                "Sunday, 06-Nov-77 08:49:37 GMT",
                "--now",
                "Tue, 08 Dec 2026 00:00:00 GMT",
            ]
        )
        self.assertEqual("1977-11-06T08:49:37Z\n", out)

    def test_invalid(self):
        _, out, _ = run(["date", "--value", "yesterday"])
        self.assertEqual("invalid\n", out)


class ExplainCommand(unittest.TestCase):
    def test_not_modified_as_json(self):
        code, out, _ = run(
            [
                "explain",
                "--method",
                "GET",
                "--etag",
                '"v1"',
                "--if-none-match",
                '"v1"',
                "--json",
            ]
        )
        self.assertEqual(0, code)
        payload = json.loads(out)
        self.assertEqual("not-modified", payload["outcome"])
        self.assertEqual(304, payload["status"])
        self.assertEqual(3, payload["step"])

    def test_human_readable_output_names_ignored_fields(self):
        code, out, _ = run(
            [
                "explain",
                "--method",
                "PUT",
                "--etag",
                '"v1"',
                "--last-modified",
                "Wed, 21 Oct 2015 07:28:00 GMT",
                "--if-match",
                '"v1"',
                "--if-unmodified-since",
                "Tue, 20 Oct 2015 07:28:00 GMT",
            ]
        )
        self.assertEqual(0, code)
        self.assertIn("outcome: perform", out)
        self.assertIn("If-Unmodified-Since", out)

    def test_missing_representation_reports_the_unconditional_status(self):
        code, out, _ = run(
            ["explain", "--method", "GET", "--missing", "--if-none-match", '"v1"', "--status", "404"]
        )
        self.assertEqual(0, code)
        self.assertIn("status: 404", out)

    def test_if_range_is_reported_as_out_of_scope(self):
        code, out, err = run(
            [
                "explain",
                "--method",
                "GET",
                "--etag",
                '"v1"',
                "--status",
                "200",
                "--range",
                "bytes=0-3",
                "--if-range",
                '"v1"',
            ]
        )
        self.assertEqual(2, code)
        self.assertEqual("", out)
        self.assertIn("out of scope", err)
        self.assertIn("rangeconform", err)


class DemoCommand(unittest.TestCase):
    def test_demo_passes(self):
        code, out, _ = run(["demo"])
        self.assertEqual(0, code)
        self.assertIn("all checks passed (92 offline cases, 19 end-to-end cases)", out)


if __name__ == "__main__":
    unittest.main()
