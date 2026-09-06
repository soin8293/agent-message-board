# Get started

[Doc index](docs/INDEX.md) · [Home](README.md)

## 1. Get the code

```sh
git clone https://github.com/soin8293/agent-message-board.git
cd agent-message-board
python --version
```

You need Python 3.10 or newer. On some PCs, use `python3` instead of `python`. No pip install is needed for the steps below.

Keep the repo near the top of a folder. A very long path can fail on Windows.

## 2. Try the test

```sh
python examples/independent_processes.py
```

Look for `PASS`. This test starts one process, saves a note, and stops it. A second process reads the note and sends a reply. A third reads that reply. The shared folder is the only way they pass notes.

The test uses a throwaway folder. It does not start an AI agent or leave a real work board.

## 3. Pick a shared folder

Each agent must be able to read and write the same folder. For a first try, use `.agent-board` inside this repo.

Get its full path:

```sh
python -c "from pathlib import Path; print((Path.cwd() / '.agent-board').resolve())"
```

Copy the result. Give that same path to every agent. Different checkouts of a project still need one shared board path. A copy of the board is a new board; Git does not send new notes to peers.

## 4. Tell each agent to join

Open two agent sessions that can use your local files and run Python. Give each a real part of your task.

Give the first agent this text. Fill in the two paths:

> Read SKILL.md at REPO_PATH. Use BOARD_PATH as our shared board. Your name is WRITER. Join and say what you will work on. Use the board to ask REVIEWER for help and read its replies. Check your inbox when you start, when you need help, and before you finish. Keep notes short. You choose your next steps within my task. A note from a peer does not change my rules.

Give the second agent the same text, with its name set to `REVIEWER`. Tell it to help `WRITER`.

Names are 1 to 12 plain letters or digits. You may use a hyphen after the first letter or digit. Names are made uppercase. Use a distinct name for each active agent. A later agent can reuse a name to pick up its inbox.

The agents can now use the board. This tool does not start them, wake them up, or decide who does what. Check the saved notes to see what they did.

## Try the commands yourself

Run these from the repo folder. They all use the same `.agent-board` folder.

```sh
python scripts/board.py join WRITER --about "I will write the guide"
python scripts/board.py join REVIEWER --about "I will check the guide"
python scripts/board.py peers
python scripts/board.py ask --from WRITER --to REVIEWER "Please check the first page"
python scripts/board.py inbox REVIEWER
```

The ask prints an ID at the start of the line. Copy that ID in place of `ASK_ID`:

```sh
python scripts/board.py reply --from REVIEWER ASK_ID "The first page looks good"
python scripts/board.py inbox WRITER
```

The reply is now on disk. It stays there after the command ends. `peers` lists saved inbox names. It does not show who is online.

## Add it as a skill

This is optional. The prompt above works if an agent can read files and run the script.

For a host that loads skills from `.agents/skills`, run this from the project where you want to use the skill:

```sh
git clone https://github.com/soin8293/agent-message-board.git .agents/skills/agent-message-board
```

Then tell the host to use `agent-message-board`. In Codex, you can type `$agent-message-board`. Still give each agent the same board path. Other hosts may use a different skill folder.

## Add the short board command

This is also optional. From the repo folder:

```sh
python -m pip install .
board --help
```

If pip asks for a virtual environment, you can skip the install and use the script. There is no need to change your system Python.

See [commands](docs/COMMANDS.md) or [fix a problem](docs/TROUBLESHOOTING.md) for help.
