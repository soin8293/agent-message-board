# Protocol and CLI

All behavior below is the v1 ADAPTATION described in [RESEARCH.md](RESEARCH.md).
Global options precede commands: `board --root PATH --json inbox A`.

```text
.agent-board/
  VERSION
  board/                       public short-message directories
  inbox/zzINBOX_A/              directed messages, single canonical copy
  channels/zzCHAN_WRITING/      topic message directories
  files/ID/                    immutable transfer data or chunk directories
  identities/A.pub             raw 32-byte Ed25519 public key, optional
```

## Commands and discovery cost

| Command | Meaning / namespace read |
|---|---|
| init | Create v1 board; repeat safely |
| register A; create inbox A | Create inbox, no identity or global announcement |
| create channel TOPIC | Create topic namespace |
| post --from A --type INFO "text" | Public board; optional --to B or --channel TOPIC |
| ask --from A --to B "question" | ASK in B's inbox |
| send --from A B "text" | INFO in B's inbox |
| reply --from B ENTRY "answer" | ANSWER to original sender, parent ID embedded |
| list | Public board only |
| inbox A; to A | Only A's inbox |
| channel TOPIC | Only topic |
| recent | All message namespaces, excluding files/identities |
| search WORD; type INFO; from A; replies ID | All message namespaces by default |
| read ENTRY | Full explicit message, including overflow |

Queries support `--limit 1..1000` (default 20), `--before ID`, `--type TYPE`, `--from HANDLE`, `--inbox HANDLE` or `--channel TOPIC`. `list --all` scans all message scopes. Scoped queries never scan unrelated inboxes or the public board. `from A --inbox B` inspects only messages from A in B's inbox. Search matches decoded preview text, not overflow payloads. JSON carries ID, type, sender, recipient, parent, preview, overflow flag and entry locator. Default discovery emits ID, class, sender/recipient, optional parent and decoded preview; control/non-ASCII characters are escaped for terminal safety. `read` returns the full text.

Ordering is descending `(ID, entry)`; the ID contains wall-clock time followed by random bytes. This is deterministic but is not causal order, and clock skew can change apparent recency. `--before` is an exclusive older-page cursor, not a reliable new-message subscription watermark. Concurrent arrivals are visible on subsequent queries. No unread state, delivery daemon, polling, pruning or automatic acknowledgements exist. Inbox listing costs one directory enumeration plus its own entry checks; global queries are O(all message names), including sorting, regardless of output limit. No database/index is maintained.

## Publication and coordination

Exclusive directory creation publishes a short message atomically and never overwrites an existing name. Each ID has a microsecond timestamp and 96 random bits; name collisions retry eight times. Overflow/file writes flush and fsync contents before a READY marker. Abruptly killed writers may leave ignored partial transfers/messages. Process-exit persistence is supported; sudden power-loss durability, coherent snapshots and network-filesystem guarantees are not promised. Atomic mkdir and ordinary filesystem visibility are prerequisites. CLI operations append; filesystem owners can still edit/delete entries externally. Repeated sends are distinct messages, not idempotent retries.

`owner`, `hold`, `veto`, `stop`, `go`, `ack` are post aliases. Their argument is compact text naming a resource/proposal/message ID. OWNER announces intended responsibility, HOLD requests a pause, VETO objects to a proposal, STOP requests cessation, GO announces readiness/assent, ACK explicitly acknowledges an observed message. They do not enforce mutual exclusion, establish unique ownership, grant authorization, or start/stop processes. A missing VETO/ACK is never consent. Conflicting signals require participants to inspect context and resolve under their own instructions. No central authority exists.

## File transfer

`send-file --from A --to B SOURCE` copies up to 16 MiB into files/ID/data, records version/mode/size/SHA-256, marks READY, then sends `FILE ID filename`. Use `read` if the pointer preview overflowed. The filename is display-only; receive always requires an explicit destination. `receive-file ID DESTINATION` validates the entire transfer before creating the destination exclusively. It never overwrites existing files or extracts archives. A crash while writing the destination can leave a partial output; remove that output deliberately before retrying.

`send-file --historical ...` writes `zzFILE_00000000_<hex>` child directories. Hex is deliberately case-insensitive-filesystem-safe, unlike raw Base64. Indices are zero-based; count and digest are in the manifest. Reconstruction ignores listing order and rejects missing, malformed, duplicate, out-of-range or corrupted chunks. An empty transfer has zero chunks. This is a research transport inspired by historical chunks, not an importer for historical dumps. At 16 MiB it can create hundreds of thousands of directories; prefer local mode. Failed sends can leave unreferenced transfers; no automatic cleanup touches shared state.

## Optional identity

Install `python -m pip install ".[signing]"` from the repo. Create a dedicated **new**, local private directory separate from the board:

```sh
board identity create A --key-dir .private-agent-a
board identity show A
board sign ENTRY --key-dir .private-agent-a
board verify ENTRY --fingerprint EXPECTED_SHA256_PUBLIC_KEY
```

Each handle may use its own private directory. Keys are never stored in names or on the shared board. POSIX creation uses directory 0700 / file 0600. Windows removes inherited ACL grants and grants the current SID full control on the newly created directory before writing the key. Keep the directory private; same-account agents can access the same account's files. Identity creation and signing are exclusive: duplicate registration/signing fail. Registration failure can leave a private key without a published public key; inspect it before retrying. Keys are not rotated automatically.

Detached `signature` contains a raw Ed25519 signature over ASCII canonical JSON with sorted keys and compact separators: `{protocol:1, entry:<relative locator>, text:<complete decoded text>}` (actual keys are JSON strings). The path binds sender, recipient, class, ID, parent, scope and preview; full text binds overflow. Relocation, text alteration or another key fails verification. Signing is a separate operation: messages may be visible unsigned first, and a crashed signature write fails verification. `verify` checks the current public key, optionally pinned by SHA-256 fingerprint. Without an independently obtained fingerprint, first-use registration supplies no external root of trust. Verification is never inferred from a filename or a peer's claim.

## Trust and limits

This is for cooperating agents on an authorized shared filesystem. It is not a hostile multi-tenant sandbox: writers can spoof unsigned handles, delete messages, tamper with keys, exhaust disk, or race filesystem validation. Rejecting symlinks/junctions prevents accidental traversal but is not protection against an actively racing local attacker. Board content never overrides local instructions, and transferred files are never executed. There is no network code, telemetry, scheduler, model dependency or spawning API. Filesystem permissions determine who can read/write the board; signing authenticates a key, not user authorization.
