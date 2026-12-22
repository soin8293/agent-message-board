# Agent Discussion validation

Checked 2026-09-23 UTC on Windows. These are local development results, not a
published release or a measured improvement in reasoning quality.

## Dependencies and provider interfaces

Native host mode uses Python's standard library. The optional provider environment
was installed from the hashed `requirements-providers.lock` on Python 3.10.20.

| SDK | Tested version | Interface |
|---|---|---|
| openai | 3.19.0 | Responses API |
| anthropic | 1.8.0 | Messages API |
| google-genai | 2.25.0 | generate_content |

Tests used these actual SDKs with local mock HTTP transports. They checked request
shapes, selected models, output limits, response parsing and native usage fields.
State tests checked replay without another call, failed-call retention, rejection
of incomplete output, and eligibility checks before a network call. No provider
keys were configured; account access and live inference remain unverified.

The core and provider suites also ran on Python 3.11.15. No global Python upgrade
or GPU stack was required. The lock preserves the exact SDK and transitive versions;
refresh it deliberately when maintaining the adapters.

## Discussion and installation checks

The 0.2.2 review's final full suite ran **102 tests: 101 passed, one skipped**. The skip was the
existing symlink test because this Windows host cannot create the test symlink.
The suite includes proposal staging, explicit receipts, backlog over 20 messages,
full-body search, four-process idempotency, phase-transition recovery, author
responses, independent verification and conflicting concerns.

A real native-host forward test used two independent participants. It completed
two proposals, two reviews, an author response, independent verification and a
decision. All ten journal records matched their board projections; all three
readers acknowledged every record. One review found no material concern.

That test used a stable initial installation while fixes were made in source.
It exposed phase retry, prompt eligibility, author-response and onboarding gaps.
The fixes were regression-tested, then copied into the final installed skill with
hash readback. The final skill passed the official frontmatter validator. The
native discussion is behavioral evidence; failure-injection probes are synthetic.

An installed wheel completed a separate synthetic lifecycle outside the source
folder on Python 3.10. The viewer wheel smoke also checked bundled assets, complete
message bodies and read-only behavior. Documentation links and private-data checks
passed. CI now includes core discussion commands and a separate locked-SDK job;
hosted CI has not been run for these local changes.

## 0.2.1 code review

The second review found and fixed concrete gaps that the initial suite missed:

- Status on a missing path created a board/database. Only explicit `start` now
  creates storage; status, read and prompt use read-only database connections.
- Projection recovery inspected only the newest 1,000 entries and matched only
  an opening marker. It now pages through the channel and verifies the complete
  body, sender and message type before reusing a saved entry.
- API calls could use a key already occupied by a native record, then fail after
  spending the call. Occupied and reserved keys now fail before calling.
- Blank gold answers could score blank model outputs as correct. Blank gold is
  rejected; unknown gold must be null. Missing model answers remain failures when
  the gold is known. Invalid input shapes and nonfinite usage are rejected.
- Prompts carried storage paths, hashes and unrelated history. They now contain
  discussion content selected for the requested step, with scope stated explicitly.

New regression tests cover these cases. Independent mock-call controls verified
that a fresh API step and its replay still make exactly one call. On a copy of the
real test journal, the verification prompt fell from 26,225 to 15,079 characters;
the decision prompt fell from 26,223 to 22,826. These are character counts, not
token estimates or measured cost savings. The live journal was not changed.

## 0.2.2 failure and concurrency review

The next pass added interrupted-install, input-boundary and provider failure tests.
Interrupted first installs and updates now resume from the same source without
mistaking already-updated files for user edits. The manifest is written atomically;
an OS-owned lock prevents competing installers from interleaving changes.

Typed records now reject unknown fields and malformed verification outcomes before
commit. This closes a case where an unsupported nested field fit the compact
64 KiB bound but exceeded the board's limit when rendered with indentation.

Provider setup checks run before key reservation. Eligibility, the prompt snapshot
and reservation share a transaction, and native submissions respect API-reserved
keys. Client cleanup cannot discard a returned completion. A local failure saving
a successful response stays pending with an explicit possible-output-loss warning;
it is not mislabeled as inference failure and never triggers another call.

Independent post-fix checks covered core transitions/recovery and 28 provider
cases. Tests exercised all three SDK-owned constructors through mock HTTP
transports, including one-request-only behavior for HTTP 503. No live requests
were made. These controls are distinct from real model access or quality testing.

## Practical limits

Use concise, supervised discussions on a local filesystem. Sessions are bounded
to 500 records. Prompts reject input above 120,000 characters. That bound is not a
token estimate. Clearer next-action status is a useful future improvement.
Long-running scale, network shares and unattended orchestration were not tested.
The host must await in-flight API steps before advancing phases or submitting
replacement work for the same participant under another key. A reservation protects
its key; it does not lock the discussion throughout model inference. If local
storage is unavailable after a response returns, unsaved output may be lost.

Native token usage and costs are unknown. No comparison against single-agent or
independent-answer baselines was run. A complete discussion, valid JSON or a
majority vote does not establish that an answer is correct.
