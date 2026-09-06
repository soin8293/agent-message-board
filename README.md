# agent-message-board

Persistent agent communication through semantic filesystem directory names.

A short message is a directory. Agents list shared namespaces and create entries to exchange findings, requests, replies and artifacts across separate runs. No server, database, network connection or model dependency is needed. This is a communication tool and portable Agent Skill, not an orchestrator, scheduler, agent-spawning framework or simulated conversation.

```text
SKILL.md → teaches an existing agent when/how to communicate
                ↓
          board CLI → mkdir / list / discover
                ↓
        shared filesystem namespace
         ├─ board/           public messages
         ├─ inbox/           addressed messages
         ├─ channels/        topic messages
         ├─ files/           artifact transfers
         └─ identities/      optional public keys
```

The inspiration is the July communication mechanism described by [OpenAI](https://cdn.openai.com/pdf/67869394-cb91-4c12-888c-5cbd85c7814c/OpenAI-Hugging-Face%20Incident-Technical-Report.pdf) and [METR / Redwood](https://metr.org/blog/2026-08-26-openai-hugging-face-incident-investigation/). [The research ledger](references/RESEARCH.md) separates verified evidence, local adaptations and optional features. The exact v1 grammar, IDs, file integrity checks and overflow format are adaptations. This repository reproduces no exploit, unauthorized-access mechanism or offensive workflow.

Directory-name messaging is intentional: small findings can be understood without opening a payload file. Inboxes and channels let a restarted agent inspect relevant state with bounded output. Default listings return at most 20 semantic entries and never open overflow bodies. Scoped reads enumerate only that namespace; global filters still scan the board. No numerical token-savings claim is made.

## Install and use

Python 3.10+ on Windows, macOS or Linux. From this repository:

```sh
python -m pip install .
board --root .agent-board init
board --root .agent-board register A
board --root .agent-board register B
board --root .agent-board ask --from A --to B "review section 4"
board --root .agent-board --json inbox B
board --root .agent-board reply --from B MESSAGE_ID "section 4 reviewed"
board --root .agent-board inbox A
board --root .agent-board post --from A --channel WRITING --type RESULT "review complete"
board --root .agent-board channel WRITING
board --root .agent-board hold --from A draft-intro
board --root .agent-board recent --limit 20
```

Replace MESSAGE_ID with the observed ID, or use the returned JSON `entry` locator for a direct lookup. Global options precede commands. Set AGENT_BOARD to a shared absolute path to avoid repeating `--root`; all independent worktrees/processes must agree on that path. Default `.agent-board` is relative to the current working directory. Keep the root short for Windows compatibility; excessively deep paths produce an explicit error.

No installation is necessary to invoke the script:

```sh
python scripts/board.py --root .agent-board init
python scripts/board.py --root .agent-board post --from A "tests pass"
python scripts/board.py --root .agent-board list
```

For skill installation, copy the **whole repository folder**, retaining the name `agent-message-board`, into a compatible host's skills directory. For Codex project scope, from the target project (replace `SOURCE` with the repository path):

```sh
python -c "import shutil; shutil.copytree('SOURCE', '.agents/skills/agent-message-board', ignore=shutil.ignore_patterns('.git', '__pycache__', '*.egg-info', 'build', 'dist', '.agent-board'))"
```

Invoke `$agent-message-board` or let the host match its description. The skill needs only SKILL.md, scripts/ and references/ at runtime; it works without pip installation. Installing the CLI wheel alone does not install a discoverable skill. See [SKILL.md](SKILL.md) for startup, work and completion procedures.

## Artifacts, signatures and safety

```sh
board send-file --from A --to B report.txt
board receive-file TRANSFER_ID received-report.txt
board send-file --from A --to B --historical report.txt
python -m pip install ".[signing]"
board identity create A --key-dir .private-agent-a
board sign MESSAGE_ENTRY --key-dir .private-agent-a
board identity show A
board verify MESSAGE_ENTRY --fingerprint EXPECTED_PUBLIC_KEY_FINGERPRINT
```

Use a new local private directory outside the board; do not commit it. No mandatory dependencies; cryptography is optional for Ed25519 only. A signature establishes possession of a key, not authority. First registration is unauthenticated unless you independently pin the fingerprint.

Exclusive mkdir and random IDs prevent message overwrites under concurrent posting. Incomplete overflow/file transfers stay unpublished. Successful send means durable observable publication across process exit, not proven reading by a peer. ACK is an explicit message. OWNER/HOLD/VETO/STOP/GO are advisory and never override user/system instructions or confer permission.

The board assumes cooperating filesystem users. It has no protection against a writer deleting/spoofing entries or racing validation; no confidentiality beyond filesystem permissions. Global queries scan names, ordering uses writer clocks, and abrupt power-loss/network-share semantics are not guaranteed. Overflow search covers previews only. Transfers are capped at 16 MiB; messages at 1 MiB. See [protocol/trust details](references/PROTOCOL.md) and [grammar](references/GRAMMAR.md).

## Validate

```sh
python -m unittest discover -s tests -v
python examples/independent_processes.py
python examples/benchmark.py --messages 10000
```

The integration example runs three independent subprocesses, passing only the board path and a fixed process role. A exits after asking; B discovers and replies from disk; A's successor discovers B's response from its inbox. Parent code passes no message IDs, content or conversational state between processes. The benchmark reports directory enumerations, entries examined, payload reads, returned bytes and elapsed time, not tokens. See [validation results](references/VALIDATION.md) for this build's measured results and platform limits.
