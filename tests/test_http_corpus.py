import http.client
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from preconform.corpus import RESET_PATH, _check_exchange  # noqa: E402
from preconform.server import serve  # noqa: E402


def request(base_url, method, path, headers=None, body=None):
    parts = urlsplit(base_url)
    connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        payload = response.read()
        return response.status, dict(response.getheaders()), payload
    finally:
        connection.close()


class OriginBehaviour(unittest.TestCase):
    def test_unconditional_get(self):
        with serve() as base_url:
            status, headers, body = request(base_url, "GET", "/artifact.bin")
        self.assertEqual(200, status)
        self.assertEqual(b"0123456789abcdef", body)
        self.assertEqual('"v1"', headers["ETag"])
        self.assertEqual("Wed, 21 Oct 2015 07:28:00 GMT", headers["Last-Modified"])

    def test_matching_if_none_match_is_a_bodyless_304(self):
        with serve() as base_url:
            status, headers, body = request(
                base_url, "GET", "/artifact.bin", {"If-None-Match": '"v1"'}
            )
        self.assertEqual(304, status)
        self.assertEqual(b"", body)
        self.assertEqual('"v1"', headers["ETag"])
        # RFC 9110 section 8.6 forbids Content-Length on 204 and 1xx; 304 is
        # defined to carry no content, so no length is needed either.
        self.assertNotIn("Content-Length", headers)

    def test_stale_if_match_is_412_with_a_body(self):
        with serve() as base_url:
            status, headers, body = request(
                base_url, "PUT", "/artifact.bin", {"If-Match": '"v2"'}, b"lost update"
            )
        self.assertEqual(412, status)
        self.assertEqual(b"precondition failed", body)
        self.assertEqual(str(len(body)), headers["Content-Length"])

    def test_create_returns_a_framed_empty_201(self):
        # Regression: a 201 with neither a body nor Content-Length on a
        # persistent connection left the client waiting for bytes that never
        # arrived, which is how the corpus found this bug.
        with serve() as base_url:
            status, headers, body = request(
                base_url,
                "PUT",
                "/missing.bin",
                {"If-None-Match": "*"},
                b"new content",
            )
            self.assertEqual(201, status)
            self.assertEqual("0", headers["Content-Length"])
            self.assertEqual(b"", body)

            status, _, body = request(base_url, "GET", "/missing.bin")
        self.assertEqual(200, status)
        self.assertEqual(b"new content", body)

    def test_reset_restores_the_fixture(self):
        with serve() as base_url:
            request(base_url, "PUT", "/missing.bin", {"If-None-Match": "*"}, b"x")
            self.assertEqual(200, request(base_url, "GET", "/missing.bin")[0])
            self.assertEqual(204, request(base_url, "PUT", RESET_PATH)[0])
            self.assertEqual(404, request(base_url, "GET", "/missing.bin")[0])

    def test_unknown_path_is_not_found(self):
        with serve() as base_url:
            status, _, _ = request(base_url, "GET", "/nope")
        self.assertEqual(404, status)

    def test_write_bumps_the_validator(self):
        with serve() as base_url:
            _, before, _ = request(base_url, "GET", "/artifact.bin")
            request(base_url, "PUT", "/artifact.bin", {"If-Match": '"v1"'}, b"replacement")
            _, after, body = request(base_url, "GET", "/artifact.bin")
        self.assertEqual(b"replacement", body)
        self.assertNotEqual(before["ETag"], after["ETag"])
        self.assertNotEqual(before["Last-Modified"], after["Last-Modified"])


class ComparatorIsNotVacuous(unittest.TestCase):
    """A wrong exchange must be reported, so a green corpus run means something."""

    def _headers(self, **values):
        return [(name.replace("_", "-"), value) for name, value in values.items()]

    def test_correct_exchange_passes(self):
        expect = {
            "status": 304,
            "headers_present": ["ETag"],
            "empty_body": True,
        }
        self.assertIsNone(_check_exchange(expect, 304, self._headers(ETag='"v1"'), b""))

    def test_wrong_status_is_reported(self):
        expect = {"status": 304, "headers_present": ["ETag"]}
        problem = _check_exchange(expect, 200, self._headers(ETag='"v1"'), b"")
        self.assertIn("status", problem)

    def test_missing_header_is_reported(self):
        expect = {"status": 304, "headers_present": ["ETag"]}
        problem = _check_exchange(expect, 304, [], b"")
        self.assertIn("ETag", problem)

    def test_unexpected_header_is_reported(self):
        expect = {"status": 304, "headers_absent": ["Content-Length"]}
        problem = _check_exchange(expect, 304, self._headers(Content_Length="0"), b"")
        self.assertIn("Content-Length", problem)

    def test_wrong_body_is_reported(self):
        expect = {"status": 200, "body": "0123456789abcdef"}
        problem = _check_exchange(expect, 200, [], b"0123456789abcde")
        self.assertIn("body", problem)

    def test_body_present_where_none_was_expected_is_reported(self):
        expect = {"status": 304, "empty_body": True}
        problem = _check_exchange(expect, 304, [], b"stale")
        self.assertIn("empty body", problem)

    def test_header_lookup_is_case_insensitive(self):
        expect = {"status": 200, "headers_present": ["etag"]}
        self.assertIsNone(_check_exchange(expect, 200, self._headers(Etag='"v1"'), b""))


if __name__ == "__main__":
    unittest.main()
