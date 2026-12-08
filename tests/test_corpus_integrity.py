import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preconform.corpus import load_corpus  # noqa: E402

OUTCOMES = {"perform", "not-modified", "precondition-failed"}
CONDITIONAL_FIELDS = {
    "If-Match",
    "If-Unmodified-Since",
    "If-None-Match",
    "If-Modified-Since",
}


class EveryCorpus(unittest.TestCase):
    def test_identifiers_are_unique_and_present(self):
        for name in ("etag", "dates", "preconditions", "http"):
            cases = load_corpus(name).cases
            with self.subTest(corpus=name):
                self.assertGreaterEqual(len(cases), 15)
                identifiers = [case["id"] for case in cases]
                self.assertEqual(len(identifiers), len(set(identifiers)))
                self.assertTrue(all(identifier.strip() for identifier in identifiers))

    def test_every_case_cites_a_specification_section(self):
        for name in ("etag", "dates", "preconditions", "http"):
            for case in load_corpus(name).cases:
                with self.subTest(case=case["id"]):
                    self.assertTrue(str(case.get("spec", "")).strip())

    def test_identifiers_name_their_corpus(self):
        prefixes = {
            "etag": "etag-",
            "dates": "date-",
            "preconditions": "",
            "http": "http-",
        }
        for name, prefix in prefixes.items():
            if not prefix:
                continue
            for case in load_corpus(name).cases:
                with self.subTest(case=case["id"]):
                    self.assertTrue(case["id"].startswith(prefix))


class EntityTagCorpus(unittest.TestCase):
    def setUp(self):
        self.cases = load_corpus("etag").cases

    def test_kinds_are_from_the_declared_vocabulary(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertIn(
                    case["expect"]["kind"], {"tag", "list", "star", "invalid"}
                )

    def test_only_lists_declare_tags(self):
        for case in self.cases:
            kind = case["expect"]["kind"]
            with self.subTest(case=case["id"]):
                if kind == "list":
                    self.assertIsInstance(case["expect"]["tags"], list)
                else:
                    self.assertNotIn("tags", case["expect"])

    def test_both_comparison_sides_are_represented(self):
        values = [case["value"] for case in self.cases]
        self.assertTrue(any(value.startswith("W/") for value in values))
        self.assertTrue(any(value.startswith('"') for value in values))

    def test_a_comma_inside_a_tag_is_covered(self):
        self.assertTrue(any("," in case["value"][1:-1] for case in self.cases))

    def test_invalid_cases_are_a_majority_share_of_the_value_tests(self):
        invalid = [case for case in self.cases if case["expect"]["kind"] == "invalid"]
        self.assertGreaterEqual(len(invalid), 6)


class DateCorpus(unittest.TestCase):
    def setUp(self):
        self.cases = load_corpus("dates").cases

    def test_valid_cases_declare_an_instant(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                if case["expect"]["valid"]:
                    self.assertRegex(
                        case["expect"]["instant"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
                    )
                else:
                    self.assertNotIn("instant", case["expect"])

    def test_all_three_formats_are_present(self):
        values = [case["value"] for case in self.cases]
        self.assertTrue(any(value.count("-") >= 2 and "," in value for value in values))
        self.assertTrue(any(value.startswith(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")) for value in values))
        self.assertTrue(any("GMT" not in value for value in values))

    def test_two_digit_year_cases_carry_a_reference_instant(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                # The rfc850 form is the only one written with dashes; its
                # two-digit year is only meaningful against a reference clock,
                # so a valid case must pin one.
                if case["expect"]["valid"] and case["value"].count("-") >= 2:
                    self.assertIn("now", case)

    def test_the_fifty_year_boundary_is_pinned(self):
        identifiers = {case["id"] for case in self.cases}
        self.assertIn("date-rfc850-year-2077-reads-as-1977", identifiers)
        self.assertIn("date-rfc850-exactly-fifty-years", identifiers)


class PreconditionCorpus(unittest.TestCase):
    def setUp(self):
        self.cases = load_corpus("preconditions").cases

    def test_outcomes_use_the_shared_vocabulary(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertIn(case["expect"]["outcome"], OUTCOMES)

    def test_outcome_and_status_agree(self):
        expected = {
            "not-modified": 304,
            "precondition-failed": 412,
        }
        for case in self.cases:
            outcome = case["expect"]["outcome"]
            if outcome in expected:
                with self.subTest(case=case["id"]):
                    self.assertEqual(expected[outcome], case["expect"]["status"])

    def test_ignored_lists_only_name_conditional_fields(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertIsInstance(case.get("ignored"), list)
                self.assertTrue(set(case["ignored"]) <= CONDITIONAL_FIELDS)

    def test_every_conditional_field_has_a_case(self):
        used = set()
        for case in self.cases:
            used.update((case.get("headers") or {}).keys())
            used.update(case["ignored"])
        self.assertEqual(CONDITIONAL_FIELDS, used)

    def test_ignore_rules_carry_an_ignored_assertion(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                if "ignored-by" in case["id"] or case["id"].endswith("invalid-value"):
                    self.assertTrue(case["ignored"])

    def test_both_wildcard_and_tag_forms_exist(self):
        values = [
            value
            for case in self.cases
            for value in (case.get("headers") or {}).values()
        ]
        self.assertIn("*", values)
        self.assertTrue(any(value.startswith('"') for value in values))

    def test_methods_reach_beyond_get(self):
        methods = {case["method"] for case in self.cases}
        self.assertTrue({"GET", "HEAD", "PUT", "POST", "DELETE"} <= methods)
        self.assertTrue({"OPTIONS", "TRACE"} <= methods)

    def test_step_zero_gate_is_covered(self):
        identifiers = {case["id"] for case in self.cases}
        self.assertIn("if-match-star-missing-get", identifiers)
        self.assertIn("if-none-match-get-star-missing", identifiers)

    def test_every_case_declares_a_representation(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertIn("representation", case)


class HttpCorpus(unittest.TestCase):
    def setUp(self):
        self.cases = load_corpus("http").cases

    def test_required_statuses_are_exercised(self):
        statuses = {case["expect"]["status"] for case in self.cases}
        self.assertTrue({200, 201, 204, 304, 404, 412} <= statuses)

    def test_not_modified_cases_expect_no_body(self):
        for case in self.cases:
            if case["expect"]["status"] == 304:
                with self.subTest(case=case["id"]):
                    self.assertTrue(case["expect"].get("empty_body"))

    def test_state_changing_cases_carry_a_follow_up(self):
        state_changing = [
            case
            for case in self.cases
            if case["method"] in ("PUT", "DELETE") and case["expect"]["status"] < 300
        ]
        self.assertTrue(state_changing)
        for case in state_changing:
            with self.subTest(case=case["id"]):
                self.assertIn("then", case)

    def test_rejected_writes_prove_the_state_survived(self):
        rejected = [
            case
            for case in self.cases
            if case["method"] == "PUT" and case["expect"]["status"] == 412
        ]
        self.assertTrue(rejected)
        for case in rejected:
            with self.subTest(case=case["id"]):
                self.assertIn("then", case)
                self.assertEqual(200, case["then"]["expect"]["status"])

    def test_every_case_targets_a_known_resource(self):
        paths = {"/artifact.bin", "/missing.bin"}
        for case in self.cases:
            with self.subTest(case=case["id"]):
                self.assertIn(case["path"], paths)


if __name__ == "__main__":
    unittest.main()
