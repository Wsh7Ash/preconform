import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preconform.corpus import (  # noqa: E402
    check_dates,
    check_etag,
    check_http,
    check_preconditions,
    load_corpus,
    run_offline,
)
from preconform.server import serve  # noqa: E402


class OfflineCorpora(unittest.TestCase):
    def test_entity_tag_corpus_passes(self):
        self.assertEqual([], check_etag())

    def test_date_corpus_passes(self):
        self.assertEqual([], check_dates())

    def test_precondition_corpus_passes(self):
        self.assertEqual([], check_preconditions())

    def test_report_counts_match_the_files(self):
        report = run_offline()
        for name in ("etag", "dates", "preconditions"):
            with self.subTest(corpus=name):
                self.assertEqual(load_corpus(name).count, report[name]["count"])
                self.assertEqual(0, len(report[name]["failures"]))
                self.assertEqual(report[name]["count"], report[name]["passed"])

    def test_total_case_count(self):
        report = run_offline()
        total = sum(entry["count"] for entry in report.values())
        self.assertEqual(92, total)


class HttpCorpus(unittest.TestCase):
    def test_every_case_passes_against_the_reference_origin(self):
        with serve() as base_url:
            failures = check_http(base_url)
        self.assertEqual([], failures, "\n".join(str(failure) for failure in failures))

    def test_the_corpus_can_run_twice_against_one_server(self):
        # Every case starts from /__reset, so state created by the first run
        # must not leak into the second.
        with serve() as base_url:
            first = check_http(base_url)
            second = check_http(base_url)
        self.assertEqual([], first)
        self.assertEqual([], second)

    def test_a_wrong_expectation_is_reported_not_raised(self):
        import json
        import shutil
        import tempfile

        cases = [
            {
                "id": "http-deliberately-wrong",
                "method": "GET",
                "path": "/artifact.bin",
                "expect": {"status": 418},
                "spec": "test",
            }
        ]
        directory = tempfile.mkdtemp(dir=str(ROOT))
        try:
            Path(directory, "http.json").write_text(
                json.dumps({"cases": cases}), encoding="utf-8"
            )
            with serve() as base_url:
                failures = check_http(base_url, Path(directory))
        finally:
            shutil.rmtree(directory, ignore_errors=True)
        self.assertEqual(1, len(failures))
        self.assertIn("418", failures[0])


if __name__ == "__main__":
    unittest.main()
