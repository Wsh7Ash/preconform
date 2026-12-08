"""Corpus loading and checking for the four case sets."""

from __future__ import annotations

import http.client
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence
from urllib.parse import urlsplit

from .dates import parse_http_date
from .etag import parse_etag_list
from .preconditions import Representation, evaluate

DEFAULT_CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus"
OFFLINE_SETS = ("etag", "dates", "preconditions")
ALL_SETS = OFFLINE_SETS + ("http",)

RESET_PATH = "/__reset"


class CorpusError(RuntimeError):
    """Raised when a corpus file is missing or malformed."""


@dataclass(frozen=True)
class Corpus:
    name: str
    cases: Sequence[dict]

    @property
    def count(self) -> int:
        return len(self.cases)


def load_corpus(name: str, directory: Optional[Path] = None) -> Corpus:
    base = Path(directory) if directory is not None else DEFAULT_CORPUS_DIR
    path = base / ("%s.json" % name)
    if not path.is_file():
        raise CorpusError("missing corpus file: %s" % path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise CorpusError("invalid JSON in %s: %s" % (path, error)) from error
    cases = payload.get("cases") if isinstance(payload, dict) else None
    if not isinstance(cases, list):
        raise CorpusError("%s must contain a 'cases' array" % path)
    seen = set()
    for case in cases:
        identifier = case.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise CorpusError("%s has a case without an id" % path)
        if identifier in seen:
            raise CorpusError("%s has a duplicate id: %s" % (path, identifier))
        seen.add(identifier)
    return Corpus(name=name, cases=cases)


def _acceptable(case: dict) -> List[dict]:
    expected = case.get("expect")
    if not isinstance(expected, dict):
        raise CorpusError("case %s has no expect object" % case.get("id"))
    return [expected] + list(case.get("permit") or [])


def _rep(case: dict) -> Representation:
    raw = case.get("representation") or {}
    last_modified = raw.get("last_modified")
    moment = None
    if last_modified is not None:
        moment = parse_http_date(last_modified)
        if moment is None:
            raise CorpusError(
                "case %s has an unparseable representation.last_modified" % case.get("id")
            )
    return Representation(
        exists=bool(raw.get("exists", True)),
        etag=raw.get("etag"),
        last_modified=moment,
    )


def check_etag(directory: Optional[Path] = None) -> List[str]:
    failures: List[str] = []
    for case in load_corpus("etag", directory).cases:
        identifier = case["id"]
        parsed = parse_etag_list(case["value"])
        try:
            matched = _etag_matches(case, parsed)
        except (KeyError, TypeError) as error:
            failures.append("%s: corpus case is malformed (%s)" % (identifier, error))
            continue
        if not matched:
            failures.append(
                "%s: %r parsed as %r, expected %r"
                % (identifier, case["value"], _render(parsed), case["expect"])
            )
    return failures


def _render(parsed) -> object:
    if parsed == "*":
        return "star"
    if parsed is None:
        return None
    if isinstance(parsed, list):
        return [tag.render() for tag in parsed]
    return parsed


def _etag_matches(case: dict, parsed) -> bool:
    for option in _acceptable(case):
        kind = option.get("kind")
        if kind == "invalid" and parsed is None:
            return True
        if kind == "star" and parsed == "*":
            return True
        if kind == "list" and isinstance(parsed, list):
            expected = option.get("tags") or []
            if [tag.render() for tag in parsed] == expected:
                return True
        if kind == "tag":
            # A field value holding exactly one entity-tag parses to a
            # one-element list; "tag" asserts that single tag and nothing else.
            if isinstance(parsed, list) and len(parsed) == 1:
                if parsed[0].render() == option.get("tag"):
                    return True
            elif parsed is not None and not isinstance(parsed, str):
                if parsed.render() == option.get("tag"):
                    return True
    return False


def check_dates(directory: Optional[Path] = None) -> List[str]:
    failures: List[str] = []
    for case in load_corpus("dates", directory).cases:
        identifier = case["id"]
        now = None
        if case.get("now"):
            now = parse_http_date(case["now"])
            if now is None:
                raise CorpusError("case %s has an unparseable 'now'" % identifier)
        parsed = parse_http_date(case["value"], now=now)
        rendered = None if parsed is None else parsed.strftime("%Y-%m-%dT%H:%M:%SZ")
        if not _date_matches(case, rendered):
            failures.append(
                "%s: %r parsed as %r, expected %r"
                % (identifier, case["value"], rendered, case["expect"])
            )
    return failures


def _date_matches(case: dict, rendered: Optional[str]) -> bool:
    for option in _acceptable(case):
        if option.get("valid") is False and rendered is None:
            return True
        if option.get("valid") is True and rendered == option.get("instant"):
            return True
    return False


def check_preconditions(directory: Optional[Path] = None) -> List[str]:
    failures: List[str] = []
    for case in load_corpus("preconditions", directory).cases:
        identifier = case["id"]
        now = parse_http_date(case["now"]) if case.get("now") else None
        try:
            decision = evaluate(
                case["method"],
                case.get("headers") or {},
                _rep(case),
                int(case.get("unconditional_status", 200)),
                now=now,
            )
        except Exception as error:  # noqa: BLE001 - reported as a case failure
            failures.append("%s: evaluation raised %s" % (identifier, error))
            continue
        if not _decision_matches(case, decision):
            failures.append(
                "%s: got %s/%d at step %d, expected %r"
                % (identifier, decision.outcome, decision.status, decision.step, case["expect"])
            )
            continue
        expected_ignored = case.get("ignored")
        if expected_ignored is not None and sorted(expected_ignored) != sorted(decision.ignored):
            failures.append(
                "%s: ignored %r, expected %r"
                % (identifier, list(decision.ignored), expected_ignored)
            )
    return failures


def _decision_matches(case: dict, decision) -> bool:
    for option in _acceptable(case):
        if option.get("outcome") != decision.outcome:
            continue
        if "status" in option and int(option["status"]) != decision.status:
            continue
        return True
    return False


# --- HTTP corpus -----------------------------------------------------------


def _split_base_url(base_url: str):
    parts = urlsplit(base_url)
    if parts.scheme not in ("http", "https"):
        raise CorpusError("base URL must be http or https")
    return parts


def _request(base_url: str, method: str, path: str, headers: Dict[str, str], body: bytes, timeout: float):
    parts = _split_base_url(base_url)
    connection = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
    try:
        connection.request(method, path, body=body if body else None, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        return response.status, list(response.getheaders()), payload
    finally:
        connection.close()


def _header_value(headers: Sequence[tuple], name: str) -> Optional[str]:
    wanted = name.lower()
    for key, value in headers:
        if key.lower() == wanted:
            return value
    return None


def check_http(
    base_url: str,
    directory: Optional[Path] = None,
    timeout: float = 10.0,
) -> List[str]:
    failures: List[str] = []
    for case in load_corpus("http", directory).cases:
        identifier = case["id"]
        try:
            _request(base_url, "PUT", RESET_PATH, {}, b"", timeout)
            status, headers, body = _request(
                base_url,
                case["method"],
                case["path"],
                case.get("headers") or {},
                case.get("body", "").encode("utf-8"),
                timeout,
            )
        except OSError as error:
            failures.append("%s: transport error: %s" % (identifier, error))
            continue

        problem = _check_exchange(case["expect"], status, headers, body)
        if problem:
            failures.append("%s: %s" % (identifier, problem))
            continue

        follow_up = case.get("then")
        if follow_up:
            try:
                then_status, then_headers, then_body = _request(
                    base_url,
                    follow_up["method"],
                    follow_up["path"],
                    follow_up.get("headers") or {},
                    b"",
                    timeout,
                )
            except OSError as error:
                failures.append("%s: follow-up transport error: %s" % (identifier, error))
                continue
            problem = _check_exchange(follow_up["expect"], then_status, then_headers, then_body)
            if problem:
                failures.append("%s (follow-up): %s" % (identifier, problem))
    return failures


def _check_exchange(expect: dict, status: int, headers, body: bytes) -> Optional[str]:
    if int(expect["status"]) != status:
        return "status %d, expected %d" % (status, int(expect["status"]))
    for name in expect.get("headers_present") or []:
        if _header_value(headers, name) is None:
            return "missing expected header %s" % name
    for name in expect.get("headers_absent") or []:
        if _header_value(headers, name) is not None:
            return "unexpected header %s" % name
    expected_body = expect.get("body")
    if expected_body is not None:
        if body.decode("utf-8", "replace") != expected_body:
            return "body %r, expected %r" % (body[:64], expected_body)
    if expect.get("empty_body") and body:
        return "expected an empty body, got %d bytes" % len(body)
    return None


def run_offline(directory: Optional[Path] = None) -> Dict[str, dict]:
    """Run the three offline corpora and return a per-set report."""

    report: Dict[str, dict] = {}
    for name, checker in (
        ("etag", check_etag),
        ("dates", check_dates),
        ("preconditions", check_preconditions),
    ):
        corpus = load_corpus(name, directory)
        failures = checker(directory)
        report[name] = {
            "count": corpus.count,
            "failures": failures,
            "passed": corpus.count - len(failures),
        }
    return report


def parse_instant(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))
