# Usage

Every command is `python -m preconform <subcommand>`. No installation step is
needed: run from the repository root, or put the directory containing the
`preconform` package on `PYTHONPATH`.

## `etag` — parse a conditional field value

```bash
python -m preconform etag --value '"a", W/"b"'
```

```text
"a" weak=false opaque='a'
W/"b" weak=true opaque='b'
```

Other outputs: `wildcard` for `*`, `empty list` for an empty value, `invalid` for
anything the grammar does not accept. Exit code is always `0` — the command
reports, it does not judge.

## `date` — parse an HTTP-date

```bash
python -m preconform date --value "Sun, 06 Nov 1994 08:49:37 GMT"
```

```text
1994-11-06T08:49:37Z
```

Prints `invalid` when the value does not parse. For rfc850 values, pass the
reference instant so the two-digit year is deterministic:

```bash
python -m preconform date --value "Sunday, 06-Nov-77 08:49:37 GMT" \
  --now "Tue, 08 Dec 2026 00:00:00 GMT"
```

```text
1977-11-06T08:49:37Z
```

Without `--now` the current clock is used, which is correct behaviour for a
recipient but makes the output depend on the date you run it.

## `explain` — evaluate one request

```bash
python -m preconform explain --method PUT --etag '"v1"' \
  --last-modified "Wed, 21 Oct 2015 07:28:00 GMT" \
  --if-match '"v1"' --if-unmodified-since "Tue, 20 Oct 2015 07:28:00 GMT"
```

```text
outcome: perform
status: 204
step: 6
reason: no precondition decided the result
ignored: If-Unmodified-Since
```

| Option | Meaning |
|---|---|
| `--method` | Request method (required) |
| `--etag` | Current `ETag` of the selected representation |
| `--last-modified` | Current `Last-Modified` |
| `--missing` | The resource has no current representation |
| `--status` | Unconditional status, default `200` |
| `--if-match`, `--if-none-match`, `--if-modified-since`, `--if-unmodified-since` | Field values to send |
| `--range`, `--if-range` | Only used to demonstrate the boundary; a `GET` with both raises `OutOfScope` |
| `--json` | Machine-readable output |

`--json` prints the same decision as an object with `outcome`, `status`, `step`,
`reason` and `ignored`.

## `corpus` — run the offline corpora

```bash
python -m preconform corpus
```

```text
etag            21 cases,  21 passed
dates           21 cases,  21 passed
preconditions   50 cases,  50 passed
total: 92 cases, 0 failed
```

Exit `0` when every case passes, `1` otherwise. `--corpus-dir DIR` reads from a
different directory, which is how a fork can carry its own cases.

## `check` — run the HTTP corpus against an origin

```bash
python -m preconform check --base-url http://127.0.0.1:8080 --timeout 5
```

```text
http corpus: 19 cases, 19 passed
```

Exit `0` when every case passes, `1` otherwise. Each case begins with
`PUT /__reset`, so the target must implement that hook or the run will report
failures. The expected fixture is described in
[`CORPUS_FORMAT.md`](CORPUS_FORMAT.md).

## `demo` — samples plus every corpus

```bash
python -m preconform demo
```

Prints six sample decisions, then runs all four corpora, including the HTTP one
against a loopback origin it starts itself. This is the single command the CI
workflow uses.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Everything asked for passed |
| `1` | A case failed, or an argument was not an entity-tag |
| `2` | Usage error, including a request whose outcome belongs to `rangeconform` |

## Using the corpus from another language

Read `corpus/preconditions.json` and implement the fields you need. The case
object is the contract:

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

Evaluate the case in your implementation, compare `outcome`, `status` and the
set `ignored`, and report the ids that differ. No part of the format depends on
Python.
