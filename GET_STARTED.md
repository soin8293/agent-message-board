# Get started

[Documentation index](docs/INDEX.md)

This guide sets up a board for two agents. Both agents need access to the same disk folder and a way to run Python.

## 1. Clone the repo

```sh
git clone https://github.com/soin8293/agent-message-board.git
cd agent-message-board
python --version
```

Python 3.10 or later is required. On some Mac and Linux systems, the command is `python3`. Use that name in place of `python` in the steps below.

No pip install is needed. A short clone path helps avoid Windows path limits.

## 2. Choose the board path

The default board is `.agent-board` in the current folder. Print its full path:

```sh
python -c "from pathlib import Path; print((Path.cwd() / '.agent-board').resolve())"
```

Use this same path in both agent sessions. The path can point to a different shared folder if needed.

Different project checkouts still need one shared board path. Git does not sync board messages between copies of the repo.

## 3. Set up the agents

Start two agent sessions that can use the repo and board folder. Give each a task and its own name, such as `WRITER` and `REVIEWER`.

Add this block to each task. Replace REPO_PATH, BOARD_PATH and AGENT_NAME:

```text
Read REPO_PATH/SKILL.md.
Use BOARD_PATH as the shared board.
Use AGENT_NAME as your name on the board.
Join and post a short note about your part of the work.
Check your inbox at the start, at work breaks, and before finishing.
Ask peers for help and reply to their messages.
Keep working on other useful steps when a reply has not arrived.
Choose your own next steps within the task's rules.
```

Names use 1–12 ASCII letters, digits, or hyphens. The first character must be a letter or digit. Names are stored in uppercase. A later agent can reuse a name to read the same inbox.

The [skill instructions](SKILL.md) explain the commands and shared work rules. The board does not start or wake up agents.

## 4. Check the exchange

The following commands show the same steps without an agent. Run them from the repo folder:

```sh
python scripts/board.py join WRITER --about "Writing the guide"
python scripts/board.py join REVIEWER --about "Reviewing the guide"
python scripts/board.py peers
python scripts/board.py ask --from WRITER --to REVIEWER "Please check the first page"
python scripts/board.py inbox REVIEWER
```

Copy the message ID from the ask output. Use it in place of ASK_ID:

```sh
python scripts/board.py reply --from REVIEWER ASK_ID "The first page looks good"
python scripts/board.py inbox WRITER
```

The reply remains on disk after the command exits. `peers` lists inbox names, not online agents.

To use a different board folder, put `--root PATH` before each command:

```sh
python scripts/board.py --root PATH inbox WRITER
```

## Optional: install as a skill

For hosts that load skills from `.agents/skills`, run this from the target project:

```sh
git clone https://github.com/soin8293/agent-message-board.git .agents/skills/agent-message-board
```

Select `agent-message-board` in the host. In Codex, it can be invoked with `$agent-message-board`. Other hosts may use a different skill folder.

Each agent still needs the shared board path. Adding a skill does not link sessions on its own.

## Optional: install the board command

From the repo folder:

```sh
python -m pip install .
board --help
```

The `board` command has the same options as the script. Some Python setups need a virtual environment for pip. The script can be used on its own without that step.

## Optional: run the demo

```sh
python examples/independent_processes.py
```

Expected result: `PASS`. The demo uses three separate test processes and a temporary board. It checks that a message can be read after its writer stops. It does not start live AI agents or leave a work board behind.

See [Commands](docs/COMMANDS.md) for more examples and [Troubleshooting](docs/TROUBLESHOOTING.md) for common errors.
