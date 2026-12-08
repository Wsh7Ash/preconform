# preconform

A portable conformance corpus for HTTP precondition evaluation (RFC 9110 §13).

`If-Match`, `If-Unmodified-Since`, `If-None-Match` and `If-Modified-Since` are
implemented by every web server, CDN, object store, framework and static file
middleware in existence, and each of them tests the behaviour in its own source
tree. The HTTP Working Group's testing page states that "there is no official
conformance test suite", and the suites it lists cover HTTP/2 framing, caching,
Structured Fields and Content-Disposition — not precondition evaluation. The
consequence is visible: implementations disagree about whether an unparsable
`If-Match` fails the request or is ignored, whether `If-None-Match` beats
`If-Modified-Since`, and what a `304` is allowed to contain.

`preconform` is the missing artefact: 92 language-neutral cases for the four
fields and their evaluation order, a reference implementation of the rules as
written, and a loopback origin that checks the response side end to end.

## The gap this fills

| Existing artefact | What it covers | Why it is not this |
|---|---|---|
| `httpwg/wiki/HTTP-Testing-Resources` | The WG's list of known suites | Lists none for conditional requests; says so itself |
| `httpwg/structured-field-tests` | Structured Field Values | Different layer; conditional headers are not structured fields |
| `cache-tests.fyi` | Cache storage and reuse | Asserts caching, not precondition decisions |
| `h2spec`, Http11Probe | HTTP/2 and HTTP/1.1 message framing | Semantics are out of scope |
| Content-Disposition tests (`tc2231`) | Browser download behaviour | Adjacent header, different decision |
| `wpt/fetch` | How a browser constructs `Request` | Client-side header handling, not server evaluation |
| Per-implementation test tables | Each server's own expectations | Not portable, written per language, and they encode different readings of the same rule |

## What is in the corpus

111 cases across four files:

| Corpus | Cases | Question answered |
|---|---|---|
| `corpus/etag.json` | 21 | Is this `If-Match` / `If-None-Match` value an entity-tag list, a wildcard, an empty list, or invalid? |
| `corpus/dates.json` | 21 | Does this value parse as an HTTP-date, and to which instant? |
| `corpus/preconditions.json` | 50 | Given a method, headers and a selected representation, which precondition decides the result — and which fields must be ignored? |
| `corpus/http.json` | 19 | What actually goes on the wire: status, `ETag`, body, and whether a rejected write left the resource untouched? |

Every case cites the section it comes from. Fields the RFC says a recipient
**MUST ignore** are asserted by name, so a server that evaluates
`If-Modified-Since` alongside `If-None-Match` fails the case rather than
silently agreeing on the status code.

## Features

- A strict reference implementation of RFC 9110 §13.1, §13.2.1, §13.2.2,
  §8.8.3 and §5.6.7.
- A decision vocabulary that does not assume one server's status mapping:
  `perform`, `not-modified`, `precondition-failed`, plus the list of fields the
  RFC says must be ignored.
- Entity-tag parsing that survives a comma inside a quoted opaque tag, which is
  where naive `split(",")` implementations break.
- The rfc850 two-digit-year rule implemented the way §5.6.7 states it, including
  the exact 50-year boundary and a fixed reference clock so a case cannot change
  meaning with the calendar.
- An end-to-end HTTP corpus with create, overwrite, delete and `304` cases, and
  follow-up requests that prove a `412` did not mutate the resource.
- Non-vacuous harnesses: tests feed deliberately wrong responses to the
  comparator and require it to reject them.
- Python 3.11+ standard library only.

## Requirements

Python 3.11 or newer. No third-party packages.

## Quick start

```bash
git clone https://github.com/Wsh7Ash/preconform.git
cd preconform
python -m preconform corpus
python -m preconform demo
```

Explain one request:

```bash
python -m preconform explain --method PUT --etag '"v1"' --if-match '"v1"' \
  --if-unmodified-since "Tue, 20 Oct 2015 07:28:00 GMT"
```

```text
outcome: perform
status: 204
step: 6
reason: no precondition decided the result
ignored: If-Unmodified-Since
```

## Usage

```bash
python -m preconform etag --value '"a", W/"b"'
python -m preconform date --value "Sunday, 06-Nov-77 08:49:37 GMT" --now "Tue, 08 Dec 2026 00:00:00 GMT"
python -m preconform explain --method GET --etag '"v1"' --if-none-match '"v1"' [--json]
python -m preconform corpus [--corpus-dir DIR]
python -m preconform check --base-url http://127.0.0.1:8080 [--timeout 5]
python -m preconform demo
```

