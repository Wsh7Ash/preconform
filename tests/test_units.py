import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preconform.dates import (  # noqa: E402
    format_http_date,
    parse_http_date,
    resolve_two_digit_year,
)
from preconform.etag import (  # noqa: E402
    EntityTagError,
    is_entity_tag,
    parse_entity_tag,
    parse_etag_list,
    strong_match,
    weak_match,
)
from preconform.preconditions import (  # noqa: E402
    OutOfScope,
    Representation,
    evaluate,
)

LAST_MODIFIED = datetime(2015, 10, 21, 7, 28, 0, tzinfo=timezone.utc)


class EntityTagSyntax(unittest.TestCase):
    def test_strong_tag(self):
        tag = parse_entity_tag('"v1"')
        self.assertEqual("v1", tag.opaque)
        self.assertFalse(tag.weak)
        self.assertEqual('"v1"', tag.render())

    def test_weak_tag_keeps_the_prefix(self):
        tag = parse_entity_tag('W/"v1"')
        self.assertTrue(tag.weak)
        self.assertEqual("v1", tag.opaque)
        self.assertEqual('W/"v1"', tag.render())

    def test_lowercase_weak_marker_is_not_an_entity_tag(self):
        with self.assertRaises(EntityTagError):
            parse_entity_tag('w/"v1"')

    def test_empty_opaque_tag_is_valid(self):
        self.assertEqual("", parse_entity_tag('""').opaque)

    def test_comma_inside_the_opaque_tag_is_permitted(self):
        self.assertEqual("a,b", parse_entity_tag('"a,b"').opaque)

    def test_space_inside_the_opaque_tag_is_not_permitted(self):
        self.assertFalse(is_entity_tag('" v1 "'))

    def test_unquoted_value_is_not_an_entity_tag(self):
        self.assertFalse(is_entity_tag("v1"))


class EntityTagLists(unittest.TestCase):
    def test_wildcard(self):
        self.assertEqual("*", parse_etag_list("*"))

    def test_empty_value_is_an_empty_list(self):
        self.assertEqual([], parse_etag_list(""))

    def test_single_tag_parses_to_a_one_element_list(self):
        parsed = parse_etag_list('"v1"')
        self.assertEqual(['"v1"'], [tag.render() for tag in parsed])

    def test_quoted_comma_does_not_split_the_list(self):
        parsed = parse_etag_list('"one,two", "three"')
        self.assertEqual(['"one,two"', '"three"'], [tag.render() for tag in parsed])

    def test_trailing_comma_is_invalid(self):
        self.assertIsNone(parse_etag_list('"a",'))

    def test_doubled_comma_is_invalid(self):
        self.assertIsNone(parse_etag_list('"a",,"b"'))

    def test_wildcard_mixed_with_a_tag_is_invalid(self):
        self.assertIsNone(parse_etag_list('*, "a"'))

    def test_unterminated_quote_is_invalid(self):
        self.assertIsNone(parse_etag_list('"v1, "v2"'))


class EntityTagComparison(unittest.TestCase):
    def test_strong_comparison_needs_two_strong_tags(self):
        strong = parse_entity_tag('"v1"')
        weak = parse_entity_tag('W/"v1"')
        self.assertTrue(strong_match(strong, strong))
        self.assertFalse(strong_match(weak, strong))
        self.assertFalse(strong_match(strong, weak))

    def test_weak_comparison_ignores_strength(self):
        strong = parse_entity_tag('"v1"')
        weak = parse_entity_tag('W/"v1"')
        self.assertTrue(weak_match(weak, strong))
        self.assertTrue(weak_match(strong, weak))

    def test_weak_comparison_still_needs_identical_opaque_tags(self):
        self.assertFalse(weak_match(parse_entity_tag('"v1"'), parse_entity_tag('"v2"')))


