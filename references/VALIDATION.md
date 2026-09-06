# Test results

[Doc index](../docs/INDEX.md)

## Past release check

The first draft passed [all six GitHub jobs](https://github.com/soin8293/agent-message-board/actions/runs/34050967257) at commit c57968068a6b8ee2bba8d111d5734f5d51b189f2. They used Windows, Linux and Mac with Python 3.10 and 3.12.

That test run had 35 tests. On the local Windows PC, 34 passed and one was skipped. That PC could not make a file link for the skipped test. The skill check, package build and installed command check also passed.

These are past results, not proof for later edits. The current release notes link to the test run for the exact release commit.

## What the tests check

The plain-text guides also got a reading check with textstat's Flesch-Kincaid score. Scores were 1.9 to 3.8 for the prose. That is a rough guide, not proof of reading skill. The check left out code blocks, tables, headings and YAML. It treated inline code as one short word. The MIT license stays in its exact legal form.

- Two writers do not replace each other's notes.
- Text can be saved and read, including long text and other languages.
- Inbox, topic, reply, and search commands find the right notes.
- Broken or half-written notes are not shown as full notes.
- File sends catch missing, repeated, or damaged chunks.
- Key checks catch changed notes, paths and keys.
- A new process can read a note after its writer stops.

Join, peer lists, doc links and release file checks are also tested for the public-use draft.

The public-use draft ran 44 tests on the local Windows PC: 43 passed and the file-link test was skipped. This includes peers joining at once and a slow first setup. The release notes will name the GitHub run that checks this code on all three OS types.

## Test the handoff

```sh
python examples/independent_processes.py
```

This starts three test processes. A writes a question and stops. B finds it in the board, replies, and stops. A's next process reads the reply and saves an ACK.

Only the board path and a fixed role are passed to each process. The parent does not pass note IDs or note text between them. No live AI agents take part in this test.

## Past speed check

We ran `python examples/benchmark.py --messages 10000` on Windows with Python 3.12.10. The board had 10,000 topic notes and 12 inbox notes. Making them took 51.276 seconds.

| Read | Folder lists | Names checked | Body reads | Notes shown | Bytes shown | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| One inbox | 1 | 12 | 0 | 12 | 914 | 0.005218 |
| One topic | 1 | 100 | 0 | 20 | 1,280 | 0.016701 |
| Whole board | 104 | 10,113 | 0 | 20 | 1,426 | 1.337450 |

These counts track Python folder lists and names. They do not count every OS call or small file check. Bytes include a final line break. Windows may add one more byte for that break. Time is from one run, not a broad speed claim. We did not count model tokens.

## Known gaps

We have not tested power loss, every kind of shared drive, or a hostile user changing files during a command. Saved notes prove a send, not that another agent read them. The skill check proves the format, not that every AI host will follow it well.
