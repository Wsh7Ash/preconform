# Project spec — preconform

## Problem

HTTP conditional requests (§13 of RFC 9110) are implemented everywhere and
tested nowhere in common. Each server, framework and CDN checks its own reading
of four header fields and one evaluation order, so a request that a CDN answers
`304` can be answered `200` by the origin behind it, and a `PUT` guarded by
`If-Match` can fail on one stack and overwrite on another.

A maintainer who wants to know "does my implementation agree with the
specification, and where does it differ from the others?" has no artefact to
consult. There is no shared vector set, no shared vocabulary for the decision,
and no way to compare two implementations without writing the cases twice.

## Goal

Produce the missing artefact: a portable, machine-readable conformance corpus
for precondition evaluation, a reference implementation of the rules as written,
and a harness that can run the corpus against a live origin.

## The artefact

`corpus/*.json` — four files, 111 cases, readable by any language:

| File | Cases | Subject |
|---|---|---|
| `etag.json` | 21 | Entity-tag syntax and field-value parsing (§8.8.3, §13.1.1) |
| `dates.json` | 21 | HTTP-date parsing (§5.6.7) |
| `preconditions.json` | 50 | Evaluation order, gate and ignore rules (§13.1, §13.2.1, §13.2.2) |
| `http.json` | 19 | Response side, end to end against an origin |

The Python package is a reference reader and a harness. It is not the product.

## Decision vocabulary

One closed set, so a case is comparable across implementations:

| Outcome | Meaning | Status |
|---|---|---|
| `perform` | No precondition decided the result; apply the method and answer as if unconditional | the unconditional status |
| `not-modified` | `If-None-Match` or `If-Modified-Since` was false on `GET`/`HEAD` | 304 |
| `precondition-failed` | `If-Match` or `If-Unmodified-Since` was false | 412 |

Additionally each decision carries `ignored`, the names of conditional fields
the specification requires the recipient not to evaluate. The list is part of
the expected value: `perform` reached by ignoring a field is a different answer
from `perform` reached by evaluating it.

## Rules encoded

1. §13.2.1 — preconditions are ignored when the unconditional response would not
   be 2xx or 412, and for `OPTIONS`, `TRACE` and `CONNECT`.
2. §13.2.2 step 1 — `If-Match` first; if it is present, `If-Unmodified-Since` is
   ignored because the step continues to step 3.
3. §13.2.2 step 2 — `If-Unmodified-Since`, ignored when the field is unparsable
   or when the representation has no modification date.
4. §13.2.2 step 3 — `If-None-Match`; false on `GET`/`HEAD` is `304`, false
   otherwise is `412`; if present, `If-Modified-Since` is ignored.
5. §13.2.2 step 4 — `If-Modified-Since`, only on `GET`/`HEAD`, ignored when
   unparsable or without a modification date.
6. §13.1.1 — `If-Match` uses strong comparison; an invalid or empty list is
   false; `*` matches only an existing representation.
7. §13.1.2 — `If-None-Match` uses weak comparison; an invalid or empty list is
   true; `*` matches only an existing representation.
8. §8.8.3 — `etagc` may contain `,`; `W/` is case-sensitive.
9. §5.6.7 — three date formats, and the rfc850 rule that a timestamp more than
   50 years in the future means the most recent past year with those digits.

`If-Range` (§13.1.5) and `Range` selection are out of scope; see
`docs/DIVERGENCES.md`.

## Non-goals

- Not a web framework, middleware or production server. `server.py` is a
  fixture with two resources and a deterministic clock.
- Not a proxy or cache conformance suite. `Vary`, freshness and revalidation are
  different decisions.
- Not a network scanner. `check` sends one request per case plus one reset, and
  is meant for origins you own or are authorised to test.
- Not a certification. A passing run means "agrees with this corpus", not
  "conformant".

## Constraints

- Python 3.11+ standard library only, so the harness runs anywhere with no
  install step and no supply-chain surface.
- Deterministic: no wall-clock dependence in any case. rfc850 cases carry the
  reference instant they were written against.
- The corpus must be readable without the Python package.

## Acceptance criteria

All of these were run before publication:

| # | Criterion | Command | Expected |
|---|---|---|---|
| 1 | Every offline case agrees with the reference implementation | `python -m preconform corpus` | `total: 92 cases, 0 failed` |
| 2 | Every end-to-end case agrees with the loopback origin | `python -m preconform demo` | `all checks passed (92 offline cases, 19 end-to-end cases)` |
| 3 | Test suite passes | `python -m unittest discover -s tests` | `OK`, 118 tests |
| 4 | Sources compile | `python -m compileall -q preconform tests` | exit 0 |
| 5 | Corpus integrity holds | included in the suite | unique ids, vocabulary closed, statuses agree, `ignored` subset of the four fields |
| 6 | The harness is not vacuous | included in the suite | five wrong exchanges each produce a reported problem |
| 7 | Corpus is idempotent under repetition | included in the suite | two consecutive HTTP runs both pass |
| 8 | An out-of-scope request is refused, not guessed | `python -m preconform explain --method GET --range bytes=0-3 --if-range '"v1"'` | exit 2, message naming `rangeconform` |

## Definition of done

The repository contains the corpus, the reference implementation, the harness,
the tests, `README.md`, `RESULTS.md`, `LICENSE`, `CHANGELOG.md`,
`CONTRIBUTING.md`, `THIRD_PARTY_NOTICES.md`, a CI workflow that runs criteria
1–4 on three Python versions, and documentation that states what the corpus does
not cover.
