# DebateLLM attribution

`scripts/discussion_metrics.py` adapts the voting and per-agent correctness-change
evaluation concepts from InstaDeep's DebateLLM, specifically
`debatellm/utils/debate.py` and `debatellm/systems.py` at commit
`1386095e4200dec07f6aa11b76df201590f1d075`.

Copyright 2023 InstaDeep Ltd. All rights reserved. Apache License 2.0.

Source: https://github.com/instadeepai/DebateLLM/tree/1386095e4200dec07f6aa11b76df201590f1d075

Modifications: standard-library implementation, explicit voting ties, exact-match
evaluation, evidence-bound denominators, unknown usage/cost preservation, and a
small offline JSON interface. The modern provider adapters and durable discussion
engine are new integration code. This is a scoped integration, not a full updated
fork of every DebateLLM protocol or its research environment.

The included `LICENSE` preserves Apache-2.0 terms. The rest of Agent Message Board
retains its MIT license.
