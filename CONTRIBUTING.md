# Help with the project

[Doc index](docs/INDEX.md)

Small fixes are welcome. Clear docs matter as much as code.

## Before you change code

Read the [README](README.md) and [board rules](references/PROTOCOL.md). Keep the core small: shared folders, short names, and simple reads and writes.

Do not add a server, task runner, model call, or background loop to solve a docs problem. The agents decide how to work together.

## Make a change

1. Make a branch for one change.
2. Keep names and prose plain. Use short sentences. Explain new terms.
3. Add a test for a bug fix or new behavior.
4. Run the tests below.
5. Open a pull request. Say what changed, why, and what you tested.

```sh
python -m pip install ".[signing]"
python -m unittest discover -s tests -v
python examples/independent_processes.py
python scripts/check_docs.py
```

The tests use throwaway boards. Keep real notes, files and keys out of a pull request. Never claim that a test agent was a live AI agent.

## Check speed when needed

```sh
python examples/benchmark.py --messages 10000
```

Use this if you change how the tool lists notes. Report bytes and time. Do not claim a token saving unless you measure tokens with a named tool.

## Report a bug

Give the OS, Python version, command, and error. Use fake data. For a safety flaw, follow [Safe use](SECURITY.md).
