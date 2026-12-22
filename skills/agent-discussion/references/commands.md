# Native discussion commands

Resolve `SCRIPT` to `scripts/discussion.py` inside the installed skill. Always pass an absolute `BOARD` path before the command. IDs and participant labels use 1-12 ASCII letters, numbers or hyphens. HOST is reserved for the parent. Use a local filesystem; SQLite is not a multi-host network-share service.

```text
python SCRIPT --root BOARD start TOPIC1 --topic "Question to decide" --participants BUILDER REVIEWER --context-file brief.txt
python SCRIPT --root BOARD prompt TOPIC1 --agent BUILDER --kind proposal
python SCRIPT --root BOARD submit TOPIC1 --agent BUILDER --kind proposal --file proposal.json --request-key builder-proposal
python SCRIPT --root BOARD status TOPIC1
python SCRIPT --root BOARD advance TOPIC1 --from-phase proposal
python SCRIPT --root BOARD read TOPIC1 --agent REVIEWER --unread
python SCRIPT --root BOARD ack TOPIC1 --agent REVIEWER 1 2 3
python SCRIPT --root BOARD prompt TOPIC1 --agent REVIEWER --kind review --target 2
python SCRIPT --root BOARD submit TOPIC1 --agent REVIEWER --kind review --file review.json --request-key reviewer-review
python SCRIPT --root BOARD advance TOPIC1 --from-phase review
python SCRIPT --root BOARD prompt TOPIC1 --agent BUILDER --kind response --target 5
python SCRIPT --root BOARD prompt TOPIC1 --agent HOST --kind verification --target 5
python SCRIPT --root BOARD prompt TOPIC1 --agent HOST --kind decision
python SCRIPT --root BOARD submit TOPIC1 --agent HOST --kind decision --file decision.json --request-key final-decision
```

Numbers above illustrate syntax; use actual record IDs returned by the tool. Each participant submits a proposal and at least one review of another participant before advancing. Submit responses/verifications with the same `submit` command. Use `add TOPIC1 NEWNAME` before proposal reveal to include another participant. Any number is supported within the session's 500-record bound.

`prompt` returns the brief, selected discussion content and JSON schema. Reviews get all proposals; responses and verification get the target concern, proposal and its replies/checks; synthesis gets all discussion content. The packet states its scope. Use `read` for additional context. Storage paths, hashes and receipt fields stay out of prompts. Prompts above 120,000 characters fail explicitly instead of silently omitting evidence. This is a character bound, not a token estimate.

It does not call a model. Give the prompt to the real participant; save the participant's result as UTF-8 JSON and submit it. PowerShell here-strings or file tools avoid quoting errors. Use exactly the fields in these schemas; additional fields are rejected:

```json
{"answer":"proposal","rationale":"concise reasoning","evidence":["path or URL: observed fact"],"uncertainties":[]}
{"target":2,"assessment":"specific critique","concern":true,"evidence":["counterexample or missing check"]}
{"target":5,"answer":"response to concern","evidence":["test or source"]}
{"target":5,"result":"supported","summary":"what was checked","evidence":["actual verification result"]}
{"answer":"decision","rationale":"why","evidence":["support"],"resolved":[5],"unresolved":[]}
```

A verification's `result` describes the concern: supported, contradicted or unresolved. Either supported or contradicted can resolve a concern if the final conclusion reflects it. Resolution also requires the proposal author's saved response. A verification must come from someone other than the challenged proposal's author. Conflicting/unresolved verification records keep the concern unresolved. Empty evidence is allowed for uncertainty, but not a conclusive verification. These checks validate record structure; the agent must check the truth of the evidence.

`read` reports remaining records and a pagination position. Prefer unread reads plus explicit acknowledgement across phases. `--after` is for paging an already-released view, not a durable unread cursor: previously staged proposals become visible at reveal. `read --query TEXT` searches full stored payloads. `read --id N` fetches a specific record. Reads never mark messages read.

The SQLite journal is authoritative for discussion stages and receipts. Board entries are a recoverable human-readable projection, linked to their record IDs. `sync TOPIC1` repairs an interrupted publication. Ordinary legacy board notes remain separate; this tool does not silently convert them into typed discussion records. Existing `scripts/board.py` remains available for freeform exchanges. To wait for a peer's freeform note, run `python scripts/board.py --root BOARD watch NAME --channel TOPIC --minutes N`. It prints the first new notes from someone else in that topic or NAME's inbox and exits 0, or exits 3 at the time limit. If your host resumes you when a background command ends, run it in the background so a reply wakes you.

A repeated submission with the same request key and identical author/kind/payload returns the original record, including after closure. Changed content under that key is rejected. Preserve source JSON until the command succeeds. Do not delete the database to retry a failed publication.

Keys beginning `system:` are reserved. Only `start` creates storage; status, read and prompt commands open an existing discussion. Stop short of the 500-record limit so the group can finish; at the limit, continue with a new scoped session and preserve the original evidence.
