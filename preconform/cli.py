"""Command line interface: etag, date, explain, corpus, check, demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .corpus import check_http, load_corpus, run_offline
from .dates import parse_http_date
from .etag import EntityTagError, parse_etag_list
from .preconditions import OutOfScope, Representation, evaluate
from .server import serve

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2


def _cmd_etag(args: argparse.Namespace) -> int:
    parsed = parse_etag_list(args.value)
    if parsed == "*":
        print("wildcard")
        return EXIT_OK
    if parsed is None:
        print("invalid")
        return EXIT_OK
    for tag in parsed:
        print("%s weak=%s opaque=%r" % (tag.render(), str(tag.weak).lower(), tag.opaque))
    if not parsed:
        print("empty list")
    return EXIT_OK


def _cmd_date(args: argparse.Namespace) -> int:
    now = parse_http_date(args.now) if args.now else None
    parsed = parse_http_date(args.value, now=now)
    if parsed is None:
        print("invalid")
        return EXIT_OK
    print(parsed.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return EXIT_OK


def _cmd_explain(args: argparse.Namespace) -> int:
    headers = {}
    for name, value in (
        ("If-Match", args.if_match),
        ("If-Unmodified-Since", args.if_unmodified_since),
        ("If-None-Match", args.if_none_match),
        ("If-Modified-Since", args.if_modified_since),
        ("Range", args.range),
        ("If-Range", args.if_range),
    ):
        if value is not None:
            headers[name] = value

    representation = Representation(
        exists=not args.missing,
        etag=args.etag,
        last_modified=parse_http_date(args.last_modified) if args.last_modified else None,
    )
    decision = evaluate(args.method, headers, representation, args.status)
    payload = decision.as_dict()
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("outcome: %s" % payload["outcome"])
        print("status: %d" % payload["status"])
        print("step: %d" % payload["step"])
        print("reason: %s" % payload["reason"])
        print("ignored: %s" % (", ".join(payload["ignored"]) or "-"))
    return EXIT_OK


def _print_failures(failures) -> None:
    for failure in failures:
        print("  FAIL %s" % failure)


def _cmd_corpus(args: argparse.Namespace) -> int:
    directory = Path(args.corpus_dir) if args.corpus_dir else None
    report = run_offline(directory)
    total = 0
    failed = 0
    for name in ("etag", "dates", "preconditions"):
        entry = report[name]
        total += entry["count"]
        failed += len(entry["failures"])
        print("%-14s %3d cases, %3d passed" % (name, entry["count"], entry["passed"]))
        _print_failures(entry["failures"])
    print("total: %d cases, %d failed" % (total, failed))
    return EXIT_FAIL if failed else EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    directory = Path(args.corpus_dir) if args.corpus_dir else None
    failures = check_http(args.base_url, directory, timeout=args.timeout)
    corpus = load_corpus("http", directory)
    print("http corpus: %d cases, %d passed" % (corpus.count, corpus.count - len(failures)))
    _print_failures(failures)
    return EXIT_FAIL if failures else EXIT_OK


def _cmd_demo(args: argparse.Namespace) -> int:
    print("preconform %s" % __version__)
    samples = [
        ("GET", {"If-None-Match": '"v1"'}, '"v1"'),
        ("GET", {"If-None-Match": '"other"'}, '"v1"'),
        ("PUT", {"If-Match": '"stale"'}, '"v1"'),
        ("PUT", {"If-Match": '"v1"'}, '"v1"'),
        ("POST", {"If-None-Match": '"v1"'}, '"v1"'),
        ("GET", {"If-Unmodified-Since": "Wed, 21 Oct 2015 07:27:00 GMT"}, '"v1"'),
    ]
    representation = Representation(
        exists=True,
        etag='"v1"',
        last_modified=parse_http_date("Wed, 21 Oct 2015 07:28:00 GMT"),
    )
    for method, headers, _etag in samples:
        decision = evaluate(method, headers, representation, 200)
        rendered = ", ".join("%s: %s" % item for item in headers.items())
        print("  %-4s %-58s -> %-20s %d" % (method, rendered, decision.outcome, decision.status))

    report = run_offline()
    failed = 0
    total = 0
    for name in ("etag", "dates", "preconditions"):
        entry = report[name]
        total += entry["count"]
        failed += len(entry["failures"])
        if entry["failures"]:
            _print_failures(entry["failures"])
    if failed:
        print("demo: %d of %d offline cases failed" % (failed, total))
        return EXIT_FAIL

    with serve() as base_url:
        http_failures = check_http(base_url)
    http_count = load_corpus("http").count
    if http_failures:
        _print_failures(http_failures)
        print("demo: %d of %d http cases failed" % (len(http_failures), http_count))
        return EXIT_FAIL

    print(
        "demo: all checks passed (%d offline cases, %d end-to-end cases)"
        % (total, http_count)
    )
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="preconform",
        description="Conformance corpus for HTTP precondition evaluation (RFC 9110 section 13).",
    )
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    etag = subparsers.add_parser("etag", help="parse an entity-tag list")
    etag.add_argument("--value", required=True)
    etag.set_defaults(handler=_cmd_etag)

    date = subparsers.add_parser("date", help="parse an HTTP-date")
    date.add_argument("--value", required=True)
    date.add_argument("--now", help="reference instant for rfc850 two-digit years")
    date.set_defaults(handler=_cmd_date)

    explain = subparsers.add_parser("explain", help="evaluate one request's preconditions")
    explain.add_argument("--method", required=True)
    explain.add_argument("--etag")
    explain.add_argument("--last-modified")
    explain.add_argument("--missing", action="store_true", help="no current representation")
    explain.add_argument("--status", type=int, default=200, help="unconditional status")
    explain.add_argument("--if-match")
    explain.add_argument("--if-none-match")
    explain.add_argument("--if-modified-since")
    explain.add_argument("--if-unmodified-since")
    explain.add_argument("--range", help="only used to show the If-Range boundary")
    explain.add_argument("--if-range")
    explain.add_argument("--json", action="store_true")
    explain.set_defaults(handler=_cmd_explain)

    corpus = subparsers.add_parser("corpus", help="run the offline corpora")
    corpus.add_argument("--corpus-dir")
    corpus.set_defaults(handler=_cmd_corpus)

    check = subparsers.add_parser("check", help="run the HTTP corpus against a URL")
    check.add_argument("--base-url", required=True)
    check.add_argument("--corpus-dir")
    check.add_argument("--timeout", type=float, default=10.0)
    check.set_defaults(handler=_cmd_check)

    demo = subparsers.add_parser("demo", help="show samples and run every corpus")
    demo.set_defaults(handler=_cmd_demo)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except EntityTagError as error:
        print("error: %s" % error, file=sys.stderr)
        return EXIT_FAIL
    except OutOfScope as error:
        print("out of scope: %s" % error, file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
