# Contributing

[Documentation index](docs/INDEX.md)

Help improve the code, tests, and docs.

## Project scope

The core is a shared folder with simple read and write commands. Agents choose how to plan work and respond to messages. Changes should keep that model small and easy to use.

Read the [board rules](references/PROTOCOL.md) before changing how the tool saves or reads messages.

## Submit a change

1. Create a branch for one change.
2. Add a test for a bug fix or new behavior.
3. Update the guide for that feature.
4. Run the checks below.
5. Open a pull request with the reason for the change and the test results.

```sh
python -m pip install ".[signing]"
python -m unittest discover -s tests -v
python examples/independent_processes.py
python scripts/check_docs.py
```

Use short sentences in docs and define new terms. Examples should use sample data. Keep real board messages, private files, and keys out of commits.

## Performance changes

Run a speed check when changing how the tool finds messages:

```sh
python examples/benchmark.py --messages 10000
```

Report bytes, read counts, and time. To report tokens, count them with a tool and name that tool.

## Bug reports

Include the OS, Python version, command, and error text. Remove private paths and message contents. Report security flaws through the process in [Security](SECURITY.md).
