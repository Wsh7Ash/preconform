# Why this corpus did not already exist

## The claim

There is no portable, machine-readable conformance corpus for HTTP precondition
evaluation. The four conditional request fields are implemented by every server
and framework in existence, and each one tests them in its own repository, in
its own language, against its own reading of the section. No artefact lets a
maintainer compare those readings.

## Evidence gathered

The HTTP Working Group's testing resources page
(`httpwg/wiki/wiki/HTTP-Testing-Resources`) opens with:

> Note that there is no official conformance test suite. These tests have not
> been vetted for correctness by the HTTP Working Group, and the authority for
> conformance is always the relevant specification.

The page then lists the suites the WG knows about: `h2spec` (HTTP/2 framing),
`cache-tests.fyi` (caching), `Co-Advisor` and `VTest` (intermediary behaviour),
`REDbot` and `httplint` (message linting), Content-Disposition browser tests
(`tc2231`), Structured Field Values tests, WebServer Tester, Daft, and Http11Probe.
Not one of them evaluates `If-Match`, `If-None-Match`, `If-Unmodified-Since` or
`If-Modified-Since`.

Checked individually:

| Artefact | What it contains | Verdict |
|---|---|---|
| `httpwg/structured-field-tests` | ~2,100 JSON cases for RFC 9651 parsing and serialisation | Conditional headers are legacy fields, not structured fields; different layer |
| `cache-tests.fyi` | Cache storage, reuse and invalidation | Asserts what a cache does with a stored response, not which precondition an origin evaluates |
| `h2spec`, Http11Probe | Frame and message compliance | Semantics are explicitly out of scope |
| Content-Disposition tests (`tc2231`) | Browser handling of a download header | Different header, different decision |
| `wpt/fetch` | How a browser constructs and preserves `Request` headers | Asserts the client sends `If-None-Match`, not how a server evaluates it |
| Content negotiation / `Vary` work | Which representation a cache selects | Adjacent problem: representation selection, not precondition order |

The implementations themselves confirm the gap by filling it locally: the
conditional request logic in a typical server or framework is accompanied by
unit tests written in that project's language, asserting its chosen status
mapping. Those tables cannot be run against another implementation, cannot be
diffed against each other, and are not published as data.

A search for a shared JSON or YAML vector set for conditional requests returned
no such artefact.

## What is different about this artefact

1. **The data is the product.** `corpus/*.json` can be consumed by an
   implementation in any language. The Python package exists to run it, not to
   define it.
2. **The ignore rules are asserted, not implied.** Most test tables check a
   status code, which lets a server that evaluates the wrong field pass by
   coincidence. Here each case carries the list of fields the specification says
   must be ignored, and that list is compared.
3. **The order is the subject.** §13.2.2 is a decision procedure with two jumps
   that skip a field; a corpus that tests the four fields independently cannot
   see a server that evaluates them in the wrong order. The ordering cases exist
   precisely to fail such a server.
4. **Ambiguity is data, not a bug.** Where the specification leaves more than one
   interoperable answer, the case records the alternatives instead of pretending
   there is one truth. See `docs/DIVERGENCES.md`.
5. **It is non-vacuous by construction.** The suite feeds deliberately wrong
   exchanges to the comparator and requires a failure, so a green run is evidence
   that the harness can see defects.
6. **It states its own edge.** `If-Range` is refused rather than approximated,
   and the refusal names the corpus that owns it. A boundary the artefact
   declares is more useful than one it blurs.

## Honest limits of the claim

- The corpus is not an IETF product and carries no WG endorsement.
- It models a single selected representation per case. Multi-representation
  resources, where `Vary` decides which ETag is current, are a different problem.
- It cannot encode every server policy. A server may be permitted to ignore all
  conditional fields on a given method; the cases record what the specification
  requires of a recipient that evaluates them.
- No third-party implementation was executed while building this corpus, so the
  corpus is a reading of normative text rather than a survey of observed
  behaviour. That is a limit of the evidence, not of the artefact: running
  `check` against a server is how the survey happens.
