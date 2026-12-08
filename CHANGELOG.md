# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html). For a corpus, a
breaking change is any change to a case id, a case's expected value, or the
decision vocabulary.

## [1.0.0] — 2026-12-08

First release.

### Added

- `corpus/etag.json` — 21 cases for entity-tag syntax and field-value parsing
  (§8.8.3, §13.1.1).
- `corpus/dates.json` — 21 cases for the three HTTP-date formats, including the
  rfc850 two-digit-year rule and its 50-year boundary (§5.6.7).
- `corpus/preconditions.json` — 50 cases for evaluation order, the §13.2.1 gate,
  and every ignore rule (§13.1, §13.2.2).
- `corpus/http.json` — 19 end-to-end cases, including create, overwrite, delete,
  `304`, and follow-up reads that prove a rejected write did not mutate the
  resource.
- Reference implementation: `etag.py`, `dates.py`, `preconditions.py`.
- Loopback origin with a deterministic clock and a `/__reset` hook.
- CLI: `etag`, `date`, `explain`, `corpus`, `check`, `demo`.
- 118 tests, including five negative controls that require the comparator to
  reject a wrong exchange.

### Fixed before release

- `dates.py` rejected hour `00`, so every midnight timestamp parsed as invalid.
- `server.py` omitted `Content-Length` on a bodyless `201`, which left an
  HTTP/1.1 client waiting for a body until it timed out.

Both were found by running the corpus against the implementation while it was
being written; see `RESULTS.md`.

### Deliberately not included

- `If-Range` and `Range` selection (§13.2.2 step 5). Owned by
  [`rangeconform`](https://github.com/Wsh7Ash/rangeconform); this project raises
  `OutOfScope` rather than approximating it.
- Multiple representations selected by `Vary`.