class HttpDates(unittest.TestCase):
    def test_imf_fixdate(self):
        parsed = parse_http_date("Sun, 06 Nov 1994 08:49:37 GMT")
        self.assertEqual(datetime(1994, 11, 6, 8, 49, 37, tzinfo=timezone.utc), parsed)

    def test_midnight_is_valid(self):
        # Regression: an early version required hour >= 1 and rejected every
        # timestamp in the first hour of the day.
        parsed = parse_http_date("Thu, 01 Jan 1970 00:00:00 GMT")
        self.assertEqual(datetime(1970, 1, 1, 0, 0, 0, tzinfo=timezone.utc), parsed)

    def test_hour_24_is_invalid(self):
        self.assertIsNone(parse_http_date("Sun, 06 Nov 1994 24:00:00 GMT"))

    def test_surrounding_whitespace_is_stripped(self):
        parsed = parse_http_date("  Sun, 06 Nov 1994 08:49:37 GMT \t")
        self.assertEqual(1994, parsed.year)

    def test_lowercase_gmt_is_invalid(self):
        self.assertIsNone(parse_http_date("Sun, 06 Nov 1994 08:49:37 gmt"))

    def test_one_digit_day_is_invalid(self):
        self.assertIsNone(parse_http_date("Sun, 6 Nov 1994 08:49:37 GMT"))

    def test_two_digit_year_in_imf_fixdate_is_invalid(self):
        self.assertIsNone(parse_http_date("Sun, 06 Nov 94 08:49:37 GMT"))

    def test_calendar_invalid_date_is_invalid(self):
        self.assertIsNone(parse_http_date("Fri, 30 Feb 1995 00:00:00 GMT"))

    def test_leap_second_is_not_an_instant(self):
        self.assertIsNone(parse_http_date("Sun, 06 Nov 1994 08:49:60 GMT"))

    def test_rfc850_uses_the_reference_year(self):
        reference = datetime(2026, 12, 8, tzinfo=timezone.utc)
        parsed = parse_http_date("Sunday, 06-Nov-94 08:49:37 GMT", now=reference)
        self.assertEqual(1994, parsed.year)

    def test_rfc850_requires_the_long_day_name(self):
        self.assertIsNone(parse_http_date("Sun, 06-Nov-94 08:49:37 GMT"))

    def test_asctime(self):
        parsed = parse_http_date("Sun Nov  6 08:49:37 1994")
        self.assertEqual(datetime(1994, 11, 6, 8, 49, 37, tzinfo=timezone.utc), parsed)

    def test_asctime_requires_one_space_before_a_one_digit_day(self):
        self.assertIsNone(parse_http_date("Sun Nov   6 08:49:37 1994"))

    def test_garbage_is_invalid(self):
        self.assertIsNone(parse_http_date("yesterday"))
        self.assertIsNone(parse_http_date(""))

    def test_two_digit_year_rule(self):
        self.assertEqual(1977, resolve_two_digit_year(77, 2026))
        self.assertEqual(2076, resolve_two_digit_year(76, 2026))
        self.assertEqual(2069, resolve_two_digit_year(69, 2026))

    def test_format_round_trips(self):
        rendered = format_http_date(LAST_MODIFIED)
        self.assertEqual("Wed, 21 Oct 2015 07:28:00 GMT", rendered)
        self.assertEqual(LAST_MODIFIED, parse_http_date(rendered))


