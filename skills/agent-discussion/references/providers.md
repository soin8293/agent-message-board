# Optional model API participants

Default discussions use the host's real agents and need no SDKs or keys. Use this route when the user chooses API-backed participants and the provider/model/budget are established. It does not silently change a native discussion into paid API work.

The maintained extras are `openai>=3.19,<4`, `anthropic>=1.8,<2`, and `google-genai>=2.25,<3`. Exact tested versions are in the source validation report/lock. Install in an isolated environment, not global Python:

```text
uv venv .venv
uv pip install --python .venv/Scripts/python.exe --require-hashes -r SKILL/requirements-providers.lock
.venv/Scripts/python.exe SKILL/scripts/discussion_providers.py doctor
```

On POSIX, use `.venv/bin/python`. Run helpers with that environment's Python. Package installation from the maintained board source also supports `pip install '.[providers]'`.

| Provider | Current interface | Credential environment variable |
|---|---|---|
| OpenAI | Official SDK, Responses API; `store=False` | `OPENAI_API_KEY` |
| Anthropic | Official SDK, Messages API | `ANTHROPIC_API_KEY` |
| Gemini | Official `google-genai` SDK, generate_content | `GEMINI_API_KEY` |

These replace DebateLLM's legacy `openai.ChatCompletion` and PaLM/Vertex text APIs. No torch, TensorFlow, NumPy, Neptune, cloud storage or GPU dependency is required. Local-model/Hugging Face inference is not included in this lightweight adapter; use the host or a separately scoped runtime when needed.

Set credentials through the user's local secret/environment workflow. Do not print or save them in payloads, logs or project files. `doctor` reports presence and SDK versions only, and does not prove live access. Model IDs are explicit: preserve user choices and check current provider documentation if a model is unspecified.

```text
python SKILL/scripts/discussion_providers.py step --root BOARD --session TOPIC1 --agent BUILDER --kind proposal --request-key api-builder-proposal --provider openai --model CHOSEN_MODEL --max-output-tokens 1200
```

Use `--target RECORD_ID` for review/response/verification. HOST can request a decision after checks are recorded. `step` makes one model call and submits its validated JSON to the same discussion; the host coordinates phases. It does not enable tools or browsing for that API participant, so supply the needed evidence in the brief. Verify claims with the host's tools before marking them resolved.

Wait for every in-flight API step to finish before advancing the phase, closing the discussion or submitting replacement work for the same participant under another key. A reserved key is protected, but a model call does not lock the session while it runs. If the host changes the discussion meanwhile, the stored response may no longer be eligible to submit. Inspect it before choosing the next step; this adapter is not an unattended scheduler.

Plan the aggregate call/output budget before starting. Per-call output is capped, timeout defaults to 45 seconds, and SDK automatic retries are disabled. There is no automatic fallback, repair call or model escalation. A failed or interrupted attempt is retained; repeating its key does not make another network call. Inspect the attempt before intentionally retrying with a new key. A received result can finish saving without another call. Native usage fields and duration are recorded; prices/cost remain unknown rather than using obsolete price tables. Input character bounds are not token estimates.

Incomplete, blocked or invalid JSON output is not accepted as a decision. Provider key/model availability needs a live check in the user's chosen account; offline transport tests validate request/response compatibility only.

Local setup errors fail before reserving a key. Once a call starts, a pending attempt is conservative: it may have reached the provider. If the provider returns but the local result cannot be saved, the tool says so and leaves the key pending; unsaved output may be lost. That is a storage failure, not evidence that inference failed. Repeating the key never makes another call. Only durably received results can be replayed and submitted without another call.

Official references, checked 2026-09-23:

- [OpenAI Python SDK](https://developers.openai.com/api/docs/libraries)
- [Anthropic Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
- [Gemini text generation](https://ai.google.dev/gemini-api/docs/text-generation)
- [Gemini SDK migration](https://ai.google.dev/gemini-api/docs/libraries)
