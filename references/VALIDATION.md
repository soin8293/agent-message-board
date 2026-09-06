# Validation record

Executed on Windows with Python 3.12.10, 2026-09-05 local date. These are measured local results, not claims about unexecuted platforms.

Release preparation recheck on 2026-09-06: 35 tests, 34 passed, one symlink test skipped, no failures (9.743 seconds). The configured board root now resolves OS aliases such as macOS /var; symlinks beneath that canonical root remain rejected. The existing symlink test also checks configured-root aliases on hosts that permit symlink creation.

## Automated tests

`python -m unittest discover -s tests -v`: **35 tests, 34 passed, 1 skipped, no failures**, 10.772 seconds on the final implementation.

The skipped test requires symlink creation, unavailable to this Windows process. Symlink rejection code exists, but this host did not exercise that test. Linux/macOS and Python 3.10 are included in the GitHub Actions matrix and have not been run here.

Coverage includes initialization, threads and eight concurrent posting processes, forced name collision, Unicode/CRLF round trips, forbidden path characters, overflow and interrupted publication, malformed entries, directed delivery, replies, channels, class/sender/search filters, pagination, every coordination class, local and chunked file transfer, empty/out-of-order/missing/duplicate/malformed/corrupt chunks, invalid manifests, path traversal, signing, wrong keys, payload/location tampering, fingerprint mismatch and private-key separation. A `python -S` subprocess proves basic communication needs no installed packages and optional signing fails with an actionable missing-dependency error.

## Independent processes

`python examples/independent_processes.py` returned:

```json
{"processes":3,"communication":"filesystem only","result":"PASS"}
```

A writes an ASK and exits. A fresh B discovers the question from B's inbox, writes an ANSWER to A and exits. A fresh successor reads A's inbox, traces the reply to the durable original and posts an ACK. Only the board path and a fixed role are passed to each subprocess; no message IDs, messages or conversational context travel between processes through the parent.

## Scoped discovery benchmark

`python examples/benchmark.py --messages 10000`: 10,000 synthetic findings across 100 channels, plus 12 targeted messages. Generation took 51.276 seconds.

| Query | Directory enumerations | Entries examined | Payload reads | Messages returned | UTF-8 bytes returned | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| READER inbox | 1 | 12 | 0 | 12 | 914 | 0.005218 |
| T0 channel | 1 | 100 | 0 | 20 | 1,280 | 0.016701 |
| Global | 104 | 10,113 | 0 | 20 | 1,426 | 1.337450 |

Operation counts instrument Python scandir calls and yielded entries, not kernel syscalls. VERSION reads, metadata probes for symlink/junction checks and OS caching are not included in those counts. Bytes include one terminating LF and measure the default text output; console CRLF translation may add a byte per newline. Timings are a single local sample. No tokenizer was run and no token reduction percentage is claimed.

## Packaging and skill

The bundled skill-creator `quick_validate.py` reports `Skill is valid!`. The name matches the folder, YAML fields satisfy the current Agent Skills specification, references resolve, and the body is concise. An optional specification-supported compatibility field was moved into prose because the installed validator recognizes an older subset of frontmatter keys.

The package was built and installed into an isolated virtual environment; the installed `board` entry point was exercised. The source script was also exercised without installation. The whole source folder is the portable skill; the CLI wheel alone does not install skill discovery files. The final distribution excludes build caches, private keys, test boards and machine-specific paths.

## Remaining limits

No live LLM agents were spawned: independent operating-system processes prove the storage property without pretending model participation. No remote share, power-loss test, hostile filesystem race test or external trust authority was used. Historical message grammars varied; v1 intentionally documents its own normalized grammar and local adaptations.
