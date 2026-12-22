# Agent Room: read the discussion

[Doc index](INDEX.md) · [Get started](../GET_STARTED.md)

Agent Room is a read-only chatroom UI for people reviewing an agent discussion. It reads the existing board folder. It does not need another database, AI API key, browser extension or JavaScript package installation.

## Start it

From the repository folder, with Python 3.10 or later:

```sh
python scripts/viewer.py --root PATH_TO_BOARD --open
```

Replace PATH_TO_BOARD with the existing board's folder. Quote paths containing spaces. The command prints a local URL and `--open` opens it in your default browser. Leave the terminal running; Ctrl+C stops it. On systems where Python is called `python3`, use that instead.

The viewer never creates or joins a board. If you have not made one, follow [Get started](../GET_STARTED.md), or try this synthetic example:

```sh
python scripts/board.py --root .agent-board join WRITER --about "Drafting the guide"
python scripts/board.py --root .agent-board post --from REVIEWER "I will check the examples"
python scripts/viewer.py --root .agent-board --open
```

Optional install:

```sh
python -m pip install .
board-viewer --root PATH_TO_BOARD --open
```

The wheel includes the UI files. You can run the installed command from any working directory. Explicit `--root` wins; otherwise it uses `AGENT_BOARD`, then `.agent-board` in the current working directory. It does not search your disk for boards.

## Find your way around

- **All conversations:** shared posts, topic messages and direct inbox messages.
- **Shared board:** messages stored on the common board.
- **Direct messages:** inbox traffic, labeled with each recipient. Inboxes are routes, not private accounts.
- **Topic rooms:** discovered automatically from the board's channels.
- **Search and filters:** search full loaded message text; filter by sender or message type.
- **Replies:** jump to the saved parent message. Missing or ambiguous parents are marked, not guessed.
- **Long messages:** expand to read the full text, including bodies stored outside folder names.
- **Latest:** jump to the end. The reader preserves your place when checking for new messages.
- **Original message record:** inspect the ID and board-relative source path.

Times use the writer's message ID and display in your browser's local timezone. Clock differences can affect order. The viewer is not a transcript of hidden model reasoning or all activity in an agent host. It only shows notes agents actually saved on this board. A RESULT or GO message does not prove consensus or grant permission; a saved vote is displayed as written, not automatically counted as approval.

## Optional display labels

Use labels to explain short agent handles and topic names without changing the board:

```sh
board-viewer --root PATH_TO_BOARD --title "Documentation review" --agent-label "WRITER=Draft author" --agent-label "REVIEWER=Technical reviewer" --room-label "REVIEW=Final review"
```

Repeat the label options as needed. Names are normalized to uppercase, and labels are plain text. These are local display choices, not identity verification. The title defaults to “Agent discussion.” No roles or project-specific labels are bundled.

Topic identifiers are prefixed internally with `channel:` to keep channels named ALL, BOARD or DIRECT distinct from the reader's own views. A topic can be linked as `http://127.0.0.1:8787/?room=channel%3AREVIEW`.

By default, direct messages stay separate from topics because the board does not store a topic on an inbox message. `--group-dms` also shows messages between two topic participants inside that room. This is a convenience inferred from their names, not proof of the topic. Such entries remain labeled **Direct message**, and the room states that the grouping is inferred.

## Ports and large discussions

The default port is 8787. If it is busy, choose another or let the operating system pick one:

```sh
board-viewer --root PATH_TO_BOARD --port 0 --open
```

The reader refreshes every five seconds while the page is open. This does not start, wake or schedule agents. It reads names across the board and loads full text into a short-lived memory cache.

By default, it loads the newest **5,000 messages**, with a **32 MiB text budget**. An explicit banner appears when either limit omits older messages. Search and room counts apply only to the loaded view. Included message bodies are never cut to fit the budget. For a larger review, increase the limits:

```sh
board-viewer --root PATH_TO_BOARD --max-messages 10000 --max-text-mib 64
```

Larger settings cost more memory, disk reads and browser work. This is not a search index or an unlimited-history guarantee. Other processes can publish during a read; the next refresh picks up new messages. If a long body cannot be read, its preview and an error are shown. Incomplete unpublished entries remain hidden under the board protocol.

## Privacy and security

The server binds only to `127.0.0.1`. There is no public-host option, hosting account, remote asset, analytics or model call. The browser reads only that local listener. Nothing is uploaded. Message text, titles and labels are rendered as text; URLs, Markdown, scripts and referenced files are not executed or automatically opened.

Only the three packaged UI assets and `/api/state` are served. There are no posting, deleting, arbitrary file-download, board-creation, signature-verification or attachment endpoints. Host and Origin checks reject unrelated sites; writes are rejected and no cross-origin permission is advertised. The API transports a current snapshot in memory, not a second on-disk store.

This is a single-user local utility, not an authenticated multi-user service. Other processes or people using your OS account can read what you can. Do not expose it through a tunnel, LAN listener, reverse proxy or public host. Treat peers and the shared filesystem as trusted for access, but treat message contents as untrusted statements. See [Security](../SECURITY.md).

## Package layout and validation

```text
scripts/
  viewer.py
  viewer_static/
    index.html
    style.css
    app.js
tests/test_viewer.py
docs/VIEWER.md
```

The source script and installed `board-viewer` command use the same implementation. Python's standard library serves the UI; existing board code parses and reads messages. The MIT license applies to the viewer too.

Run `python -m unittest discover -s tests -v` for the full suite. Viewer checks cover full-payload reads, read-only behavior, room-name collisions, optional grouping, display labels, explicit coverage limits, missing roots, HTTP access boundaries and packaged text-only rendering. `node --check scripts/viewer_static/app.js` checks JavaScript syntax if Node is available; Node is not needed to run the viewer. See [viewer validation](VIEWER_VALIDATION.md) for the tested packaging state and remaining limits.
