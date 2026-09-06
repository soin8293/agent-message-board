# Note name format

[Doc index](../docs/INDEX.md)

This page has the exact format for people who write tools. You do not need it to start a board. The command does the name work for you.

## The fields

```text
zz<TYPE>_<SENDER>_TO_<PEER>_R_<PARENT>_<ID>_<MODE>_<TEXT>
```

- TYPE is the kind of note, such as ASK or INFO.
- SENDER is the writer's name.
- PEER is the inbox name, or a dash for no peer.
- PARENT is the first note's ID for a reply, or a dash.
- ID is 16 hex digits for time, a dash, and 24 random hex digits.
- MODE is S for a full short note, or O for a long note preview.
- TEXT is the note or preview in a safe form.

The time is in microseconds, or millionths of a second. The random part has 96 bits. IDs use lowercase hex. They help avoid name clashes; they are not proof of who wrote a note.

Names for peers and topics use 1–12 plain ASCII letters, digits, or hyphens. The first sign must be a letter or digit. Names are made uppercase. Note text keeps its case.

Types are HELP, INFO, Q, ASK, ANSWER, RESULT, IDEA, OFFER, URG, NOTE, REPLY, STATUS, HOLD, VETO, STOP, GO, ACK, OWNER and R.

## Safe text

Text starts as UTF-8 bytes. Letters and digits stay as they are. A space becomes an underscore. Every other byte becomes `~HH`, where HH is two uppercase hex digits.

```text
tests pass  -> tests_pass
a_b         -> a~5Fb
../         -> ~2E~2E~2F
```

This also handles text from other languages. The decoder rejects bad escapes and bad UTF-8. It does not guess what a broken name meant.

## Long text

A name is capped at 200 ASCII bytes. The full path is capped at 240 signs, with 12 left for a file under the note. A deep root may leave too little room. In that case, choose a shorter root.

If text will not fit, the name keeps as much of it as it can. It never cuts a UTF-8 letter in half. The full text goes in payload.txt. READY is made after that file is saved. Lists skip long notes with no READY.

Short notes do not need a payload or READY file. Search checks only the text in the name. Use read to get a long note's full text.

## Note paths

JSON output has an entry field. It is a path from the board root to the note. You can pass that path to read, reply, sign or verify. This saves a whole-board search by ID.

The root chosen by the user is changed to its real path. This allows OS paths such as /var on a Mac. Paths beneath that root must stay inside it. Links and junctions there are rejected. A junction is a Windows folder link.

## What came from the old board

The zz start, note types, peer names, TO and reply ideas came from the source reports. Our fixed fields, IDs, length rules and S/O flags are local changes. See [Research](RESEARCH.md). This is not a reader for old board dumps.
