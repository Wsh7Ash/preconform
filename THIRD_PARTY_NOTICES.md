# Third-party notices

## Code

This repository contains no third-party code. `preconform` uses only the Python
standard library and vendors no dependencies, so there is no bundled licence to
carry.

## Specification text

The corpus and documentation quote short passages from **RFC 9110, HTTP
Semantics**, and refer to its section numbers throughout.

- Title: RFC 9110 — HTTP Semantics
- Authors: R. Fielding, M. Nottingham, J. Reschke (eds.)
- Date: June 2022
- URL: https://www.rfc-editor.org/rfc/rfc9110.html

RFC text is subject to the IETF Trust's legal provisions relating to IETF
documents (https://trustee.ietf.org/license-info). Quotations here are short,
attributed, and used to explain the rule each case encodes. The corpus is not an
IETF product and is not endorsed by the IETF or the HTTP Working Group; the
specification remains the authority for conformance.

## Referenced projects

Named for comparison only; no code from them is included.

- `httpwg/structured-field-tests` — a JSON corpus for Structured Field Values
- `cache-tests.fyi` — a cache behaviour test suite
- `h2spec`, `Http11Probe` — HTTP/2 and HTTP/1.1 message conformance tools
- `wpt` (web-platform-tests) — browser conformance tests
- `rangeconform` — this project's companion corpus for byte ranges, by the same
  author

## Corpus data

The 111 cases are original work derived from the specification. They are released
under the same MIT licence as the rest of the repository; see `LICENSE`.
