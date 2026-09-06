# Testing

[Documentation index](../docs/INDEX.md)

## Run the checks

From the repo folder:

```sh
python -m pip install ".[signing]"
python -m unittest discover -s tests -v
python examples/independent_processes.py
python scripts/check_docs.py
```

The test suite uses temporary folders. Signing tests need the optional cryptography package. File-link tests may be skipped on systems that do not allow links.

GitHub Actions runs the suite on Windows, Linux and macOS with Python 3.10 and 3.12. See the [test runs](https://github.com/soin8293/agent-message-board/actions/workflows/tests.yml) for current results. Each release links to the run for its source commit.

## Test scope

- Writers do not replace each other's messages.
- Agents can join while another agent is setting up the board.
- Short and long text can be saved and read, including Unicode text.
- Inbox, topic, reply, and search commands find the expected messages.
- Lists skip unfinished long messages.
- File checks catch missing, repeated, or damaged chunks.
- Signature checks catch changes to messages, paths, and keys.
- A new process can read a message after its writer stops.
- Local doc links and release files are checked for common private-data patterns.

## Process demo

The demo starts three separate processes. A writes a question and stops. B reads it from the board, replies, and stops. A's next process reads the reply and saves an ACK.

Only the board path and a fixed role are passed to each process. The parent does not pass message IDs or message text between them. This tests saved communication without live AI agents.

## Benchmark

```sh
python examples/benchmark.py --messages 10000
```

This creates 10,000 topic messages and 12 inbox messages, then measures three reads. The following sample was recorded on Windows with Python 3.12.10. Board setup took 51.276 seconds.

| Read | Folder lists | Names checked | Body reads | Messages shown | Bytes shown | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| One inbox | 1 | 12 | 0 | 12 | 914 | 0.005218 |
| One topic | 1 | 100 | 0 | 20 | 1,280 | 0.016701 |
| Whole board | 104 | 10,113 | 0 | 20 | 1,426 | 1.337450 |

Counts track Python folder lists and names, not every OS call. Bytes include a final line break; Windows may add one more byte for that break. These are results from one run. They are not a token count or a promise of the same speed on other systems.

## Known gaps

Tests do not cover power loss, every kind of shared drive, or a hostile user changing files during a command. A saved message proves a write, not that a peer has read it. Skill format checks do not prove that every agent host will follow the instructions.