Exit codes: `0` pass, `1` a case failed, `2` a usage error or a request whose
outcome belongs to another corpus (`GET` with both `Range` and `If-Range`).

`check` expects the origin contract described in `corpus/http.json`: a 16-byte
representation at `/artifact.bin` with `ETag: "v1"` and a fixed
`Last-Modified`, a non-existent `/missing.bin` that `PUT` may create, and
`PUT /__reset` to restore the fixture. To test another server, copy the corpus
file and adjust `path` and the expected values; the reset hook is a convention of
this repository, not part of the corpus format.

## Corpus format

```json
{
  "id": "if-none-match-put-match",
  "method": "PUT",
  "headers": {"If-None-Match": "\"v1\""},
  "representation": {"exists": true, "etag": "\"v1\""},
  "unconditional_status": 204,
  "expect": {"outcome": "precondition-failed", "status": 412},
  "ignored": [],
  "spec": "13.1.2"
}
```

`expect` is the decision the reference evaluator must reach; `ignored` names the
fields the RFC requires to be ignored and is compared as a set. See
[`docs/CORPUS_FORMAT.md`](docs/CORPUS_FORMAT.md) for every field.

## Architecture

```text
preconform/
├── etag.py           entity-tag syntax, list parsing, strong/weak comparison
├── dates.py          the three HTTP-date formats, including the 50-year rule
├── preconditions.py  §13.2.2 evaluation order and the §13.2.1 gate
├── corpus.py         loaders, offline runners, HTTP runner
├── server.py         loopback origin for the response-side corpus
└── cli.py            etag / date / explain / corpus / check / demo
corpus/               the artefact: four JSON files
tests/                 integrity, execution and non-vacuity tests
```

Data flow: JSON → case loader → reference implementation → decision → compare
against `expect` and `ignored` → failure list → exit code.

## Observed output

```text
$ python -m preconform demo
preconform 1.0.0
  GET  If-None-Match: "v1"                                        -> not-modified         304
  GET  If-None-Match: "other"                                     -> perform              200
  PUT  If-Match: "stale"                                          -> precondition-failed  412
  PUT  If-Match: "v1"                                             -> perform              200
  POST If-None-Match: "v1"                                        -> precondition-failed  412
  GET  If-Unmodified-Since: Wed, 21 Oct 2015 07:27:00 GMT         -> precondition-failed  412
demo: all checks passed (92 offline cases, 19 end-to-end cases)
```

## Testing

```bash
python -m unittest discover -s tests -v
python -m compileall -q preconform tests
bash scripts/demo.sh
```

118 tests cover corpus integrity (unique ids, status/outcome agreement, an
`ignored` assertion wherever an ignore rule applies), every case against the
reference implementation, the end-to-end corpus against the loopback origin, and
negative controls that require the comparator to reject a wrong status, a
missing header, an unexpected header, a truncated body and a body on a `304`.
See [`RESULTS.md`](RESULTS.md).

## Limitations

- The corpus models one selected representation per case. It does not model
  content negotiation between several representations, which is where a
  `Vary`-aware cache and an origin can disagree about which ETag is current.
- `Last-Modified` strength is taken as given. Whether a particular origin's
  `Last-Modified` is a strong validator depends on its clock and `Date` header,
  which a static corpus cannot know.
- `If-Range` is deliberately out of scope: `GET` with both `Range` and
  `If-Range` raises `OutOfScope` and the CLI exits `2`. That decision is owned by
  [`rangeconform`](https://github.com/Wsh7Ash/rangeconform).
- `Range` without `If-Range` is not evaluated here; the corpus says nothing
  about range selection.
- The end-to-end corpus is tied to one fixture (16 bytes, `ETag "v1"`). It is a
  template for a target, not a universal probe.
- A green run says the reference implementation matches the corpus. It does not
  certify a third-party server unless you point `check` at it.
- The corpus is derived from the RFC text by one author. Ambiguities are marked
  in [`docs/DIVERGENCES.md`](docs/DIVERGENCES.md), but a second reading could
  still find a case that deserves a different answer.

## License

MIT. See [`LICENSE`](LICENSE).
