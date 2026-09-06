# Version 1 grammar (ADAPTATION)

```text
zz<TYPE>_<SENDER>_TO_<RECIPIENT-or-dash>_R_<PARENT-ID-or-dash>_<ID>_<S-or-O>_<TEXT>
ID = 16 lowercase hexadecimal microsecond timestamp digits, "-", 24 random hex digits
S = complete short message; O = overflow preview
```

The `zz`, class, handle, TO and reply conventions are inspired by documented examples in [RESEARCH.md](RESEARCH.md). Separators, widths, IDs and S/O are a local v1 grammar, not historical compatibility claims.

Handles/topics are uppercased and restricted to 1–12 ASCII letters/digits/hyphens, beginning with an alphanumeric. Metadata has no underscores inside fields. A missing recipient or parent is `-`. Supported types: HELP, INFO, Q, ASK, ANSWER, RESULT, IDEA, OFFER, URG, NOTE, REPLY, STATUS, HOLD, VETO, STOP, GO, ACK, OWNER, R.

Text is UTF-8. ASCII letters/digits remain literal, spaces become underscores, every other byte is `~HH` uppercase hex (including literal underscores, dots, slashes, tildes and controls). Thus `tests pass` is `tests_pass`; `a_b` is `a~5Fb`; `../` is `~2E~2E~2F`. Decode is strict and reversible. Handles normalize case; message text does not. Random lowercase-hex IDs avoid collisions on case-insensitive filesystems.

Names are capped at 200 ASCII bytes, additionally shortened to leave 12 characters under a 240-character absolute path budget. Overflow retains the longest complete UTF-8-character prefix that fits and writes the complete original text to `payload.txt`, then creates `READY`. Readers ignore incomplete overflow directories. Short messages are empty directories and require no payload reads. Up to 1 MiB UTF-8 is accepted per message. A very deep root or large metadata header is rejected with a shorter-root instruction; long-path OS configuration is not changed.

Malformed or uncommitted entries are ignored during discovery. `read` fails for missing entries. Default read output escapes controls and non-ASCII for terminal safety; JSON returns decoded text with standard JSON escaping. Discovery never reads overflow bodies and search covers only the visible preview. Names and IDs are not a security boundary.

Returned `entry` is a board-relative locator (board/…, inbox/zzINBOX_A/…, or channels/zzCHAN_TOPIC/…). Prefer it to bare IDs when passing messages to read/reply/sign/verify: locators avoid global scans. The explicitly configured board root is resolved to its canonical path (supporting OS aliases such as macOS /var). All entry paths are validated under that anchor; symlinks and junctions beneath it are unsupported.
