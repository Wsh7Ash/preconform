# Contributing

The corpus is the product, so the rules for changing it are stricter than for
code.

## Before you add a case

1. **Find the sentence.** Quote the RFC 9110 text that decides the case. A case
   without one is an opinion, and opinions belong in an issue rather than in the
   corpus.
2. **Decide requirement or option.** If the specification requires one answer,
   put it in `expect`. If it permits more than one, put the alternatives in
   `permit` and say why in `note`. Marking an option as a requirement turns a
   conforming server into a false failure.
3. **Check it is not already covered.** Search the ids and the values. Two cases
   that differ only in punctuation make the count misleading and the report
   noisy.

## Changing an expectation

If a case fails, there are two possibilities and they have different fixes.

- **The implementation is wrong.** Fix the implementation. This is the common
  case, and both defects in `RESULTS.md` were found this way.
- **The case is wrong.** Fix the case, and say in the commit message which
  sentence of the RFC the previous expectation contradicted.

Changing an expectation because the code disagrees with it inverts the purpose of
the corpus. If the specification is genuinely ambiguous, add a `permit` entry and
document the reading in `docs/DIVERGENCES.md` instead of picking a winner
silently.

## Case ids

- Lower case, hyphen separated, prefixed with the corpus name: `etag-`, `date-`,
  `http-`. `preconditions` cases have no prefix because the field name is the
  prefix (`if-match-...`).
- Name the behaviour, not the case number: `if-modified-since-on-post`, not
  `case-17`.
- Ids are stable. Renaming one is a breaking change for anyone who tracks
  failures by id.

## Running the checks

```bash
python -m unittest discover -s tests -v
python -m compileall -q preconform tests
python -m preconform corpus
python -m preconform demo
```

All four must pass. The CI workflow runs the same commands on Python 3.11, 3.12
and 3.13.

## Adding an HTTP case

- Every case starts from `/__reset`, so it may assume the fixture described in
  `docs/CORPUS_FORMAT.md`.
- A case that expects a write to succeed must read the resource back in `then`.
- A case that expects a write to be refused must read the resource back in
  `then` and assert the *old* value. A `412` with no follow-up does not prove the
  write was blocked by the precondition rather than by the handler.
- Do not assert `Content-Length` on a `304`: both presence and absence are
  conforming.

## Scope

Out of scope, by decision rather than by omission:

- `Range` and `If-Range` (see `docs/DIVERGENCES.md`).
- Content negotiation and `Vary`.
- Cache behaviour.
- Anything that requires a second representation of the same resource.

## Style

- Python 3.11+, standard library only. No new dependencies: the harness is meant
  to run with no install step.
- Keep `etag.py` and `dates.py` free of imports from the rest of the package, so
  they stay liftable.
- Comments explain *why* a rule exists, with the section number. A comment that
  restates the code is noise.
- No wall-clock dependence in a case. Pass `now` explicitly.
