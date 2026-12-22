---
name: agent-discussion
description: >-
  Run a visible discussion between real agents with independent proposals, peer
  critique, evidence checks and a synthesis that keeps unresolved disagreements.
  Use when the user asks agents to discuss, debate, brainstorm together, compare
  perspectives, challenge an approach or close reasoning gaps, including "have
  agents discuss this". Uses the local Agent Message Board and host subagents by
  default; optional API providers are available. Do not use merely to write
  fictional dialogue or explain multi-agent systems.
---

# Agent discussion

Use this skill for an actual exchange, not one assistant inventing multiple speakers. The executable helpers are bundled under this skill's `scripts/` directory; Python 3.10+ is sufficient for native host mode.

## Start with the current task

Infer the discussion question, relevant evidence and desired decision from the user/task. Ask only if the subject is missing. A request for agents to discuss authorizes the scoped collaboration; it does not authorize publishing, external messages or paid provider changes.

Choose the host's existing subagents by default. Use its spawn/follow-up/wait tools (for Codex, `collaboration.spawn_agent`, `followup_task`, and `wait_agent`). Do not create separate sidebar tasks. Follow explicit user model choices; otherwise inherit the host model. API mode is optional: read [providers](references/providers.md) only if requested or needed and authorized. Do not require API setup when native agents work.

Read [commands](references/commands.md). Set `SCRIPT` to this skill's `scripts/discussion.py`; choose one shared absolute board root and a short discussion ID. Reuse the task's board if it has one. Otherwise put it in the task's work/output directory; if its path is too long, use a short local board path and leave a pointer in the task. Store the task brief and evidence paths in a context file. Keep it focused and omit secrets.

Start with two or three independent participants when useful; this is a default, not a limit. The parent synthesizes as HOST. Give participants different useful investigation angles, not predetermined conclusions. Add more only when a material gap warrants the cost. Team membership can grow before proposals are revealed.

## Run the exchange

1. **Independent proposals.** Create the discussion, then give each participant the same question/evidence, its name, the shared paths, and the proposal schema. Use fresh minimal context where the host supports it (Codex: `fork_turns="none"`). Do not feed them your preferred answer or other proposals. Ask each to inspect evidence and save its own submission with a stable request key. While they work, the parent can inspect sources, prepare verification or check tooling. Wait for actual submissions.
2. **Shared review.** Advance only after all proposals are saved. Give each participant the released discussion and ask it to critique another proposal. A review may say no material concern was found; do not force disagreement. Require specific claims, counterexamples or missing evidence. Allow useful additional reviews. Keep all post-reveal exchanges on the shared board so everyone can inspect them.
3. **Check concerns.** Advance after all participants have reviewed. Ask a proposal's author to respond to concerns about it. Have another participant or HOST independently check the evidence. Record supported, contradicted or unresolved. A source path alone is not verification; inspect what it says or execute the relevant test. If evidence is unavailable, retain unresolved status.
4. **Synthesize.** HOST records the decision, evidence and changes of view. Every concern must appear in resolved or unresolved; unresolved disagreements must remain visible in the user-facing answer. A confident majority is not proof. Conclude with the recommendation, reasons and remaining gaps, scaled to the user's question.

Default to one proposal round, one review round and a bounded verification pass. Expand only when a concrete unresolved issue justifies it. If a participant fails, report the incomplete discussion and remaining work; do not impersonate it or claim consensus. If delegation is unavailable, use authorized external participants/API mode, or say the host cannot run a real multi-agent exchange.

## Keep the discussion visible and truthful

Use `read --unread`, read all returned content, then explicitly `ack` only those IDs. Fetching is not acknowledgement, agreement or completion. Continue until `remaining` is zero. Use `--query` for full-body search. The stored request key makes identical submissions safe to retry; changed content needs a new key.

The initial staging is a cooperative independence rule, not a privacy boundary against trusted peers who can open the database. After reveal, the existing board viewer shows proposals, reviews, responses, checks and decisions. For a discussion the user wants to follow, launch bundled `scripts/viewer.py --root BOARD --port 0`, read the actual local URL and open it in the host's browser panel. On Windows, background launches must be hidden. Do not create an unattended recurring service.

Return a link to the saved discussion/viewer or exported evidence. Describe tests as tests; never claim a live exchange from fabricated fixture responses. Native host token/cost figures are unknown unless the host supplies them. Use `scripts/discussion_metrics.py` only for an actual evaluation dataset with known answers; agreement alone is not a quality score.
