# Results — preconform

Observed on 2026-12-08 locally on Windows, Python 3.13.15. The GitHub Actions
workflow runs the same suite on Ubuntu with Python 3.11–3.13. Nothing here is
projected.

## Commands

```bash
python -m unittest discover -s tests -v
python -m compileall -q preconform tests
python -m preconform corpus
python -m preconform demo
python -m preconform check --base-url http://127.0.0.1:PORT
```

## Test and corpus counts

| Check | Result |
|---|---|
| Unit tests | **118 passed**, 0 failed |
| `compileall` | exit 0 |
| `etag` corpus | 21 cases, 21 passed |
| `dates` corpus | 21 cases, 21 passed |
| `preconditions` corpus | 50 cases, 50 passed |
| `http` corpus | 19 cases, 19 passed |
| Total corpus cases | **111** |
| `demo` | `all checks passed (92 offline cases, 19 end-to-end cases)` |

The offline corpora total 92 cases; `http.json` adds 19 that run against the
loopback origin.

## Defects found by the corpus while building it

Both were in the reference implementation, not in the data. Each was found by
running the corpus before any test suite existed, which is the reason the corpus
was written first.

### 1. Every timestamp in the first hour of the day was rejected

`dates.py` validated the hour with `1 <= hour <= 23`, copying the field width
(`2DIGIT`) instead of the range. `Thu, 01 Jan 1970 00:00:00 GMT` — the epoch,
and an ordinary `Last-Modified` value — parsed as `invalid`.

```text
preconform.corpus.CorpusError: case date-rfc850 has an unparseable 'now'
```

The `now` field of an rfc850 case was the first input with hour `00`, so the
failure surfaced as a corpus load error rather than as a date failure. Fixed by
using `0 <= hour <= 23`; `test_midnight_is_valid` pins it.

### 2. A bodyless `201` hung the client

The loopback origin only emitted `Content-Length` when it wrote a body. A `PUT`
that created a resource answers `201` with no body, so on a persistent HTTP/1.1
connection the client had no length and no chunked encoding to end the message
and waited until the timeout.

```text
FAIL http-put-create-with-if-none-match-star: transport error: timed out
```

Statuses defined to carry no content (`1xx`, `204`) must not carry
`Content-Length`, and `304` does not need one. Every other status must delimit
its body, including an empty one. `test_create_returns_a_framed_empty_201` pins
the fix, and `test_matching_if_none_match_is_a_bodyless_304` pins the other side
of the rule.

## Negative controls

`tests/test_http_corpus.py` feeds deliberately wrong exchanges to
`_check_exchange` and requires a non-empty problem for each:

| Wrong exchange | Reported problem mentions |
|---|---|
| `200` where the case expects `304` | `status` |
| `304` without the expected `ETag` | `ETag` |
| `Content-Length` present where the case forbids it | `Content-Length` |
| Body one byte short | `body` |
| Body present on a `304` | `empty body` |

A correct exchange returns `None`, so the comparator is not rejecting
everything. `tests/test_corpus_execution.py` also runs a deliberately wrong case
against the live origin and requires the runner to report it rather than raise.

## Corpus composition

| Corpus | Class | Cases |
|---|---|---|
| `etag` | Single strong, weak and empty tags, commas inside quotes, obs-text | 5 |
| `etag` | List spacing, quoting and OWS | 4 |
| `etag` | Wildcard and the empty list | 2 |
| `etag` | Invalid values: unquoted, lowercase `w/`, unterminated, trailing text, single quotes, inner space, escaped quote, trailing/doubled comma, `*` in a list | 10 |
| `dates` | IMF-fixdate valid and invalid | 10 |
| `dates` | rfc850, including the 50-year boundary | 5 |
| `dates` | asctime valid and invalid | 3 |
| `dates` | Empty and non-date values | 2 |
| `dates` | Borderline `now`/padding cases | 1 |
| `preconditions` | `If-Match` | 12 |
| `preconditions` | `If-Unmodified-Since`, including every ignore rule | 8 |
| `preconditions` | `If-None-Match` | 11 |
| `preconditions` | `If-Modified-Since`, including every ignore rule | 8 |
| `preconditions` | Ordering, the §13.2.1 gate and method gating | 8 |
| `preconditions` | `DELETE` with a validator | 2 |
| `preconditions` | `OPTIONS` / `TRACE` | 2 |
| `http` | `If-None-Match` on `GET`/`HEAD` | 4 |
| `http` | `If-Modified-Since` and precedence | 3 |
| `http` | `If-Match` on `GET` and `PUT`, including stale writes that must not mutate | 4 |
| `http` | Create and overwrite with the wildcard | 2 |
| `http` | `If-Range`-free `OPTIONS`, `DELETE`, `POST` | 3 |
| `http` | Missing resource and conditional `GET` on it | 3 |

The `preconditions` rows overlap by design: a case such as
`if-unmodified-since-ignored-by-if-match` is both an `If-Unmodified-Since` case
and an ordering case. The table is a reading of the case ids, not a computed
metric.

## Limits of this evidence

- A green run shows that the reference implementation matches the corpus. It is
  not evidence about any third-party server; that requires `check` against a
  live origin.
- The HTTP corpus runs against a loopback origin written for this repository. It
  exercises the harness and the rules, not the network behaviour of a CDN or a
  reverse proxy.
- No external implementation was executed. `docs/DIVERGENCES.md` separates what
  the RFC text leaves open from what was observed here.
- The `demo` command's first six lines are printed samples from the evaluator,
  not corpus cases; the pass/fail line below them covers all 111 cases.
