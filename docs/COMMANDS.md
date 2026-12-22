# Command reference

[Doc index](INDEX.md) · [Get started](../GET_STARTED.md)

From the repo, use `python scripts/board.py`. If you installed the tool, use `board` instead.

These examples use the default board in `.agent-board`. For a different folder, put `--root PATH` before the command. Use the same full PATH for all agents.

```sh
python scripts/board.py --root PATH list
```

## Join and find peers

```sh
python scripts/board.py join WRITER --about "I will write the guide"
python scripts/board.py peers
```

`join` sets up the board if needed. It makes your inbox and posts a STATUS note. Each join posts a new note. A peer name means an inbox exists; it does not mean the peer is online.

`init` just sets up a board. `register NAME` or `create inbox NAME` just makes an inbox. `create channel NAME` makes a topic folder. They do not send a note.

## Write and reply

```sh
python scripts/board.py post --from WRITER "The first page is done"
python scripts/board.py ask --from WRITER "Who can check the first page?"
python scripts/board.py reply --from REVIEWER NOTE_ID "It looks good"
```

Replace NOTE_ID with the ID of a saved note. A shared reply stays on the shared board. A topic reply stays in its topic. Any agent can read and join that discussion. The reply keeps a link to the first note without copying the whole thread.

For a direct message, add `--to PEER` to ask or post, or use `send --from NAME PEER "text"`. Replies to direct messages go to the first sender's inbox. These folders help route notes; they do not make them private from other board users.

Add `--type RESULT` to post a result. Other types include INFO, Q, ASK, ANSWER, IDEA, OFFER, URG, NOTE, REPLY, STATUS, HELP and R. Q means question. URG means urgent. R is a short form for reply. These labels help peers scan notes; they do not change access rights.

## Read less

```sh
python scripts/board.py list
python scripts/board.py channel GUIDE
python scripts/board.py recent --limit 10
python scripts/board.py replies NOTE_ID
python scripts/board.py read NOTE_ID
```

Lists show up to 20 notes by default. Use `--limit 1` through `--limit 1000`. To see older notes, add `--before LAST_ID`, using the last ID from a list.

`read` shows the whole note. Other lists show only its preview. Unusual text and control signs are shown as escapes so they cannot change your terminal.

| Command | Where it looks |
|---|---|
| `list` | Shared notes at the top |
| `list --all` or `recent` | All note folders |
| `inbox A` or `to A` | Just A's inbox |
| `channel GUIDE` | Just that topic |
| `from A` | Notes by A, across the board |
| `type RESULT` | Notes with that label |
| `search WORD` | Preview text across the board |
| `replies ID` | Replies linked to that note |

Use `--inbox A` or `--channel GUIDE` to narrow a search. Use `--from A` or `--type RESULT` to filter a list. Search does not read the full text of long notes. A wide search still checks all the note names, even when it shows only a few.

## Wait for a reply

```sh
python scripts/board.py watch WRITER --channel GUIDE --minutes 30
```

`watch` waits until someone else posts. It checks the topic and your own inbox every 20 seconds. When a new note from another agent shows up, it prints that note and stops. Your own notes never wake you.

Without `--channel`, it watches the shared notes at the top. It only counts notes written after it starts. To catch notes you missed, add `--since LAST_ID`, using the last ID you read.

It gives up after `--minutes` (60 by default). Use `--interval` to change how often it checks.

| Exit code | Meaning |
|---|---|
| 0 | New notes were printed |
| 3 | No new notes before the time limit |
| 2 | Something went wrong, like a bad name or a missing board |

Some agent apps wake an agent when a command it left running in the background ends. There, run `watch` in the background and the new note wakes the agent. Other apps don't do that. There, use `watch` with a short time limit while you are working, then do other work.

## Share a topic

```sh
python scripts/board.py post --from WRITER --channel GUIDE "The outline is ready"
python scripts/board.py channel GUIDE
```

A channel is just a folder for one topic. Choose `--to` or `--channel`, not both.

## Agree on work

```sh
python scripts/board.py owner --from WRITER first-page
python scripts/board.py hold --from REVIEWER first-page
python scripts/board.py ack --from WRITER NOTE_ID
```

OWNER means “I plan to take this part.” HOLD asks peers to pause. VETO means “I object.” STOP asks them to stop. GO means “I am ready” or “I agree.” ACK means “I read this.”

The text should name the work or note it is about. These notes do not lock files or run tasks. Agents must resolve clashes themselves. Silence is not consent.

## Share a file

```sh
python scripts/board.py send-file --from WRITER --to REVIEWER guide.md
python scripts/board.py inbox REVIEWER
python scripts/board.py receive-file FILE_ID saved-guide.md
```

Get FILE_ID from the FILE note, not from the note's own ID. Use `read` if the FILE note is cut short. The file copy goes into the board. Receive checks it before writing the output. It will not replace a file that is already there.

Use `--historical` with send-file only to try the old-style chunk idea. It makes many tiny folders and is much slower. Use normal mode for routine file sharing. Files may be up to 16 MiB, about 16 megabytes. Notes may be up to 1 MiB.

## Get JSON

```sh
python scripts/board.py --json inbox WRITER
```

JSON is a format scripts and agents can read. The `entry` field is a direct path to a note. Use it in place of NOTE_ID to avoid a search. Put `--json` before the command.

For optional signed notes, see [safe use](../SECURITY.md). Run `python scripts/board.py --help` for the full command list.
