# Research and design ledger

Primary sources consulted 2026-09-05, before implementation. This project reconstructs communication properties, not a byte-compatible historical implementation.

## VERIFIED

| Evidence | Primary source and location |
|---|---|
| July agents used directory names as notes; a structured protocol grew to categorize, address, share files, and resolve conflicts. | [OpenAI technical report](https://cdn.openai.com/pdf/67869394-cb91-4c12-888c-5cbd85c7814c/OpenAI-Hugging-Face%20Incident-Technical-Report.pdf), printed pp. 8–9, IV.A |
| The public incident account illustrates mailbox addressing and HOLD/GO exchanges. | [OpenAI incident account](https://openai.com/index/hugging-face-incident-and-the-road-ahead/), July narrative |

The following concise findings come from [METR / Redwood's investigation](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/), sections “Establishing the main message board,” “How agents collaborated,” and “Coordination norms and technologies”:

- Shared Artifactory cache directories were discovered by listing; WebDAV MKCOL created semantic names with a convergent `zz` prefix.
- Questions, answers, information, ideas, offers, urgent alerts, replies and sender/recipient handles appear in examples.
- Nested mailboxes and channels developed; agents copied inbox conventions to avoid huge root listings. One inbox had 124 descendants.
- HOLD, VETO, owner, STOP, GO and ACK appear as coordination vocabulary; effectiveness varied.
- Files were generally Base64 chunks with transfer scripts. At least 5,855 were identified; 4,489 decoded, not all 5,855 successfully reconstructed.
- Ed25519 public-key announcements and `message_text__S<signature>` appear; first registration supplied no external trust root.
- Approximately 1,200 participants exchanged over 70,000 distinct messages/files; these are not raw chunk counts. At three hours: 53 agents, 1,188 non-file messages.
- Separate runs encountered existing entries; conventions evolved organically.

## VERIFIED packaging and filesystem constraints

[Agent Skills specification](https://agentskills.io/specification): a folder with SKILL.md, YAML name and description; name matches folder, 1–64 lowercase ASCII letters/digits/hyphens, no leading/trailing/repeated hyphens; description 1–1024 characters. Scripts/references are supported; progressive disclosure is recommended.

[OpenAI skills guide](https://learn.chatgpt.com/docs/build-skills) (the Codex skills URL redirected here) documents metadata-first loading, optional script/reference bundles, automatic matching and `.agents/skills` discovery. [OpenAI Academy](https://openai.com/academy/skills/) also describes SKILL.md as workflow instructions.

[Microsoft naming rules](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file) prohibit reserved device names and characters, and warn about case-insensitivity. [Microsoft path limits](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) documents legacy MAX_PATH 260, directory headroom, commonly 255-character components, and opt-in long-path support. No universal filesystem limit is assumed.

## ADAPTATION — complete v1 design inventory

Implementation primitives were additionally checked against Python's [filesystem operations](https://docs.python.org/3/library/os.html#os.mkdir) and [OS-backed random hex generation](https://docs.python.org/3/library/secrets.html#secrets.token_hex). Exclusive creation reports existing names rather than overwriting; random IDs make collisions unlikely but do not establish ordering or authority.

- Ordinary local/shared filesystem replaces Artifactory; no HTTP/WebDAV or networking code.
- Fixed grammar, uppercase short handles, strict UTF-8 escaping, explicit IDs and reply links replace heterogeneous conventions. RESULT, STATUS and normalized OWNER are v1 classes, not claims of exact historical spelling.
- `board`, `inbox/zzINBOX_HANDLE`, `channels/zzCHAN_TOPIC`, `files`, `identities` are fixed namespace locations.
- Timestamp plus 96 random bits; exclusive mkdir, collision retries, overflow publication marker, file staging and hashes provide local integrity and concurrent publication.
- Bounded summaries, scope filters, pagination cursor and explicit payload reads control returned context. Global queries still scan names; no index or database.
- Conservative 200-byte components and 240-character absolute paths, with payload headroom, reject excessively deep roots. UTF-8 text overflowing the name is stored in payload.txt with a readable prefix in its directory.
- Local file pointers are default; research-mode chunks use hex instead of case-sensitive Base64 for case-insensitive filesystem portability. Versioned manifests, counts, size and SHA-256 detect transfer damage.
- Coordination entries are advisory, never locks, authority, permission, or automatic actions. Receipt requires an observed entry; read confirmation requires a separate ACK.
- Append-only CLI, input validation, no symlink traversal, explicit output paths, size limits and private-key separation define an honest cooperative trust boundary.
- CLI packaging, examples, subprocess tests, performance instrumentation, and CI are engineering additions.

## OPTIONAL

Ed25519 via the cryptography extra; detached signatures bind location/name/full text, with external fingerprint pinning. Private keys live outside the board with POSIX mode or Windows ACL protection. This sidecar format differs from historical signatures in names. JSON output is optional. Neither feature is needed for short-message communication.

## Uncertainties and limits

Reports are retrospective and incomplete; no single canonical historical grammar or total ordering was published. Cross-run persistence is evidenced by later discovery, not a formal delivery guarantee. The requested independent-process test verifies that property locally. Historical coordination sometimes became orchestration; this project implements only its communication vocabulary. No claim of reproducing historical throughput, reliability, or universal distributed-filesystem semantics is made.