class PreconditionEvaluation(unittest.TestCase):
    def _representation(self, **overrides):
        base = {"exists": True, "etag": '"v1"', "last_modified": LAST_MODIFIED}
        base.update(overrides)
        return Representation(**base)

    def test_if_match_current_proceeds(self):
        decision = evaluate("PUT", {"If-Match": '"v1"'}, self._representation(), 204)
        self.assertEqual("perform", decision.outcome)
        self.assertEqual(204, decision.status)

    def test_if_match_stale_fails(self):
        decision = evaluate("PUT", {"If-Match": '"v2"'}, self._representation(), 204)
        self.assertEqual("precondition-failed", decision.outcome)
        self.assertEqual(412, decision.status)
        self.assertEqual(1, decision.step)

    def test_if_match_star_needs_an_existing_representation(self):
        missing = evaluate("PUT", {"If-Match": "*"}, self._representation(exists=False, etag=None, last_modified=None), 201)
        self.assertEqual("precondition-failed", missing.outcome)
        present = evaluate("PUT", {"If-Match": "*"}, self._representation(), 204)
        self.assertEqual("perform", present.outcome)

    def test_if_match_uses_strong_comparison(self):
        decision = evaluate("PUT", {"If-Match": 'W/"v1"'}, self._representation(), 204)
        self.assertEqual("precondition-failed", decision.outcome)

    def test_if_none_match_on_get_is_not_modified(self):
        decision = evaluate("GET", {"If-None-Match": '"v1"'}, self._representation(), 200)
        self.assertEqual("not-modified", decision.outcome)
        self.assertEqual(304, decision.status)

    def test_if_none_match_on_post_fails(self):
        decision = evaluate("POST", {"If-None-Match": '"v1"'}, self._representation(), 200)
        self.assertEqual("precondition-failed", decision.outcome)
        self.assertEqual(412, decision.status)

    def test_if_none_match_uses_weak_comparison(self):
        decision = evaluate("GET", {"If-None-Match": '"v1"'}, self._representation(etag='W/"v1"'), 200)
        self.assertEqual("not-modified", decision.outcome)

    def test_unparsable_if_match_is_false(self):
        decision = evaluate("PUT", {"If-Match": "v1"}, self._representation(), 204)
        self.assertEqual("precondition-failed", decision.outcome)

    def test_unparsable_if_none_match_is_true(self):
        decision = evaluate("GET", {"If-None-Match": "v1"}, self._representation(), 200)
        self.assertEqual("perform", decision.outcome)

    def test_if_unmodified_since_compares_the_date(self):
        stale = evaluate(
            "PUT",
            {"If-Unmodified-Since": "Tue, 20 Oct 2015 07:28:00 GMT"},
            self._representation(),
            204,
        )
        self.assertEqual("precondition-failed", stale.outcome)
        fresh = evaluate(
            "PUT",
            {"If-Unmodified-Since": "Wed, 21 Oct 2015 07:28:00 GMT"},
            self._representation(),
            204,
        )
        self.assertEqual("perform", fresh.outcome)

    def test_if_unmodified_since_is_ignored_when_if_match_is_present(self):
        decision = evaluate(
            "PUT",
            {"If-Match": '"v1"', "If-Unmodified-Since": "Tue, 20 Oct 2015 07:28:00 GMT"},
            self._representation(),
            204,
        )
        self.assertEqual("perform", decision.outcome)
        self.assertIn("If-Unmodified-Since", decision.ignored)

    def test_if_unmodified_since_is_ignored_when_unparsable(self):
        decision = evaluate(
            "PUT", {"If-Unmodified-Since": "not a date"}, self._representation(), 204
        )
        self.assertEqual("perform", decision.outcome)
        self.assertIn("If-Unmodified-Since", decision.ignored)

    def test_if_modified_since_is_ignored_when_if_none_match_is_present(self):
        decision = evaluate(
            "GET",
            {"If-None-Match": '"v2"', "If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT"},
            self._representation(),
            200,
        )
        self.assertEqual("perform", decision.outcome)
        self.assertIn("If-Modified-Since", decision.ignored)

    def test_if_modified_since_is_ignored_on_post(self):
        decision = evaluate(
            "POST",
            {"If-Modified-Since": "Wed, 21 Oct 2015 07:28:00 GMT"},
            self._representation(),
            200,
        )
        self.assertEqual("perform", decision.outcome)
        self.assertIn("If-Modified-Since", decision.ignored)

    def test_if_modified_since_on_get(self):
        decision = evaluate(
            "GET",
            {"If-Modified-Since": "Thu, 22 Oct 2015 07:28:00 GMT"},
            self._representation(),
            200,
        )
        self.assertEqual("not-modified", decision.outcome)

    def test_preconditions_are_ignored_for_a_non_2xx_response(self):
        decision = evaluate("GET", {"If-None-Match": '"v1"'}, self._representation(exists=False, etag=None, last_modified=None), 404)
        self.assertEqual("perform", decision.outcome)
        self.assertEqual(404, decision.status)
        self.assertEqual(0, decision.step)

    def test_options_ignores_preconditions(self):
        decision = evaluate("OPTIONS", {"If-Match": '"v2"'}, self._representation(), 204)
        self.assertEqual("perform", decision.outcome)
        self.assertEqual(204, decision.status)

    def test_order_if_match_false_wins_over_if_none_match(self):
        decision = evaluate(
            "PUT",
            {"If-Match": '"v2"', "If-None-Match": '"v2"'},
            self._representation(),
            204,
        )
        self.assertEqual("precondition-failed", decision.outcome)
        self.assertEqual(1, decision.step)

    def test_if_range_is_out_of_scope(self):
        with self.assertRaises(OutOfScope):
            evaluate(
                "GET",
                {"Range": "bytes=0-3", "If-Range": '"v1"'},
                self._representation(),
                200,
            )

    def test_a_decision_made_before_step_5_does_not_raise(self):
        decision = evaluate(
            "GET",
            {"If-Match": '"v2"', "Range": "bytes=0-3", "If-Range": '"v1"'},
            self._representation(),
            200,
        )
        self.assertEqual("precondition-failed", decision.outcome)

    def test_decision_serialises(self):
        decision = evaluate("GET", {"If-None-Match": '"v1"'}, self._representation(), 200)
        payload = decision.as_dict()
        self.assertEqual(
            {"outcome", "status", "step", "reason", "ignored"}, set(payload)
        )
        self.assertEqual([], payload["ignored"])


if __name__ == "__main__":
    unittest.main()
