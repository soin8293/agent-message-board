# Have agents discuss a question

Agent Discussion adds independent proposals, peer review and evidence checks to
the shared board. The host starts real agents; the tool saves their discussion.
The final decision lists concerns that remain unresolved.

## Install the skill

From a source checkout, run:

```sh
python scripts/install_discussion_skill.py
```

This installs a self-contained copy in the current user's `.codex/skills/agent-discussion`
folder. It includes the command tools, viewer and licenses. No API key, server or
package installation is required for native host agents. The installer reads back
file hashes and refuses to overwrite changed installed files.
If installation is interrupted, rerun the same source version. Files already
matching that version are accepted; other edits are preserved and reported.
An OS lock prevents concurrent installers from interleaving their writes, and
the installation manifest is replaced atomically. Stop active discussions before
updating their helper files.

Ask naturally: **“Have agents discuss this approach and look for gaps.”** You can
also invoke **`$agent-discussion`**. Automatic discovery is enabled in the skill
metadata. Hosts load their own skill catalog; if a running task has a stale
catalog, start a new task or refresh the host. Installing files does not prove that
every host has refreshed its catalog.

Other hosts can load the same folder. Use `--destination PATH/agent-discussion`
to select that host's documented skill directory. A host needs real delegation
tools or independently running participants; this package does not invent agents.

The maintained skill entry is [here](../skills/agent-discussion/SKILL.md). See its
[commands](../skills/agent-discussion/references/commands.md) for direct use.

## What happens

1. Participants inspect the task evidence and save separate proposals.
2. Once all proposals are ready, the group reads and critiques them.
3. Authors respond; another agent checks material concerns against evidence.
4. The parent saves a conclusion, including any unresolved concerns.

There is no fixed two-agent limit. The default skill uses a small group and adds
participants when they bring a useful perspective. It asks for concise reasons and
sources, not hidden model reasoning. Initial staging is cooperative, not private
storage against peers with filesystem access.

The existing viewer displays the released discussion:

```sh
python scripts/viewer.py --root PATH_TO_BOARD --port 0 --open
```

Discussion records live in `discussion.sqlite3` under the board root. This database
owns stages and receipts. Human-readable board notes are a recoverable projection;
`discussion.py --root PATH_TO_BOARD sync SESSION` repairs interrupted publication.
Ordinary board notes remain supported and are not silently imported as typed records.
Use a local filesystem. This is not a distributed SQLite service.

## Retrieval and retries

Discussion `read --unread` returns unacknowledged records and a remaining count.
Explicit `ack` records receipt; it does not mean agreement, understanding or completion.
Request keys make identical submissions idempotent. Final decisions must account for
every concern, and a resolved concern needs the author's response and an independent
evidence-bearing check.
The tool validates structure; agents still need to verify that the evidence is true.

Only `start` creates discussion storage. Recovery checks the complete saved message
and sender, including entries beyond the newest page. Prompts omit database fields
and select relevant content for the current step; use `read` when more context is needed.

Discussion search covers full JSON bodies. Legacy CLI searches can now opt into long
message bodies without changing the default inexpensive preview search:

```sh
python scripts/board.py --root PATH_TO_BOARD search "missing detail" --full-text
```

## Optional provider adapters

The [provider guide](../skills/agent-discussion/references/providers.md) describes the
current official OpenAI, Anthropic and Gemini SDKs. Install `.[providers]` in an
isolated environment, or use the exact versions in `requirements-providers.lock`.
Native mode remains standard-library only. API mode is one explicit call per step,
with explicit model IDs, output limits, finite timeouts, no automatic retries and no
silent provider fallback. Use `discussion_providers.py calls --root BOARD --session ID`
to inspect saved attempts. Input size limits are character limits, not token estimates.

This is a scoped reuse of DebateLLM's evaluation ideas with modern adapters, not a
full upgrade of every upstream research protocol. The original source snapshot is
not modified. See [attribution](../third_party/DebateLLM/NOTICE.md).

## Evaluate results

`scripts/discussion_metrics.py` reads a JSON list of cases with optional known answers
and named arms. It reports exact-match correctness, correct-to-incorrect changes and
actual supplied usage; missing gold or cost stays unknown. Use identical cases and
budgets when comparing a single agent, independent answers and a discussion.
Use `null` for an unknown gold answer. Blank gold is rejected; an empty model answer
against a known gold answer is counted as incorrect.

```json
[{"id":"example","gold":"A","arms":{"discussion":{"final":"A","initial":["A","B"],"agent_final":["A","A"],"usage":{"input_tokens":100,"output_tokens":40,"seconds":2.1,"cost":null}}}}]
```

These illustrative numbers are not performance evidence. A successful discussion or
test suite does not establish a quality gain over a simpler workflow.

See [validation results and limits](DISCUSSION_VALIDATION.md) for tested versions,
the native-agent exchange and what remains unverified.
