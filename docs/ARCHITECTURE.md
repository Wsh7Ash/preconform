# Architecture

```text
corpus/*.json ──► corpus.load_corpus ──► check_* ──► reference implementation
                                              │
                                              ├──► observed decision
                                              └──► compare against expect/ignored
                                                        │
                                                        └──► failure list ──► exit code
```

For the HTTP corpus the reference implementation lives on the other side of a
socket instead of in the same process:

```text
corpus/http.json ──► corpus.check_http ──► HTTP request ──► server.py
                                                   │
                                                   └── preconditions.evaluate
```

## Modules

| Module | Responsibility | Depends on |
|---|---|---|
| `etag.py` | `EntityTag`, `parse_entity_tag`, `parse_etag_list`, `strong_match`, `weak_match` | standard library only |
| `dates.py` | `parse_http_date`, `format_http_date`, `resolve_two_digit_year` | standard library only |
| `preconditions.py` | `Representation`, `Decision`, `evaluate`, `OutOfScope` | `etag.py`, `dates.py` |
| `corpus.py` | Corpus loading, offline runners, HTTP runner, comparator | `etag.py`, `dates.py`, `preconditions.py` |
| `server.py` | Loopback origin: two resources, a deterministic clock, `/__reset` | `corpus.py`, `preconditions.py` |
| `cli.py` | `etag`, `date`, `explain`, `corpus`, `check`, `demo` | all of the above |

`etag.py` and `dates.py` have no dependency on the corpus or the server, so they
can be read as standalone parsers and lifted into another project.

## The decision type

`evaluate` returns an immutable `Decision`:

```python
Decision(outcome="not-modified", status=304, step=3,
         reason="If-None-Match evaluated to false: weak comparison matched",
         ignored=())
```

`outcome` is the vocabulary the corpus asserts. `status` is the status the
decision implies, so a caller does not have to map outcomes to codes itself.
`step` records which numbered step of §13.2.2 produced the answer, which is the
only way to tell "performed because nothing applied" from "performed because the
gate at step 0 skipped everything". `ignored` is the set of fields the
specification required the recipient not to evaluate.

`reason` is documentation for a human reading `explain` output. It is not
asserted by the corpus, so its wording can change without breaking a case.

## Evaluation order

`evaluate` is a transcription of §13.2.2, including the control flow:

1. Step 0 gate: if the unconditional status is neither 2xx nor 412, or the
   method is `OPTIONS`/`TRACE`/`CONNECT`, return `perform` immediately.
2. Step 1: `If-Match`. False → `412`. True and `If-Unmodified-Since` present →
   record it as ignored and fall through to step 3, never executing step 2.
3. Step 2: `If-Unmodified-Since`, when step 1 did not run.
4. Step 3: `If-None-Match`. False on `GET`/`HEAD` → `304`; false otherwise →
   `412`. True and `If-Modified-Since` present → record it as ignored and skip
   step 4.
5. Step 4: `If-Modified-Since`, only on `GET`/`HEAD`.
6. Step 5: `If-Range` — refused, see `DIVERGENCES.md`.
7. Step 6: `perform`.

Implementing the skips as control flow rather than as a list of fields to ignore
is what makes the ignore rules observable: a field is in `ignored` only if the
code actually reached the branch that would have evaluated it.

## The fixture

`server.py` is a `ThreadingHTTPServer` with an in-memory `Store`:

| Path | Before reset | After `PUT` |
|---|---|---|
| `/artifact.bin` | 16 bytes, `ETag "v1"`, fixed `Last-Modified` | replaces the body, derives a new ETag from SHA-256, advances the clock by one second |
| `/missing.bin` | does not exist | creates it |
| `/__reset` | restores both | — |

The clock starts at the fixture's `Last-Modified` and advances one second per
write, so a mutation always produces a different `Last-Modified` and a case can
assert that a validator changed without depending on wall-clock time.

`serve()` binds port 0, yields the base URL, and shuts the server down on exit,
so the tests never collide on a port and never leave a listener behind.

## Why the corpus is checked twice

`check_etag`, `check_dates` and `check_preconditions` call the implementation
directly. `check_http` sends bytes. The two paths can fail independently: a
correct evaluator behind a server that frames responses badly still produces a
client that hangs, which is exactly the second defect recorded in `RESULTS.md`.
A corpus that only exercised the in-process path would have missed it.

## Error handling

| Situation | Behaviour |
|---|---|
| Corpus file missing or not JSON | `CorpusError`, non-zero exit |
| Duplicate or missing id | `CorpusError` at load time |
| Case fails | Appended to the failure list; the run continues |
| Evaluation raises | Caught per case and reported as a failure, so one bad case does not hide the rest |
| Unparsable `now` or `last_modified` in a case | `CorpusError` — a malformed case is not a failing implementation |
| `GET` with `Range` and `If-Range` | `OutOfScope`; CLI exits `2` |
| Transport error | Reported as a case failure with the case id |
